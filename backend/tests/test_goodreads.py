import buecher
import goodreads
import suche
from conftest import USER, call

HIT = {"googleId": "g1", "title": "Der Marsianer", "author": "Andy Weir", "cover": None}


def test_herzen_und_jahr():
    assert [goodreads.hearts(s) for s in (5, 4, 3, 1)] == [3, 2, 1, 1]
    assert goodreads.year_of("2025/03/14") == 2025
    assert goodreads.year_of("") == 0 and goodreads.year_of("1066/01/01") == 0


def test_deutsche_ausgabe_zuerst(monkeypatch):
    monkeypatch.setattr(goodreads, "german", lambda t, a: ("Der Marsianer", ["9783837131550"]))
    monkeypatch.setattr(suche, "by_isbn", lambda code: [HIT] if code == "9783837131550" else [])
    assert goodreads.find({"title": "The Martian (Mars #1)", "author": "Andy Weir"}) == HIT


def test_sonst_isbn_aus_datei(monkeypatch):
    monkeypatch.setattr(goodreads, "german", lambda t, a: None)
    monkeypatch.setattr(
        suche, "by_isbn", lambda code: [{**HIT, "title": "The Martian"}] if code == "0553418025" else []
    )
    assert (
        goodreads.find({"title": "The Martian", "author": "Andy Weir", "isbn": "0553418025"})["title"] == "The Martian"
    )


def test_import_paket(profile, monkeypatch):
    found = {"The Martian": HIT, "Eva": {**HIT, "googleId": "g2", "title": "Eva", "author": "Verena Keßler"}}
    monkeypatch.setattr(goodreads, "find", lambda r: found.get(r["title"]))
    buecher.add(USER, {"googleId": "alt", "title": "Gym", "author": "Verena Keßler", "status": "merk"})
    rows = [
        {"title": "The Martian", "author": "Andy Weir", "shelf": "read", "stars": 5, "read": "2024/05/01"},
        {"title": "Eva", "author": "Verena Keßler", "shelf": "to-read", "stars": 0},
        {"title": "Gym", "author": "Verena Keßler", "shelf": "read", "stars": 4},
        {"title": "Unbekannt", "author": "Niemand", "shelf": "currently-reading"},
        {"title": "Eigenes Regal", "shelf": "dnf"},
    ]
    status, out = call("POST", "/api/goodreads", {"rows": rows})
    assert status == 200 and [o["result"] for o in out] == ["neu", "neu", "da", "fehlt"]
    books = {b["title"]: b for b in call("GET", "/api/books")[1]}
    assert books["Der Marsianer"]["status"] == "gelesen" and books["Der Marsianer"]["rating"] == 3
    assert books["Eva"]["status"] == "merk" and books["Gym"]["status"] == "merk"
    # Zweiter Lauf: nichts doppelt
    assert [o["result"] for o in call("POST", "/api/goodreads", {"rows": rows[:2]})[1]] == ["da", "da"]
    # Selbst gesucht
    pick = {**rows[3], "hit": {**HIT, "googleId": "g9", "title": "Gefunden", "author": "Niemand"}}
    assert call("POST", "/api/goodreads", {"rows": [pick]})[1][0]["result"] == "neu"


def test_ohne_sterne_erst_bewerten(profile, monkeypatch):
    monkeypatch.setattr(goodreads, "find", lambda r: HIT)
    row = {"title": "The Martian", "author": "Andy Weir", "shelf": "read", "stars": 0}
    (out,) = call("POST", "/api/goodreads", {"rows": [row]})[1]
    assert out["result"] == "bewerten" and out["hit"]["googleId"] == "g1"
    assert call("GET", "/api/books")[1] == []
    rated = {**row, "hit": out["hit"], "rating": 0, "read": "2023/01/01"}
    assert call("POST", "/api/goodreads", {"rows": [rated]})[1][0]["result"] == "neu"
    (book,) = call("GET", "/api/books")[1]
    assert book["status"] == "gelesen" and book["rating"] == 0
