from xml.sax.saxutils import escape
from pyvlc_pro.core import dlna
import pytest
from pyvlc_pro.core.catalog import catalog


def test_multicast_interface(monkeypatch):
    interfaces = []
    monkeypatch.setattr(dlna, "lan_interfaces", lambda: iter(interfaces))
    assert dlna.multicast_interface() is None
    interfaces.extend([("en4", "10.0.0.1"), ("en4", "10.0.0.2")])
    assert dlna.multicast_interface() == "en4"
    assert list(dlna.lan_addresses()) == ["10.0.0.1", "10.0.0.2"]
    interfaces.append(("en5", "10.0.1.1"))
    assert dlna.multicast_interface() is None


def test_series_order_and_search():
    entries = [
        dlna.Entry(name, str(i), f"http://nas/{i}")
        for i, name in enumerate(
            ["North.S02E01", "North 01x10", "North.S01E02 Pilot", "Film.mp4"]
        )
    ]
    show, film = catalog(entries)
    assert show.matches("pilot")
    assert not film.matches("pilot")
    assert [s.order for s in show.children] == [1, 2]
    assert [e.order for e in show.children[0].children] == [2, 10]
    assert show.children[0].children[0].item == entries[2]


def test_metadata_poster():
    item = dlna.Entry("Pilot", "a", "http://nas/a", "http://nas/art", "North", 2, 3)
    (show,) = catalog([item])
    assert show.poster == item.poster
    assert show.children[0].title == "Сезон 2"
    assert show.children[0].children[0].title == "Серия 3 · Pilot"


def test_discovery_and_pages(monkeypatch):
    def fetch(url, body=None, service=""):
        if body is None:
            return b'<root xmlns="urn:schemas-upnp-org:device-1-0"><device><friendlyName>NAS</friendlyName><serviceList><service><serviceType>urn:schemas-upnp-org:service:ContentDirectory:1</serviceType><controlURL>/browse</controlURL></service></serviceList></device></root>'
        assert url == "http://nas:8200/browse"
        assert b"<ObjectID>a&amp;b</ObjectID>" in body
        data = '<DIDL-Lite xmlns:dc="urn:title"><container id="video"><dc:title>Видео</dc:title></container><item id="1"><dc:title>Серия</dc:title><res protocolInfo="http-get:*:image/jpeg:*">/cover</res><res protocolInfo="http-get:*:video/mp4:*">/film.mp4</res></item></DIDL-Lite>'
        return f"<Envelope><Result>{escape(data)}</Result><TotalMatches>4</TotalMatches></Envelope>".encode()

    monkeypatch.setattr(dlna, "locations", lambda: {"http://nas:8200/root.xml"})
    monkeypatch.setattr(dlna, "fetch", fetch)
    (server,) = dlna.discover()
    assert server.name == "NAS"
    rows, offset = dlna.browse(server, "a&b")
    assert rows == [
        dlna.Entry("Видео", "video"),
        dlna.Entry("Серия", "1", "http://nas:8200/film.mp4", "http://nas:8200/cover"),
    ]
    assert offset == 2
    assert dlna.browse(server, "a&b", 2)[1] is None


@pytest.mark.parametrize(
    "url", ["file:///tmp/a", "http://other/video", "http://user:pass@nas/video"]
)
def test_reject_unrelated_sources(url):
    with pytest.raises(ValueError):
        dlna.checked(url, "nas")
