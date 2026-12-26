import api
import buecher
import suche
import willkommen


def test_liste_passt_zu_den_genres():
    assert set(willkommen.BOOKS) == set(buecher.GENRE_LIST)
    assert all(len(b) >= 25 for b in willkommen.BOOKS.values())
    for books in willkommen.BOOKS.values():
        assert len({t for t, _ in books}) == len(books)


def test_reihum_ohne_doppelte():
    titles = [b["title"] for b in willkommen.pick(["Dystopie", "Jugendbuch"])]
    assert titles[:2] == ["1984", "Das Schicksal ist ein mieser Verräter"]
    assert len(titles) == len(set(titles))
    assert len(willkommen.pick(["Fantasy", "Horror", "Western"])) >= 99


def test_abruf_nur_mit_cover_und_weiter(monkeypatch):
    def search(q, *a):
        return [{"googleId": "g" + q, "title": q, "author": q, "cover": None if q.startswith("1984") else "https://c"}]

    monkeypatch.setattr(suche, "search", search)
    status, out = api.welcome_books({}, {}, {"genres": "Dystopie|Quatsch", "n": "5"}, {})
    assert status == 200 and len(out["books"]) == 5 and out["next"] == 6  # 1984 ohne Cover übersprungen
    assert all(b["cover"] and b["genre"] == "Dystopie" for b in out["books"])
    rest, at = [], out["next"]
    while at is not None:  # höchstens 16 neue Nachschläge je Abruf, wie das Raster im Browser weiter abrufen
        _, page = api.welcome_books({}, {}, {"genres": "Dystopie", "ab": str(at), "n": "40"}, {})
        rest, at = rest + page["books"], page["next"]
    assert len(rest) == len(willkommen.BOOKS["Dystopie"]) - 6
    assert not {b["googleId"] for b in rest} & {b["googleId"] for b in out["books"]}
    assert api.welcome_books({}, {}, {"genres": "Quatsch"}, {})[0] == 400
    assert api.welcome_books({}, {}, {"genres": "Dystopie", "n": "99"}, {})[0] == 400


def test_treffer_werden_gemerkt(monkeypatch):
    calls = []

    def search(q, *a):
        calls.append(q)
        return [] if q.startswith("1984") else [{"googleId": "g" + q, "title": q, "author": q, "cover": "https://c"}]

    monkeypatch.setattr(suche, "search", search)
    first = api.welcome_books({}, {}, {"genres": "Dystopie", "n": "5"}, {})[1]
    n = len(calls)
    # Treffer kommen aus dem Speicher, nur das nicht gefundene 1984 wird neu gefragt (leere nie merken)
    assert api.welcome_books({}, {}, {"genres": "Dystopie", "n": "5"}, {})[1] == first and len(calls) == n + 1


def test_google_fehler_ueberspringt_keine_buecher(monkeypatch):
    down = True

    def search(q, *a):
        if down and not q.startswith("1984"):
            raise OSError("HTTP Error 429")
        return [{"googleId": "g" + q, "title": q, "author": q, "cover": "https://c"}]

    monkeypatch.setattr(suche, "search", search)
    status, out = api.welcome_books({}, {}, {"genres": "Dystopie", "n": "5"}, {})
    assert status == 200 and len(out["books"]) == 1 and out["next"] == 1  # 1984 da, danach Fehler: dort weiter
    assert api.welcome_books({}, {}, {"genres": "Dystopie", "ab": "1", "n": "5"}, {})[0] == 503
    down = False
    status, out = api.welcome_books({}, {}, {"genres": "Dystopie", "ab": "1", "n": "5"}, {})
    assert status == 200 and len(out["books"]) == 5 and out["next"] == 6
