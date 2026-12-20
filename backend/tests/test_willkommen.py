import api
import buecher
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

    monkeypatch.setattr(buecher, "search", search)
    status, out = api.welcome_books({}, {}, {"genres": "Dystopie|Quatsch", "n": "5"}, {})
    assert status == 200 and len(out["books"]) == 5 and out["next"] == 6  # 1984 ohne Cover übersprungen
    assert all(b["cover"] and b["genre"] == "Dystopie" for b in out["books"])
    _, rest = api.welcome_books({}, {}, {"genres": "Dystopie", "ab": str(out["next"]), "n": "40"}, {})
    assert rest["next"] is None and not {b["googleId"] for b in rest["books"]} & {b["googleId"] for b in out["books"]}
    assert api.welcome_books({}, {}, {"genres": "Quatsch"}, {})[0] == 400
    assert api.welcome_books({}, {}, {"genres": "Dystopie", "n": "99"}, {})[0] == 400
