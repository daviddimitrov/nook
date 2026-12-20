import api
import buecher
import willkommen


def test_liste_passt_zu_den_genres():
    assert set(willkommen.BOOKS) == set(buecher.GENRE_LIST)
    assert all(len(b) >= 10 for b in willkommen.BOOKS.values())


def test_reihum_ohne_doppelte():
    out = willkommen.pick(["Dystopie", "Jugendbuch"], 30)
    titles = [b["title"] for b in out]
    assert titles[:2] == ["1984", "Das Schicksal ist ein mieser Verräter"]
    assert len(titles) == len(set(titles)) == 22  # Panem und Die Welle stehen in beiden
    assert len(willkommen.pick(["Fantasy", "Horror", "Western"])) == 30


def test_abruf_nur_mit_cover(monkeypatch):
    def search(q, *a):
        title = q.split(" ")[0]
        return [{"googleId": "g" + title, "title": q, "author": q, "cover": None if title == "1984" else "https://c"}]

    monkeypatch.setattr(buecher, "search", search)
    status, out = api.welcome_books({}, {}, {"genres": "Dystopie|Quatsch"}, {})
    assert status == 200 and out and all(b["cover"] and b["genre"] == "Dystopie" for b in out)
    assert "1984" not in [b["title"].split(" ")[0] for b in out]
    assert api.welcome_books({}, {}, {"genres": "Quatsch"}, {})[0] == 400
