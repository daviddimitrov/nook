import io
import json
import urllib.error

import pytest

import buecher
import werke
from conftest import USER, call

OPENLIBRARY = buecher.openlibrary  # echte Funktion, die Fixture ersetzt sie sonst
FIRST_YEAR = buecher.first_year
WORK_KEY = buecher.work_key
DNB_HINTS = buecher.dnb_hints
CLASSIFY = buecher.classify
PAGE_COUNT = buecher.page_count
AUTHOR_INFO = buecher.author_info


def seed_sheet():
    """Wie aus Quarto umgezogen: Import-Buch mit Sheet-ID, ohne Cover."""
    buecher.table.put_item(
        Item={**buecher.key(USER, "sheet-0"), "title": "Dark Matter", "author": "Blake Crouch", "status": "lese"}
    )


def vol(i, title, author="Blake Crouch", published="2019-06-11", cover=True, lang="de", votes=0):
    info = {"title": title, "authors": [author], "publishedDate": published, "language": lang, "ratingsCount": votes}
    if cover:
        info["imageLinks"] = {"thumbnail": f"http://books.google.com/c?id={i}&edge=curl"}
    return {"id": i, "volumeInfo": info}


@pytest.fixture(autouse=True)
def fake_google(monkeypatch):
    calls = []

    def google(**params):
        calls.append(params)
        if "inauthor" in params["q"] and "intitle" not in params["q"]:
            return [
                vol("r1", "Recursion"),
                vol("r2", "Recursion: Roman"),
                vol("d1", "Dark Matter"),
                vol("n1", "Ohne Cover", cover=False),
            ]
        return [vol("x1", "Dark Matter", published="2016")]

    monkeypatch.setattr(buecher, "google", google)
    monkeypatch.setattr(buecher, "openlibrary", lambda title, author: None)
    monkeypatch.setattr(buecher, "first_year", lambda title, author: None)
    monkeypatch.setattr(buecher, "work_key", lambda title, author: None)
    monkeypatch.setattr(buecher, "dnb_hints", lambda title, author: [])
    monkeypatch.setattr(buecher, "classify", lambda title, author, hints: [])
    monkeypatch.setattr(buecher, "page_count", lambda title, author: None)
    monkeypatch.setattr(buecher, "author_info", lambda item: {})
    return calls


def test_cover_entfernen_bleibt_leer(profile, monkeypatch):
    buecher.add(USER, {"googleId": "c1", "title": "Mit Cover", "status": "merk", "cover": "https://x/c.jpg"})
    assert buecher.update(USER, "c1", {"cover": None})["cover"] is None
    monkeypatch.setattr(buecher, "lookup", lambda t, a: pytest.fail("kein automatisches Cover"))
    assert buecher.list_books(USER)[0]["cover"] is None


def test_merken_lesen_bewerten():
    b = buecher.add(
        USER,
        {"googleId": "x1", "title": "Dark Matter", "author": "Blake Crouch", "status": "merk", "cover": "javascript:x"},
    )
    assert b["status"] == "merk"
    assert b["cover"] is None
    b = buecher.update(USER, "x1", {"status": "lese"})
    assert b["started"][:10] == buecher.today()
    assert len(b["started"]) == 16
    with pytest.raises(ValueError, match="rating"):
        buecher.update(USER, "x1", {"status": "gelesen"})
    b = buecher.update(USER, "x1", {"status": "gelesen", "rating": 0})
    assert (b["rating"], b["year"]) == (0, int(buecher.today()[:4]))
    assert b["finished"][:10] == buecher.today()
    assert buecher.add(USER, {"googleId": "../x", "status": "merk"}) is None


def test_lesedauer_bearbeiten():
    buecher.add(USER, {"googleId": "d1", "title": "Eva", "status": "lese"})
    b = buecher.update(USER, "d1", {"started": "2025-12-30T20:00", "finished": "kaputt"})
    assert (b["started"], b["finished"]) == ("2025-12-30T20:00", None)
    b = buecher.update(USER, "d1", {"status": "gelesen", "rating": 2, "finished": "2026-01-02T09:15"})
    assert (b["finished"], b["year"]) == ("2026-01-02T09:15", 2026)
    b = buecher.update(USER, "d1", {"status": "merk"})
    assert (b["finished"], b["started"]) == (None, "2025-12-30T20:00")  # Pause: Start bleibt


def test_nachtrag_mit_jahr_und_tagen():
    buecher.add(USER, {"googleId": "n1", "title": "Eva", "status": "merk"})
    with pytest.raises(ValueError, match="days"):
        buecher.update(USER, "n1", {"status": "gelesen", "rating": 2, "days": 0})
    b = buecher.update(USER, "n1", {"status": "gelesen", "rating": 2, "year": 2023, "days": 5})
    assert (b["year"], b["days"], b["finished"]) == (2023, 5, None)
    b = buecher.update(USER, "n1", {"days": None, "year": 3000})  # Jahr in der Zukunft gilt nicht
    assert (b["year"], b["days"]) == (2023, None)
    buecher.update(USER, "n1", {"days": 3})
    assert buecher.update(USER, "n1", {"again": True})["reads"][0]["days"] == 3


def test_lesejahr_unbekannt_und_aendern():
    buecher.add(USER, {"googleId": "u1", "title": "Eva", "status": "merk"})
    b = buecher.update(USER, "u1", {"status": "gelesen", "rating": 2, "year": 0})
    assert b["year"] is None
    assert buecher.update(USER, "u1", {"pages": 300})["year"] is None  # bleibt unbekannt
    assert buecher.update(USER, "u1", {"year": 2021})["year"] == 2021
    assert buecher.update(USER, "u1", {"rating": 3})["year"] == 2021
    b = buecher.update(USER, "u1", {"finished": "2024-03-01T10:00"})
    assert b["year"] == 2024  # neues Ende: Jahr folgt
    assert buecher.update(USER, "u1", {"year": 0})["year"] is None
    assert buecher.update(USER, "u1", {"again": True})["reads"][0]["year"] is None


def test_routen(profile):
    status, body = call("GET", "/api/books/search", query={"q": "c"})
    assert status == 200
    assert body == []
    status, body = call("POST", "/api/books", {"googleId": "x1", "status": "lese", "title": "Dark Matter"})
    assert status == 201
    assert call("POST", "/api/books", {"googleId": "x2", "status": "gelesen"})[0] == 400
    status, body = call("PUT", "/api/books/x1", {"status": "gelesen", "rating": 6})
    assert status == 400
    assert call("PUT", "/api/books/nix", {"status": "merk"})[0] == 404
    assert [b["id"] for b in call("GET", "/api/books")[1]] == ["x1"]
    status, _ = call("DELETE", "/api/books/x1")
    assert status == 204


def test_suche_meldet_fehler_wenn_alle_quellen_fehlen(profile, monkeypatch):
    import io
    import urllib.error

    def kaputt(**params):
        raise urllib.error.HTTPError("u", 403, "Forbidden", {}, io.BytesIO(b"API key not valid"))

    monkeypatch.setattr(buecher, "google", kaputt)
    status, body = call("GET", "/api/books/search", query={"q": "Thrones"})
    assert status == 502
    assert "403" in body["message"]
    seed_sheet()
    buecher.fill_covers(USER, [i for i in buecher.query_all(f"USER#{USER}") if i["SK"].startswith("BOOK#")])
    assert not any(i.get("cover_lookup") for i in buecher.query_all(f"USER#{USER}"))  # nach Fehler erneut versuchen


def test_cover_verlag_dann_open_library_dann_google(monkeypatch):
    monkeypatch.setattr(werke, "publisher_cover", lambda t, a: "https://dnb")
    monkeypatch.setattr(buecher, "google", lambda **kw: pytest.fail("Google nur als Reserve"))
    assert buecher.lookup("Eva", "Verena Kessler")["cover"] == "https://dnb"
    monkeypatch.setattr(werke, "publisher_cover", lambda t, a: None)
    monkeypatch.setattr(buecher, "openlibrary", lambda t, a: "https://ol")
    assert buecher.lookup("Eva", "Verena Kessler")["cover"] == "https://ol"
    monkeypatch.setattr(buecher, "openlibrary", lambda t, a: None)
    hits = [
        vol("a", "Eva", "Verena Kessler", cover=False),
        vol("w", "8 Wochen", "Eva Lohmann"),
        vol("b", "Eva: Roman", "Verena Kessler"),
    ]
    monkeypatch.setattr(buecher, "google", lambda **kw: hits)
    assert buecher.lookup("Eva", "Verena Kessler")["googleId"] == "b"
    assert buecher.lookup("Kuckuckskind", "Eva Lohmann") is None  # lieber Platzhalter als falsches Cover
    panem = buecher.volume(vol("p", "Die Tribute von Panem X. Das Lied von Vogel und Schlange", "Suzanne Collins"))
    assert buecher.matches(panem, "Die Tribute von Panem X \u2013 Das Lied von Vogel und Schlange", "Suzanne Collins")


def test_dnb_cover_vom_geraet_mit_echter_adresse_speichern(monkeypatch):
    """Die Suche zeigt DNB-Cover über die eigene Domain. Gespeichert wird die echte Adresse, wenn es das Bild gibt."""
    monkeypatch.setattr(buecher, "dnb_cover", lambda isbn: buecher.dnb_cover_url(isbn) if isbn == "978" else None)
    hit = {"googleId": "978", "title": "Eva", "status": "merk", "cover": "/opac/mvb/cover?isbn=978&size=l"}
    assert buecher.add(USER, hit)["cover"] == hit["cover"]
    stored = buecher.table.get_item(Key=buecher.key(USER, "978"))["Item"]["cover"]
    assert stored == "https://portal.dnb.de/opac/mvb/cover?isbn=978&size=l"
    fehlt = "/opac/mvb/cover?isbn=979&size=l"
    assert buecher.add(USER, {**hit, "googleId": "979", "cover": fehlt})["cover"] is None
    assert buecher.update(USER, "979", {"cover": hit["cover"]})["cover"] == hit["cover"]
    assert buecher.update(USER, "979", {"cover": fehlt})["cover"] == hit["cover"]  # kein Bild: altes bleibt
    assert buecher.stored_cover("/opac/../geheim") is None


def test_falsche_importcover_neu_pruefen_und_selbst_waehlen(monkeypatch):
    seed_sheet()
    buecher.table.update_item(
        Key=buecher.key(USER, "sheet-0"),
        UpdateExpression="SET cover = :c",
        ExpressionAttributeValues={":c": "https://alt"},
    )
    monkeypatch.setattr(buecher, "lookup", lambda t, a: None)
    books = {b["id"]: b for b in buecher.list_books(USER)}
    assert books["sheet-0"]["cover"] is None
    b = buecher.update(USER, "sheet-0", {"cover": "https://neu"})
    assert b["cover"] == "https://neu"
    assert {b["id"]: b for b in buecher.list_books(USER)}["sheet-0"]["cover"] == "https://neu"


def test_open_library_als_ersatz(monkeypatch):
    docs = {
        "docs": [
            {"title": "Kaskaden", "author_name": ["Louise Böhm"], "cover_i": 1},
            {"title": "Kuckuckskind", "author_name": ["Eva Lohmann"], "cover_i": 42},
        ]
    }
    monkeypatch.setattr(buecher.urllib.request, "urlopen", lambda req, timeout: io.BytesIO(json.dumps(docs).encode()))
    assert OPENLIBRARY("Kuckuckskind", "Eva Lohmann") == "https://covers.openlibrary.org/b/id/42-M.jpg"
    assert OPENLIBRARY("Gym", "Verena Kessler") is None
    monkeypatch.setattr(buecher, "openlibrary", lambda t, a: "https://covers.openlibrary.org/b/id/42-M.jpg")
    assert buecher.lookup("Kuckuckskind", "Eva Lohmann")["cover"].endswith("42-M.jpg")


def test_cover_nur_von_bekannten_hosts(profile, monkeypatch):
    class Resp(io.BytesIO):
        headers = type("H", (), {"get_content_type": lambda self: "image/jpeg"})()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(buecher.urllib.request, "urlopen", lambda url, timeout: Resp(b"jpg"))
    assert buecher.cover_data("https://books.google.com/books/content?id=1") == "data:image/jpeg;base64,anBn"
    assert buecher.cover_data("https://evil.example/x.jpg") is None
    status, body = call("GET", "/api/books/cover", query={"url": "http://169.254.169.254/"})
    assert status == 400
    status, body = call("GET", "/api/books/cover", query={"url": "https://covers.openlibrary.org/b/id/1-M.jpg"})
    assert body == {"data": "data:image/jpeg;base64,anBn"}


def test_genre_deutsch_und_genaueste_stufe():
    assert buecher.genre_of(["Fiction / Science Fiction / General"]) == "Science-Fiction"
    assert buecher.genre_of(["Fiction"]) == "Roman"
    assert buecher.genre_of(["Kochen"]) == "Kochen"
    assert buecher.genre_of([]) is None


def test_genre_einmal_einordnen_selbst_gewaehlt_bleibt(monkeypatch):
    seen = []
    monkeypatch.setattr(buecher, "dnb_hints", lambda t, a: ["Krimis, Thriller, Spionage", "B"])
    top3 = ["Krimi & Thriller", "Science-Fiction", "Gegenwartsroman"]
    monkeypatch.setattr(buecher, "classify", lambda t, a, hints: seen.append(hints) or top3)
    buecher.add(USER, {"googleId": "d1", "title": "Dark Matter", "author": "Blake Crouch", "status": "merk"})
    assert [(b["genre"], b["genres"]) for b in buecher.list_books(USER)] == [("Krimi & Thriller", top3)]
    assert seen == [["Krimis, Thriller, Spionage", "B"]]
    monkeypatch.setattr(buecher, "classify", lambda *a: pytest.fail("schon eingeordnet"))
    buecher.list_books(USER)
    assert buecher.update(USER, "d1", {"genre": "Horror"})["genre"] == "Horror"
    monkeypatch.setattr(buecher, "classify", lambda t, a, hints: ["Fantasy", "Klassiker"])
    buecher.table.update_item(Key=buecher.key(USER, "d1"), UpdateExpression="REMOVE genre_v")
    book = buecher.list_books(USER)[0]
    # selbst gewählt: Genre nie automatisch ändern, nur die Knöpfe daneben neu
    assert (book["genre"], book["genres"]) == ("Horror", ["Fantasy", "Klassiker"])
    with pytest.raises(ValueError, match="genre"):
        buecher.update(USER, "d1", {"genre": "Kochen"})


def test_genre_fehler_spaeter_erneut_alte_wahl_als_hinweis(monkeypatch):
    buecher.table.put_item(
        Item={**buecher.key(USER, "judith-1"), "title": "Sapiens", "status": "merk", "sachbuch": True, "genre": "x"}
    )

    def kaputt(*a):
        raise TimeoutError

    monkeypatch.setattr(buecher, "classify", kaputt)
    assert buecher.list_books(USER)[0]["genre"] is None  # alte Google-Genres zeigt die App nicht
    seen = []
    monkeypatch.setattr(buecher, "classify", lambda t, a, hints: seen.append(hints) or ["Sachbuch & Ratgeber"])
    assert buecher.list_books(USER)[0]["genre"] == "Sachbuch & Ratgeber"
    assert seen == [["Leserin/Leser hat es als Sachbuch markiert"]]


def test_classify_nimmt_nur_genres_aus_der_liste(monkeypatch):
    answers = iter(["1. Gegenwartsroman\n2. Klassiker\n3. Dystopie", "Kochbuch", "Jugendbuch\nFantasy"])
    calls = []

    def converse(**kw):
        calls.append(kw["modelId"])
        return {"output": {"message": {"content": [{"text": next(answers)}]}}}

    monkeypatch.setattr(buecher.bedrock, "converse", converse)
    # Sammel-Genres nach hinten, egal was die KI zuerst nennt
    assert CLASSIFY("The Handmaid's Tale", "Atwood", []) == ["Dystopie", "Klassiker", "Gegenwartsroman"]
    assert CLASSIFY("Kochen", "", []) == []
    assert CLASSIFY("Panem", "Collins", []) == ["Fantasy", "Jugendbuch"]

    def erst_fehler(**kw):
        calls.append(kw["modelId"])
        if len(calls) == 4:
            raise RuntimeError("Quota")
        return {"output": {"message": {"content": [{"text": "Horror"}]}}}

    monkeypatch.setattr(buecher.bedrock, "converse", erst_fehler)
    assert CLASSIFY("Es", "King", []) == ["Horror"]
    assert calls[3:] == list(buecher.MODELS)  # Ausweichmodell


def test_erstausgabe_statt_neuauflage(monkeypatch):
    docs = {
        "docs": [
            {"title": "1984", "author_name": ["George Orwell"], "first_publish_year": 1950},
            {"title": "1984", "author_name": ["George Orwell"], "first_publish_year": 1949},
            {"title": "1984", "author_name": ["Jemand"], "first_publish_year": 1900},
        ]
    }
    monkeypatch.setattr(buecher.urllib.request, "urlopen", lambda req, timeout: io.BytesIO(json.dumps(docs).encode()))
    assert FIRST_YEAR("1984", "George Orwell") == 1949
    assert FIRST_YEAR("Gym", "Verena Kessler") is None

    monkeypatch.setattr(buecher, "first_year", lambda t, a: 1949)
    buecher.add(USER, {"googleId": "o", "title": "1984", "author": "George Orwell", "status": "lese"})
    buecher.update(USER, "o", {"status": "gelesen", "rating": 3})
    assert [b["firstYear"] for b in buecher.list_books(USER)] == [1949]
    monkeypatch.setattr(buecher, "first_year", lambda t, a: pytest.fail("schon nachgeschlagen"))
    buecher.list_books(USER)


def test_erstausgabe_fehler_spaeter_erneut(monkeypatch):
    def kaputt(t, a):
        raise OSError("weg")

    monkeypatch.setattr(buecher, "first_year", kaputt)
    buecher.add(USER, {"googleId": "o", "title": "1984", "status": "lese"})
    buecher.update(USER, "o", {"status": "gelesen", "rating": 3})
    assert [b["firstYear"] for b in buecher.list_books(USER)] == [None]
    monkeypatch.setattr(buecher, "first_year", lambda t, a: 1949)
    assert [b["firstYear"] for b in buecher.list_books(USER)] == [1949]


def test_krone_nur_ein_buch_je_jahr():
    for i in ("a", "b"):
        buecher.add(USER, {"googleId": i, "title": i, "status": "lese"})
        buecher.update(USER, i, {"status": "gelesen", "rating": 3, "finished": "2026-05-01T20:00"})
    buecher.update(USER, "a", {"crown": True})
    buecher.update(USER, "b", {"crown": True})
    assert {b["id"]: b["crown"] for b in buecher.list_books(USER)} == {"a": False, "b": True}
    buecher.add(USER, {"googleId": "m", "title": "m", "status": "merk"})
    with pytest.raises(ValueError, match="Krone"):
        buecher.update(USER, "m", {"crown": True})
    assert buecher.update(USER, "b", {"crown": False})["crown"] is False


def marc(title, *groups):
    fields = "".join(
        f'<datafield tag="082"><subfield code="a">{g}</subfield><subfield code="2">23sdnb</subfield></datafield>'
        for g in groups
    )
    return f'<record xmlns="x"><datafield tag="245"><subfield code="a">{title}</subfield></datafield>{fields}</record>'


def test_dnb_hinweise(monkeypatch):
    gattung = (
        '<datafield tag="655"><subfield code="a">Science Fiction</subfield>'
        '<subfield code="2">gatbeg</subfield></datafield>'
    )
    xml = marc("&#152;Der&#156; Astronaut", "830", "B").replace("</record>", gattung + "</record>")
    xml += marc("Ganz anders", "610")
    monkeypatch.setattr(buecher.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(xml.encode()))
    assert DNB_HINTS("Der Astronaut", "Weir") == ["830", "B", "Science Fiction"]  # fremder Titel zählt nicht


def test_noch_mal_lesen():
    buecher.add(USER, {"googleId": "a", "title": "Der Astronaut", "status": "lese"})
    buecher.update(USER, "a", {"status": "gelesen", "rating": 2, "finished": "2023-05-01T20:00"})
    buecher.update(USER, "a", {"crown": True})
    # Erneut über die Suche: überschreibt nichts, startet eine neue Lesung
    b = buecher.add(USER, {"googleId": "a", "title": "Der Astronaut", "status": "lese"})
    # Eine Bewertung je Buch: bleibt beim Neu-Lesen stehen, der Abschluss korrigiert sie
    assert (b["status"], b["rating"], b["year"], b["crown"]) == ("lese", 2, None, False)
    assert [(r["year"], r["crown"]) for r in b["reads"]] == [(2023, True)]
    assert buecher.add(USER, {"googleId": "a", "title": "x", "status": "merk"})["status"] == "lese"
    assert buecher.update(USER, "a", {"status": "merk"})["rating"] == 2  # Pause behält sie
    b = buecher.update(USER, "a", {"status": "gelesen", "rating": 0, "finished": "2026-12-01T20:00"})
    assert (b["rating"], b["year"], "rating" in b["reads"][0]) == (0, 2026, False)
    b = buecher.update(USER, "a", {"again": True})
    assert [r["year"] for r in b["reads"]] == [2023, 2026]
    with pytest.raises(ValueError, match="noch mal"):
        buecher.update(USER, "a", {"again": True})


def test_krone_fuer_fruehere_lesung():
    for i in ("a", "b"):
        buecher.add(USER, {"googleId": i, "title": i, "status": "lese"})
        buecher.update(USER, i, {"status": "gelesen", "rating": 3, "finished": "2025-05-01T20:00"})
    buecher.update(USER, "b", {"crown": True})
    buecher.update(USER, "a", {"again": True})
    buecher.update(USER, "a", {"status": "gelesen", "rating": 3, "finished": "2026-05-01T20:00"})
    buecher.update(USER, "a", {"crown": True, "year": 2025})
    books = {b["id"]: b for b in buecher.list_books(USER)}
    assert (books["a"]["reads"][0]["crown"], books["a"]["crown"], books["b"]["crown"]) == (True, False, False)
    with pytest.raises(ValueError, match="Krone"):
        buecher.update(USER, "a", {"crown": True, "year": 2020})


def page_marc(title, umfang):
    head = f'<datafield tag="245"><subfield code="a">{title}</subfield></datafield>'
    return f'<record xmlns="x">{head}<datafield tag="300"><subfield code="a">{umfang}</subfield></datafield></record>'


def test_seitenzahl_dnb_dann_open_library_dann_google(monkeypatch):
    xml = {"v": ""}
    monkeypatch.setattr(buecher.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(xml["v"].encode()))
    xml["v"] = "".join(
        page_marc(t, u)
        for t, u in (
            ("Yellowface", "382 Seiten"),
            ("Yellowface", "Online-Ressource, 383 Seiten"),
            ("Yellowface", "circa 240 Seiten"),
            ("Yellowface", "1 CD"),
            ("Yellowface", "XII, 390 S."),
            ("Yellowface", "100 Seiten"),
            ("Ganz anders", "999 Seiten"),
        )
    )
    assert PAGE_COUNT("Yellowface", "Rebecca F. Kuang") == 382  # Mitte aus 100, 382, 390
    xml["v"] = page_marc("Eltern werden", "207 S.") + page_marc("Eltern werden", "50 S.")
    assert PAGE_COUNT("Eltern werden", "") == 207  # bei zwei Ausgaben die größere
    xml["v"] = ""
    monkeypatch.setattr(buecher, "openlibrary_docs", lambda t, a, f: [{"number_of_pages_median": 300}])
    assert PAGE_COUNT("Kuckuckskind", "Eva Lohmann") == 300
    monkeypatch.setattr(buecher, "openlibrary_docs", lambda t, a, f: [])
    info = {"title": "Kuckuckskind", "authors": ["Eva Lohmann"], "pageCount": 240}
    monkeypatch.setattr(buecher, "google", lambda **p: [{"id": "g", "volumeInfo": info}])
    assert PAGE_COUNT("Kuckuckskind", "Eva Lohmann") == 240
    monkeypatch.setattr(buecher, "google", lambda **p: [])
    assert PAGE_COUNT("Kuckuckskind", "Eva Lohmann") is None


def test_seiten_nachschlagen_und_aendern(monkeypatch):
    buecher.add(USER, {"googleId": "a", "title": "Eva", "status": "lese"})
    buecher.update(USER, "a", {"status": "gelesen", "rating": 2})
    monkeypatch.setattr(buecher, "page_count", lambda t, a: 199)
    assert buecher.list_books(USER)[0]["pages"] == 199
    monkeypatch.setattr(buecher, "page_count", lambda t, a: pytest.fail("schon nachgeschlagen"))
    assert buecher.update(USER, "a", {"pages": 221})["pages"] == 221
    assert buecher.list_books(USER)[0]["pages"] == 221
    buecher.PAGES_V += 1  # neue Suche lässt selbst eingetragene in Ruhe
    try:
        assert buecher.list_books(USER)[0]["pages"] == 221
    finally:
        buecher.PAGES_V -= 1
    for bad in (0, "12", True, 10000):
        with pytest.raises(ValueError, match="pages"):
            buecher.update(USER, "a", {"pages": bad})


BOOK_XML = """<record xmlns="x"><datafield tag="100"><subfield code="0">(DE-588)1302142720</subfield>
<subfield code="a">Yarros, Rebecca</subfield></datafield>
<datafield tag="245"><subfield code="a">Fourth Wing</subfield></datafield>
<datafield tag="490"><subfield code="a">Flammengeküsst-Reihe</subfield></datafield></record>"""
PERSON_XML = """<record><datafield tag="043"><subfield code="c">XD-US</subfield></datafield>
<datafield tag="375"><subfield code="a">2</subfield><subfield code="2">iso5218</subfield></datafield></record>"""


class FakeBedrock:
    def __init__(self, text):
        self.text, self.prompts = text, []

    def converse(self, **kw):
        self.prompts.append(kw["messages"][0]["content"][0]["text"])
        return {"output": {"message": {"content": [{"text": self.text}]}}}


def test_autorin_aus_gnd_reihe_von_claude(monkeypatch):
    urls = []

    def urlopen(url, timeout):
        urls.append(url)
        return io.BytesIO((PERSON_XML if "authorities" in url else BOOK_XML).encode())

    monkeypatch.setattr(buecher.urllib.request, "urlopen", urlopen)
    fake = FakeBedrock('Klar: {"series": "Flammengeküsst", "gender": "m", "country": "GB"}')
    monkeypatch.setattr(buecher, "bedrock", fake)
    info = AUTHOR_INFO({"title": "Fourth Wing", "author": "Rebecca Yarros"})
    # GND geht vor Claude
    assert info == {"author_gender": "w", "author_country": "US", "series": "Flammengeküsst"}
    assert "nid%3D1302142720" in urls[1]
    assert "Flammengeküsst-Reihe" in fake.prompts[0]


def test_ohne_gnd_schaetzt_claude_und_unsinn_faellt_weg(monkeypatch):
    monkeypatch.setattr(buecher.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(b"<x/>"))
    monkeypatch.setattr(buecher, "bedrock", FakeBedrock('{"series": null, "gender": "w", "country": "Deutschland"}'))
    assert AUTHOR_INFO({"title": "X", "author": "Y"}) == {"author_gender": "w", "author_country": None, "series": None}
    monkeypatch.setattr(buecher, "bedrock", FakeBedrock("weiß nicht"))
    assert AUTHOR_INFO({"title": "X", "author": "Y"}) == {"author_gender": None, "author_country": None, "series": None}


def test_autorendaten_einmal_je_gelesenem_buch(monkeypatch):
    buecher.table.put_item(
        Item={**buecher.key(USER, "a1"), "title": "A", "author": "B", "status": "gelesen", "rating": 2}
    )
    buecher.table.put_item(Item={**buecher.key(USER, "a2"), "title": "C", "author": "D", "status": "merk"})
    monkeypatch.setattr(
        buecher, "author_info", lambda item: {"author_gender": "w", "author_country": "DE", "series": None}
    )
    books = {b["id"]: b for b in buecher.list_books(USER)}
    assert (books["a1"]["authorGender"], books["a1"]["authorCountry"], books["a1"]["series"]) == ("w", "DE", None)
    assert books["a2"]["authorGender"] is None
    monkeypatch.setattr(buecher, "author_info", lambda item: pytest.fail("schon nachgeschlagen"))
    buecher.list_books(USER)


def test_klappentext_ohne_html_gekuerzt():
    assert buecher.blurb_of("<p>Kurz &amp; gut</p>") == "Kurz &amp; gut"
    lang = buecher.blurb_of("wort " * 200)
    assert len(lang) <= 404 and lang.endswith(" …")


def test_werk_per_freier_suche_mit_nachname(monkeypatch):
    docs = [
        {"key": "/works/OL1W", "author_name": ["Jemand Anders"]},
        {"key": "/works/OL675783W", "author_name": ["Margaret Atwood"]},
    ]
    seen = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(request, timeout):
        seen.append(request.full_url)
        return Resp(json.dumps({"docs": docs}).encode())

    monkeypatch.setattr(buecher.urllib.request, "urlopen", urlopen)
    assert WORK_KEY("Der Report der Magd: Roman", "Margaret Atwood") == "/works/OL675783W"
    assert "q=Der+Report+der+Magd+Margaret+Atwood" in seen[0]
    assert WORK_KEY("Unbekannt", "Niemand Hier") is None


def test_notizen_je_buch_nur_fuer_mich_und_weg_mit_dem_buch():
    seed_sheet()
    url = "/api/books/sheet-0/notes"
    code, note = call("PUT", f"{url}/n1", {"quote": True, "text": " Satz ", "page": 42})
    assert (code, note["text"], note["page"], note["quote"]) == (200, "Satz", 42, True)
    assert call("PUT", f"{url}/n1", {"text": "neu"})[1]["added"] == note["added"]
    assert [n["text"] for n in call("GET", url)[1]] == ["neu"]
    assert call("GET", url, sub="u2", name="judith")[1] == []
    for bad in ({"text": " "}, {"text": "x", "page": 0}, {"text": "x" * 4001}):
        assert call("PUT", f"{url}/n2", bad)[0] == 400
    assert call("PUT", "/api/books/fehlt/notes/n1", {"text": "x"})[0] == 404
    call("PUT", f"{url}/n2", {"text": "zwei"})
    assert call("DELETE", f"{url}/n2")[0] == 204
    assert len(call("GET", "/api/notes")[1]) == 1
    call("DELETE", "/api/books/sheet-0")
    assert call("GET", "/api/notes")[1] == []


DNB_2027 = """<datafield tag="263" ind1=" " ind2=" "><subfield code="a">202701</subfield></datafield>
<datafield tag="264" ind1=" " ind2="1"><subfield code="c">2027</subfield></datafield>"""


def test_erscheinungstermin_monat_dann_tag(monkeypatch):
    monkeypatch.setattr(buecher, "today", lambda: "2026-12-28")
    monkeypatch.setattr(buecher, "dnb_records", lambda title, author: [DNB_2027])

    def limit(**params):
        raise urllib.error.URLError("429")

    monkeypatch.setattr(buecher, "google", limit)
    new = {
        "googleId": "n1",
        "title": "Neu",
        "author": "A B",
        "published": "2027",
        "status": "merk",
        "cover": "https://x/c",
    }
    assert buecher.add(USER, new)["published"] == "2027-01"  # Google gesperrt: der Monat reicht

    found = [
        vol("a", "Neu", "A B", "2027-03-01"),
        vol("b", "Neu", "A B", "2027-01-18"),
        vol("c", "Fremd", "C", "2027-01-02"),
    ]
    monkeypatch.setattr(buecher, "google", lambda **params: found)
    assert buecher.list_books(USER)[0]["published"] == "2027-01"  # heute schon nachgesehen
    monkeypatch.setattr(buecher, "today", lambda: "2026-12-29")
    assert buecher.list_books(USER)[0]["published"] == "2027-01-18"  # Tag nur passend zum Monat der DNB


def test_erschienene_buecher_werden_nicht_nachgeschlagen(monkeypatch):
    monkeypatch.setattr(buecher, "today", lambda: "2026-12-28")
    monkeypatch.setattr(buecher, "release_date", lambda item: pytest.fail("kein Nachschlagen"))
    for published in ("2025", "2026-11", "2026-12-27"):
        buecher.fill_releases([{**buecher.key(USER, "o"), "title": "Alt", "status": "merk", "published": published}])


def test_erschienenes_buch_nimmt_nicht_das_taschenbuch(monkeypatch):
    """Gelbe Monster: Hardcover 2026 ist da, das Taschenbuch kommt im April 2027."""
    monkeypatch.setattr(buecher, "today", lambda: "2026-12-28")
    paperback = DNB_2027.replace("202701", "202704")
    hardcover = '<datafield tag="264" ind1=" " ind2="1"><subfield code="c">2026</subfield></datafield>'
    monkeypatch.setattr(buecher, "dnb_records", lambda title, author: [paperback, hardcover])
    monkeypatch.setattr(buecher, "google", lambda **params: [vol("p", "Gelbe Monster", "Clara L", "2027-04-19")])
    book = {**buecher.key(USER, "g"), "title": "Gelbe Monster", "author": "Clara L", "status": "merk"}
    for wrong in ("2027-04", "2027-04-19"):
        buecher.fill_releases([{**book, "published": wrong}])
        assert buecher.books_of(USER)[0]["published"] == "2026"


def test_bekannter_tag_bleibt_ohne_google(monkeypatch):
    monkeypatch.setattr(buecher, "today", lambda: "2026-12-28")
    monkeypatch.setattr(buecher, "release_date", lambda item: "2027-01")
    book = {**buecher.key(USER, "t"), "title": "T", "status": "merk", "published": "2027-01-12"}
    buecher.fill_releases([book])
    assert book["published"] == "2027-01-12"


def test_old_hearts_wait_for_new_stars(db):
    """Alte Herzen zählen nicht mehr als Bewertung, bleiben aber sichtbar; das Buch bleibt änderbar."""
    old = {"title": "A", "author": "B", "status": "gelesen", "year": 2025}
    buecher.table.put_item(Item={**buecher.key(USER, "h"), **old, "rating": 3})
    buecher.table.put_item(Item={**buecher.key(USER, "x"), **old, "rating": 0})
    b = buecher.update(USER, "h", {"pages": 200})
    assert (b["rating"], b["oldHearts"], b["pages"], b["year"]) == (None, 3, 200, 2025)
    b = buecher.update(USER, "h", {"status": "gelesen", "rating": 5})
    assert (b["rating"], b["oldHearts"], b["year"]) == (5, None, 2025)
    assert b["ratedAt"]  # Reihenfolge der Vergleichsbücher beim Bewerten
    aborted = buecher.to_dto(buecher.table.get_item(Key=buecher.key(USER, "x"))["Item"])
    assert (aborted["rating"], aborted["oldHearts"]) == (0, None)
