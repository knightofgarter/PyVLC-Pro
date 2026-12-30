"""TMDB search and localized movie/series details."""

from dataclasses import dataclass
from http.client import HTTPSConnection
from urllib.parse import urlencode
from typing import Any
import re
import json


@dataclass(frozen=True)
class Info:
    title: str
    year: str
    overview: str
    rating: str
    cast: str
    poster: str


def search_key(title: str, kind: str) -> tuple[str, str, str] | None:
    if kind not in ("Сериал", "Файл") or re.search(
        r"\.(mp3|wav|aac|flac|ogg|m4a|opus|wma)$", title, re.I
    ):
        return None
    title = re.sub(r"\.(mkv|mp4|avi|mov|ts|m4v|webm|mpg|mpeg)$", "", title, re.I)
    title = re.sub(r"[._]+", " ", title)
    title = re.split(
        r"\b(?:480p|720p|1080[pi]|2160p|4k|blu-?ray|web[ -]?dl|webrip|x26[45]|hdrip)\b",
        title,
        flags=re.I,
    )[0]
    year = re.search(r"(?<=\s)[(\[]?((?:19|20)\d{2})\b", title)
    name = (title[: year.start()] if year else title).strip(" -")
    if not name or "/" in name or "\\" in name or "?" in name:
        return None
    return ("tv" if kind == "Сериал" else "movie", name, year[1] if year else "")


def get(token: str, path: str, **params: str) -> dict[str, Any]:
    client = HTTPSConnection("api.themoviedb.org", timeout=6)
    try:
        client.request(
            "GET",
            "/3/" + path + "?" + urlencode(params),
            headers={"Authorization": "Bearer " + token},
        )
        response = client.getresponse()
        if response.status != 200:
            raise ValueError(f"TMDB HTTP {response.status}")
        data = json.loads(response.read(4194304))
        if not isinstance(data, dict):
            raise ValueError("TMDB")
        return data
    finally:
        client.close()


def lookup(token: str, key: tuple[str, str, str]) -> Info | None:
    kind, name, year = key
    params = {"query": name, "language": "ru-RU"}
    if year:
        params["year" if kind == "movie" else "first_air_date_year"] = year
    hits = get(token, "search/" + kind, **params)["results"]
    if not hits:
        return None

    def exact(hit: dict[str, Any]) -> bool:
        return any(
            str(hit.get(k, "")).casefold() == name.casefold()
            for k in ("title", "name", "original_title", "original_name")
        )

    hit = next(filter(exact, hits), hits[0])
    path = f"{kind}/{int(hit['id'])}"
    data = get(token, path, language="ru-RU", append_to_response="credits")
    overview = data.get("overview") or hit.get("overview")
    if not overview:
        overview = get(token, path, language="en-US").get("overview")
    actors = data.get("credits", {}).get("cast", [])[:6]
    poster = data.get("poster_path") or hit.get("poster_path") or ""
    return Info(
        data.get("title") or data.get("name") or name,
        (data.get("release_date") or data.get("first_air_date") or year)[:4],
        overview or "Описание отсутствует",
        f"★ {data['vote_average']:.1f}/10" if data.get("vote_count") else "Нет оценок",
        ", ".join(a["name"] for a in actors),
        (
            "https://image.tmdb.org/t/p/w342" + poster
            if re.fullmatch(r"/[\w-]+\.(jpg|png)", poster)
            else ""
        ),
    )
