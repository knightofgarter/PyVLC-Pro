from dataclasses import dataclass, field
import re
from .dlna import Entry
from .episodes import NUMBER


@dataclass
class Card:
    title: str
    kind: str
    poster: str = ""
    item: Entry | None = None
    children: list["Card"] = field(default_factory=list)
    order: int = 0

    def matches(self, query: str) -> bool:
        return (
            query in self.title.casefold()
            or bool(self.item and query in self.item.title.casefold())
            or any(child.matches(query) for child in self.children)
        )


def catalog(entries: list[Entry]) -> list[Card]:
    cards: list[Card] = []
    shows: dict[str, Card] = {}
    seasons: dict[tuple[str, int], Card] = {}
    for entry in entries:
        match = NUMBER.search(entry.title) if entry.url else None
        show = entry.series.strip()
        season, number = entry.season, entry.number
        title = entry.title
        if match:
            show = show or re.sub(r"[._]+", " ", title[: match.start()]).strip(" -")
            season = season or int(match[1] or match[2] or 0)
            number = number or int(match[3])
            title = re.sub(
                r"\.(mkv|mp4|avi|mov|webm)$", "", title[match.end() :], flags=re.I
            ).strip(" ._-")
        if not show or not number:
            cards.append(
                Card(entry.title, "Файл" if entry.url else "Папка", entry.poster, entry)
            )
            continue
        key = show.casefold()
        if key not in shows:
            shows[key] = Card(show, "Сериал")
            cards.append(shows[key])
        series = shows[key]
        series.poster = series.poster or entry.poster
        if (key, season) not in seasons:
            group = Card(
                f"Сезон {season}" if season else "Серии", "Сезон", order=season
            )
            seasons[key, season] = group
            series.children.append(group)
        group = seasons[key, season]
        group.poster = group.poster or entry.poster
        label = f"Серия {number}" + (f" · {title}" if title else "")
        group.children.append(Card(label, "Эпизод", entry.poster, entry, order=number))
    for parent in [*shows.values(), *seasons.values()]:
        parent.children.sort(key=lambda c: c.order)
    return cards
