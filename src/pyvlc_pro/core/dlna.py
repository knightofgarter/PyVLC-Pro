"""IPv4 SSDP and read-only UPnP ContentDirectory client."""

from dataclasses import dataclass
from http.client import HTTPConnection, HTTPSConnection, HTTPException
from time import monotonic
from urllib.parse import urljoin, urlsplit
from xml.sax.saxutils import escape
from xml.etree.ElementTree import ParseError
import socket
from contextlib import ExitStack
from select import select
from PySide6.QtNetwork import QNetworkInterface, QAbstractSocket
import re
from defusedxml.ElementTree import fromstring


@dataclass(frozen=True)
class Server:
    name: str
    control: str
    service: str


@dataclass(frozen=True)
class Entry:
    title: str
    identifier: str
    url: str = ""
    poster: str = ""
    series: str = ""
    season: int = 0
    number: int = 0


def checked(url: str, host: str) -> str:
    parsed = urlsplit(url)
    if (
        parsed.scheme not in ("http", "https")
        or not host
        or parsed.hostname != host
        or parsed.username is not None
    ):
        raise ValueError("Адрес не принадлежит медиасерверу")
    return url


def lan_interfaces():
    flags = QNetworkInterface.InterfaceFlag
    for interface in QNetworkInterface.allInterfaces():
        if interface.type() not in (
            QNetworkInterface.InterfaceType.Ethernet,
            QNetworkInterface.InterfaceType.Wifi,
        ):
            continue
        if (
            not interface.flags() & flags.IsUp
            or not interface.flags() & flags.CanMulticast
        ):
            continue
        for entry in interface.addressEntries():
            if entry.ip().protocol() == QAbstractSocket.IPv4Protocol:
                yield interface.name(), entry.ip().toString()


def lan_addresses():
    for _, address in lan_interfaces():
        yield address


def multicast_interface():
    """Avoid routing VLC discovery over a VPN on single-LAN Macs."""
    names = {name for name, _ in lan_interfaces() if name}
    return next(iter(names)) if len(names) == 1 else None


def locations() -> set[str]:
    request = (
        b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
        b'MAN: "ssdp:discover"\r\nMX: 2\r\nST: urn:schemas-upnp-org:device:MediaServer:1\r\n\r\n'
    )
    found: set[str] = set()
    with ExitStack() as stack:
        sockets = []
        for addr in list(dict.fromkeys(lan_addresses())) or [None]:
            try:
                sock = stack.enter_context(
                    socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                )
                if addr:
                    sock.bind((addr, 0))
                    sock.setsockopt(
                        socket.IPPROTO_IP,
                        socket.IP_MULTICAST_IF,
                        socket.inet_aton(addr),
                    )
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
                for _ in range(2):
                    for payload in (
                        request,
                        request.replace(
                            b"device:MediaServer", b"service:ContentDirectory"
                        ),
                    ):
                        sock.sendto(payload, ("239.255.255.250", 1900))
                sockets.append(sock)
            except OSError:
                continue
        end = monotonic() + 2.5
        while sockets and monotonic() < end and len(found) < 16:
            ready, _, _ = select(sockets, [], [], max(0, end - monotonic()))
            if not ready:
                break
            sock = ready[0]
            try:
                data, (host, _) = sock.recvfrom(8192)
            except OSError:
                sockets.remove(sock)
                continue
            for line in data.decode("latin1").splitlines():
                key, _, value = line.partition(":")
                if key.lower() == "location":
                    try:
                        found.add(checked(value.strip(), host))
                    except ValueError:
                        continue
    return found


def fetch(url: str, body: bytes | None = None, service: str = "") -> bytes:
    parts = urlsplit(url)
    connection = (HTTPSConnection if parts.scheme == "https" else HTTPConnection)(
        parts.hostname or "", parts.port, timeout=5
    )
    headers = (
        {
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"{service}#Browse"',
        }
        if body
        else {}
    )
    try:
        connection.request(
            "POST" if body else "GET",
            parts.path + ("?" + parts.query if parts.query else ""),
            body,
            headers,
        )
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Сервер вернул HTTP {response.status}")
        data = response.read(4194305)
        if len(data) > 4194304:
            raise ValueError("Слишком большой ответ DLNA")
        return data
    finally:
        connection.close()


def describe(location: str) -> Server:
    root = fromstring(fetch(location))
    base = root.findtext("{*}URLBase") or location
    for node in root.findall(".//{*}service"):
        service = node.findtext("{*}serviceType") or ""
        control = node.findtext("{*}controlURL")
        if control and re.fullmatch(
            r"urn:schemas-upnp-org:service:ContentDirectory:\d+", service
        ):
            host = urlsplit(location).hostname or ""
            return Server(
                root.findtext(".//{*}friendlyName") or host,
                checked(urljoin(base, control), host),
                service,
            )
    raise ValueError("Сервис ContentDirectory отсутствует")


def discover() -> list[Server]:
    servers: dict[str, Server] = {}
    addresses = locations()
    for url in sorted(addresses):
        try:
            server = describe(url)
            servers[server.control] = server
        except (OSError, HTTPException, ParseError, ValueError):
            continue
    if addresses and not servers:
        raise ValueError("Сервер ответил, но описание медиатеки недоступно")
    return list(servers.values())


def browse(
    server: Server, folder: str, start: int = 0
) -> tuple[list[Entry], int | None]:
    body = f"""<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
    <s:Body><u:Browse xmlns:u="{server.service}"><ObjectID>{escape(folder)}</ObjectID>
    <BrowseFlag>BrowseDirectChildren</BrowseFlag><Filter>*</Filter>
    <StartingIndex>{start}</StartingIndex><RequestedCount>100</RequestedCount>
    <SortCriteria/></u:Browse></s:Body></s:Envelope>"""
    response = fromstring(fetch(server.control, body.encode(), server.service))
    result = response.findtext(".//{*}Result")
    if result is None:
        raise ValueError("Нет каталога в ответе DLNA")
    nodes = list(fromstring(result)) if result.strip() else []
    entries = []
    for node in nodes:
        title = node.findtext("{*}title") or "Без названия"
        identifier = node.get("id", "")
        art = node.findtext("{*}albumArtURI") or next(
            (
                r.text
                for r in node.findall("{*}res")
                if "image/" in r.get("protocolInfo", "").lower()
            ),
            "",
        )
        poster = ""
        if art:
            try:
                poster = checked(
                    urljoin(server.control, art.strip()),
                    urlsplit(server.control).hostname or "",
                )
            except ValueError:
                pass
        if node.tag.split("}")[-1] == "container":
            entries.append(Entry(title, identifier, poster=poster))
            continue
        for resource in node.findall("{*}res"):
            info = resource.get("protocolInfo", "").lower()
            if (
                not resource.text
                or "image/" in info
                or (info and not info.startswith("http-get:"))
            ):
                continue
            try:
                url = checked(
                    urljoin(server.control, resource.text.strip()),
                    urlsplit(server.control).hostname or "",
                )
            except ValueError:
                continue
            season = node.findtext("{*}seasonNumber") or ""
            number = node.findtext("{*}episodeNumber") or ""
            entries.append(
                Entry(
                    title,
                    identifier,
                    url,
                    poster,
                    node.findtext("{*}seriesTitle") or "",
                    int(season) if re.fullmatch(r"\d{1,4}", season) else 0,
                    int(number) if re.fullmatch(r"\d{1,5}", number) else 0,
                )
            )
            break
    offset = start + len(nodes)
    total = int(response.findtext(".//{*}TotalMatches") or 0)
    return entries, (
        offset
        if nodes and (offset < total or not total and len(nodes) >= 100)
        else None
    )
