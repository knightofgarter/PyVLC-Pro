from pyvlc_pro.core import tmdb


def test_keys():
    assert tmdb.search_key("Arrival.2016.1080p.mkv", "Файл") == (
        "movie",
        "Arrival",
        "2016",
    )
    assert tmdb.search_key("Север", "Сериал") == ("tv", "Север", "")
    assert not tmdb.search_key("file.mp3", "Файл")
    assert not tmdb.search_key("Серия 1", "Эпизод")


def test_localized_details(monkeypatch):
    calls = []

    def get(token, path, **params):
        calls.append((path, params))
        if path.startswith("search/"):
            return {
                "results": [
                    {"id": 1, "name": "Other"},
                    {"id": 2, "original_name": "North"},
                ]
            }
        if params["language"] == "en-US":
            return {"overview": "Fallback"}
        return {
            "name": "Север",
            "first_air_date": "2020-01-01",
            "poster_path": "/abc.jpg",
            "vote_count": 10,
            "vote_average": 8.1,
            "credits": {"cast": [{"name": "Иван"}]},
        }

    monkeypatch.setattr(tmdb, "get", get)
    info = tmdb.lookup("test", ("tv", "North", "2020"))
    assert calls[0][1]["first_air_date_year"] == "2020"
    assert calls[1] == ("tv/2", {"language": "ru-RU", "append_to_response": "credits"})
    assert info.title == "Север" and info.cast == "Иван"
    assert info.overview == "Fallback" and "8.1" in info.rating
    assert info.poster.endswith("/w342/abc.jpg")
