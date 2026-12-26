"""Büchersuche über DNB und Open Library, Google nur als Reserve (Tickets 26.12.)."""

import pytest

import buecher
import suche
import werke


def ed(isbn, title, author, year=2020, pages=300, blurb=True, orig=None):
    return {
        "isbn": isbn,
        "title": title,
        "author": author,
        "orig_title": orig,
        "year": year,
        "pages": pages,
        "blurb_url": f"https://services.dnb.de/plus/{isbn}" if blurb else None,
    }


def vol(i, title, author, published="2019", cover=True, lang="de", votes=0):
    info = {"title": title, "authors": [author], "publishedDate": published, "language": lang, "ratingsCount": votes}
    if cover:
        info["imageLinks"] = {"thumbnail": f"https://ol/{i}"}
    return {"id": i, "volumeInfo": info}


@pytest.fixture
def quellen(monkeypatch):
    """dnb/ol: Treffer oder Fehler. asked: alle Abfragen. Google darf nur im eigenen Test gefragt werden."""
    q = {"dnb": [], "ol": [], "asked": []}

    def source(name):
        def fetch(*a, **kw):
            q["asked"].append((name, a, kw))
            if isinstance(q[name], Exception):
                raise q[name]
            return q[name]

        return fetch

    monkeypatch.setattr(werke, "dnb", source("dnb"))
    monkeypatch.setattr(buecher, "openlibrary_volumes", source("ol"))
    monkeypatch.setattr(buecher, "google", lambda **kw: pytest.fail("Google nur als Reserve"))
    return q


def test_ein_treffer_je_werk_mit_deutschem_titel_und_cover(quellen):
    quellen["dnb"] = [
        ed("1", "Der Astronaut", "Andy Weir", 2023, 554, orig="Project Hail Mary"),
        ed("2", "Der Astronaut — Roman", "Andy Weir", 2021, 560),
        ed("3", "Der Astronaut", "Andy Weir", 2026, None, blurb=False),
    ]
    quellen["ol"] = [
        vol("OL1W", "Project Hail Mary", "Andy Weir", "2021", lang="en", votes=900),
        vol("OL2W", "Project Hail Mary: Summary", "Irgend Wer", lang="en"),
        vol("OL3W", "Projet Dernière Chance", "Andy Weir", lang="fr"),
    ]
    (hit,) = suche.search("project hail mary")  # Zusammenfassung und Französisch gar nicht
    assert hit == {
        "googleId": "1",
        "title": "Der Astronaut",
        "author": "Andy Weir",
        "published": "2021",
        "cover": "/opac/mvb/cover?isbn=1&size=l",
        "genre": None,
        "pages": 554,
        "blurb": None,
    }


def test_beliebtes_und_genauer_titel_vorne(quellen):
    quellen["dnb"] = [
        ed("1", "Emma und der Hund", "Lisa Klein"),
        ed("2", "Emma", "Jane Austen"),
        ed("3", "Emma — Kalender", "Max Druck", pages=None),
    ]
    quellen["ol"] = [vol("OL1W", "Emma", "Jane Austen", "1815", votes=500)]
    hits = suche.search("emma")
    assert [h["googleId"] for h in hits] == ["2", "1", "3"]
    assert hits[0]["published"] == "1815"


def test_person_vor_buechern_ueber_sie(quellen):
    quellen["dnb"] = [
        ed("bio", "J. K. Rowling", "Colleen Sexton"),
        ed("hp", "Harry Potter und der Stein der Weisen", "J. K. Rowling"),
    ]
    assert [h["googleId"] for h in suche.search("Rowling")] == ["hp", "bio"]
    assert [h["googleId"] for h in suche.search("J. K. Rowling")] == ["hp", "bio"]
    assert [h["googleId"] for h in suche.search('inauthor:"J. K. Rowling"')] == ["hp"]
    assert any("atr=Rowling" in a[0] and "tit=" not in a[0] for n, a, _ in quellen["asked"] if n == "dnb")


def test_titel_der_auch_ein_nachname_ist(quellen):
    quellen["dnb"] = [ed("fremd", "Stille meditieren", "Joshua Holly"), ed("buch", "Holly", "Stephen King")]
    assert [h["googleId"] for h in suche.search("Holly")] == ["buch", "fremd"]


def test_duenne_beihefte_nicht_als_ausgabe(quellen):
    quellen["dnb"] = [
        ed("heft", "Holly", "Stephen King", 2025, 16),
        ed("buch", "Holly", "Stephen King", 2023, 639),
        ed("tb", "Holly", "Stephen King", 2024, 640),
    ]
    assert suche.search("Holly")[0]["googleId"] == "tb"


def test_ausgaben_einzeln_mit_cover(quellen):
    quellen["dnb"] = [ed("1", "Es", "Stephen King"), ed("2", "Es", "Stephen King", blurb=False)]
    quellen["ol"] = [vol("OL1W", "It", "Stephen King"), vol("OL2W", "It", "Stephen King", cover=False)]
    assert [h["googleId"] for h in suche.search("Es King", editions=True)] == ["1", "OL1W"]


def test_quelle_gestoert_andere_reicht_und_nichts_doppelt_gefragt(quellen):
    quellen["dnb"], quellen["ol"] = [ed("1", "Eva", "Verena Keßler")], OSError("weg")
    assert [h["googleId"] for h in suche.search("Eva")] == ["1"]
    n = len(quellen["asked"])
    suche.search("Eva")
    assert [name for name, *_ in quellen["asked"][n:]] == ["ol"]  # nur die gestörte noch einmal


def test_google_nur_wenn_beide_nichts_haben(quellen, monkeypatch):
    asked = []
    monkeypatch.setattr(buecher, "google", lambda **kw: asked.append(kw) or [vol("g", "Selten", "Eva Klein")])
    assert [h["googleId"] for h in suche.search("Selten")] == ["g"]
    assert suche.search("Selten", page=1) == []  # Ende der Liste ist kein Grund für Google
    assert suche.search("!?") == []
    assert len(asked) == 1


def test_blaettern(quellen):
    suche.search("crouch", page=2)
    assert {kw["startIndex"] for n, _, kw in quellen["asked"] if n == "ol"} == {80}
    assert {kw["start"] for n, _, kw in quellen["asked"] if n == "dnb"} == {201}


def test_isbn_reihenfolge(quellen, monkeypatch):
    quellen["dnb"] = [ed("9783453318364", "Dark Matter", "Blake Crouch")]
    assert suche.by_isbn("978-3-453-31836-4")[0]["title"] == "Dark Matter"
    assert quellen["asked"][0][1][0] == "num=9783453318364"
    suche.dnb.cache_clear()
    quellen["dnb"], quellen["ol"] = TimeoutError(), [vol("OL1W", "Dark Matter", "Blake Crouch")]
    assert suche.by_isbn("9783453318364")[0]["googleId"] == "OL1W"
