import io
import json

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


def test_suche_liefert_https_cover():
    r = buecher.search("crouch")
    assert r[0] == {
        "googleId": "x1",
        "title": "Dark Matter",
        "author": "Blake Crouch",
        "published": "2016",
        "cover": "https://books.google.com/c?id=x1",
        "genre": None,
        "pages": None,
        "blurb": None,
    }


def test_suche_ohne_akzente_ein_treffer_je_werk(monkeypatch):
    asked = []

    def google(**kw):
        asked.append((kw["q"], kw.get("langRestrict")))
        return [
            vol("a", "Wenig", "Saša Stanišić", votes=1),
            vol("b", "Viel", "Saša Stanišić", votes=50),
        ]

    monkeypatch.setattr(buecher, "google", google)
    hits = buecher.search("Saša Stanišić")
    assert asked == [("Saša Stanišić", "de"), ("Saša Stanišić", None), ("Sasa Stanisic", "de"), ("Sasa Stanisic", None)]
    assert [h["title"] for h in hits] == ["Viel", "Wenig"]
    assert "votes" not in hits[0] and "lang" not in hits[0]
    assert buecher.fold("Čapek") == "Capek"


def test_suche_gruppiert_ausgaben_und_wirft_muell_raus(monkeypatch):
    rowling = "J.K. Rowling"
    monkeypatch.setattr(
        buecher,
        "google",
        lambda **kw: [
            vol("box", "Harry Potter", "J. K. Rowling", "2018", votes=900),
            vol("e15", "Harry Potter und die Kammer des Schreckens", rowling, "2015", cover=False),
            vol("stud", "Harry Potter - Forschung", "Christine Garbe", "2006"),
            {"id": "leer", "volumeInfo": {"language": "de"}},
            vol("en", "Harry Potter and the Chamber of Secrets", rowling, "1999", lang="en"),
            vol("fr", "Harry Potter et la Chambre des Secrets", rowling, "1999", lang="fr"),
            vol("s16", "Harry Potter und die Kammer des Schreckens (Schmuckausgabe) (Harry Potter 2)", rowling, "2016"),
            vol("e00", "Harry Potter und die Kammer des Schreckens", rowling, "2000", cover=False),
            vol("hb", "Harry Potter und die Kammer des Schreckens - Hörbuch", rowling, "2010"),
        ],
    )
    hits_all = buecher.google()
    hits = buecher.search("Harry Potter Schreckens")
    assert [(h["googleId"], h["title"], h["published"]) for h in hits] == [
        ("s16", "Harry Potter und die Kammer des Schreckens", "2000"),
        ("box", "Harry Potter", "2018"),
        ("en", "Harry Potter and the Chamber of Secrets", "1999"),
    ]
    assert len(buecher.search("Harry Potter", editions=True)) == 9
    # Nur Nachname: ihre Bücher vor der Studie, die „Rowling“ im Titel trägt
    monkeypatch.setattr(
        buecher,
        "google",
        lambda **kw: [
            vol("bio", "J. K. Rowling", "Colleen Sexton", "2005", votes=50),
            vol("hp1", "Harry Potter und der Stein der Weisen", rowling, "1998"),
        ],
    )
    assert [h["googleId"] for h in buecher.search("Rowling")] == ["hp1", "bio"]
    monkeypatch.setattr(buecher, "google", lambda **kw: hits_all)
    by_author = buecher.search('inauthor:"J. K. Rowling"')
    assert [h["googleId"] for h in by_author] == ["s16", "box", "en"]  # meiste Ausgaben zuerst, ohne Garbe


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
    status, body = call("PUT", "/api/books/x1", {"status": "gelesen", "rating": 5})
    assert status == 400
    assert call("PUT", "/api/books/nix", {"status": "merk"})[0] == 404
    assert [b["id"] for b in call("GET", "/api/books")[1]] == ["x1"]
    status, _ = call("DELETE", "/api/books/x1")
    assert status == 204


def test_suche_meldet_google_fehler(profile, monkeypatch):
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


def test_cover_aus_anderer_ausgabe(monkeypatch):
    def google(q, **params):
        if q.startswith("intitle"):
            return [vol("a", "Eva", "Verena Kessler", cover=False), vol("w", "8 Wochen", "Eva Lohmann")]
        return [vol("x", "Evangelium", "Jemand"), vol("b", "Eva: Roman", "Verena Kessler")]

    monkeypatch.setattr(buecher, "google", google)
    assert buecher.lookup("Eva", "Verena Kessler")["googleId"] == "b"
    assert buecher.lookup("Kuckuckskind", "Eva Lohmann") is None  # lieber Platzhalter als falsches Cover
    panem = buecher.volume(vol("p", "Die Tribute von Panem X. Das Lied von Vogel und Schlange", "Suzanne Collins"))
    assert buecher.matches(panem, "Die Tribute von Panem X \u2013 Das Lied von Vogel und Schlange", "Suzanne Collins")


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
    def google(**params):
        info = {"title": "Dark Matter", "authors": ["Blake Crouch"], "categories": ["Fiction / Thrillers / General"]}
        return [{"id": "d", "volumeInfo": info}]

    seen = []
    monkeypatch.setattr(buecher, "google", google)
    monkeypatch.setattr(buecher, "dnb_hints", lambda t, a: ["Krimis, Thriller, Spionage", "B"])
    top3 = ["Krimi & Thriller", "Science-Fiction", "Gegenwartsroman"]
    monkeypatch.setattr(buecher, "classify", lambda t, a, hints: seen.append(hints) or top3)
    buecher.add(USER, {"googleId": "d1", "title": "Dark Matter", "author": "Blake Crouch", "status": "merk"})
    assert [(b["genre"], b["genres"]) for b in buecher.list_books(USER)] == [("Krimi & Thriller", top3)]
    assert seen == [["Krimis, Thriller, Spionage", "B", "Google: Thriller"]]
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


def test_seitenzahl_dnb_dann_google_dann_open_library(monkeypatch):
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
    monkeypatch.setattr(
        buecher,
        "google",
        lambda **p: [
            {"id": "g", "volumeInfo": {"title": "Kuckuckskind", "authors": ["Eva Lohmann"], "pageCount": 240}}
        ],
    )
    assert PAGE_COUNT("Kuckuckskind", "Eva Lohmann") == 240
    monkeypatch.setattr(buecher, "google", lambda **p: [])
    monkeypatch.setattr(buecher, "openlibrary_docs", lambda t, a, f: [{"number_of_pages_median": 300}])
    assert PAGE_COUNT("Kuckuckskind", "Eva Lohmann") == 300
    monkeypatch.setattr(buecher, "openlibrary_docs", lambda t, a, f: [])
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


def test_suche_blaettert_per_startindex(monkeypatch):
    seen = []
    monkeypatch.setattr(buecher, "google", lambda **kw: seen.append(kw.get("startIndex")) or [])
    assert buecher.search("crouch", page=2) == []
    assert set(seen) == {80}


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


def test_klappentext_verlag_vor_google_und_gemerkt(monkeypatch):
    google = [
        {
            "id": "g1",
            "volumeInfo": {"title": "Dark Matter", "authors": ["Blake Crouch"], "description": "<p>Google</p>"},
        }
    ]
    monkeypatch.setattr(buecher, "google", lambda **kw: google)
    monkeypatch.setattr(buecher, "dnb_records", lambda title, author: [])

    def get(title, book_id="g1"):
        return call("GET", "/api/blurb", query={"id": book_id, "title": title, "author": "Blake Crouch"})

    assert get("Dark Matter") == (200, {"blurb": "Google"})
    assert get("Recursion", "r9") == (200, {"blurb": None})  # fremder Treffer zählt nicht
    google[0]["id"] = "neu"
    google[0]["volumeInfo"]["description"] = "anders"
    assert get("Dark Matter") == (200, {"blurb": "Google"})  # aus der Tabelle

    ed = {"title": "Recursion", "year": 2020, "blurb_url": "https://services.dnb.de/plus/x"}
    monkeypatch.setattr(werke, "edition", lambda record: ed)
    monkeypatch.setattr(werke, "dnb_blurb", lambda url: "Verlag")
    monkeypatch.setattr(buecher, "dnb_records", lambda title, author: ["marc"])
    assert get("Recursion", "r9") == (200, {"blurb": "Verlag"})
