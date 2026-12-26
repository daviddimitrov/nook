"""Klappentexte: Handlung statt Hörbuch, Sonderausgabe, Werbung und Pressestimmen (Ticket 26.12.)."""

import pytest

import buecher
import werke
from conftest import call

PLOT = "Mark Watney ist auf dem Mars gestrandet und muss mit wenigen Vorräten überleben, bis Rettung kommt. " * 2
PLOT = PLOT.strip()


@pytest.mark.parametrize(
    "extra",
    [
        "Der SPIEGEL-Bestseller jetzt als Hardcover!",
        "»Unverschämt unterhaltsam!« DEUTSCHLANDFUNK KULTUR",
        "»Ein Buch wie ein guter,\nsehr langer Song.«\nRheinische Post",
        "Ungekürzte Lesung mit Richard Barenberg, 2 MP3-CDs, Laufzeit 12 Stunden.",
        "Die Schmuckausgabe mit farbigem Buchschnitt und Lesebändchen.",
        "Für alle Fans von Andy Weir",
    ],
)
def test_nur_die_handlung_bleibt(extra):
    assert werke.clean_blurb(f"{extra}\n{PLOT}\n{extra}") == PLOT


def test_satz_ueber_die_ausgabe_im_absatz_und_dialog_bleibt():
    assert werke.clean_blurb(f"{PLOT} Gelesen von David Nathan. Er kämpft weiter.") == f"{PLOT} Er kämpft weiter."
    frage = "„Was denkst du?“ Diese Frage stellt Emma immer wieder. Bis eines Tages niemand mehr antwortet."
    assert werke.clean_blurb(f"{frage}\n{PLOT}") == f"{frage}\n{PLOT}"
    assert werke.clean_blurb("Der große Bestseller!") is None and werke.clean_blurb(None) is None


def test_lang_mit_punkten():
    text = werke.clean_blurb("Wort " * 600)
    assert len(text) <= 2002 and text.endswith(" …")


def ausgabe(isbn, title="Der Marsianer", year=2020, pages=300, blurb=True):
    url = f"https://services.dnb.de/plus/{isbn}" if blurb else None
    return {"isbn": isbn, "title": title, "author": "Andy Weir", "year": year, "pages": pages, "blurb_url": url}


def test_beste_ausgabe_und_toter_link(monkeypatch):
    texts = {"audio": f"Ungekürzte Lesung, 2 CDs. {PLOT}", "buch": PLOT}

    def blurb(url):
        isbn = url.rsplit("/", 1)[1]
        if isbn not in texts:
            raise OSError("404")
        return texts[isbn]

    monkeypatch.setattr(werke, "dnb_blurb", blurb)
    assert werke.best_blurb([ausgabe("tot"), ausgabe("audio"), ausgabe("buch")]) == PLOT
    assert werke.best_blurb([ausgabe("audio")]) == PLOT  # nur Hörbuch: seine Handlung ohne die Hörbuch-Sätze
    with pytest.raises(OSError, match="404"):  # Störung ist nicht „kein Text“
        werke.best_blurb([ausgabe("tot")])
    assert werke.best_blurb([ausgabe("x", blurb=False)]) is None


def test_ausgaben_gleicher_titel_zuerst_hoerbuch_nur_zur_not(monkeypatch):
    books = [
        ausgabe("film", "Der Marsianer — Das Buch zum Film", 2015),
        ausgabe("alt", year=2014),
        ausgabe("neu", year=2023),
        ausgabe("fremd", "Artemis"),
    ]
    asked = []
    monkeypatch.setattr(werke, "dnb", lambda cql, **kw: asked.append(cql) or books)
    assert [e["isbn"] for e in werke.editions("Der Marsianer", "Andy Weir")] == ["neu", "alt", "film"]
    assert len(asked) == 1 and "mat=books" in asked[0]
    books = [ausgabe("cd", pages=None)]
    monkeypatch.setattr(werke, "dnb", lambda cql, **kw: [] if "mat=books" in cql else books)
    assert [e["isbn"] for e in werke.editions("Der Marsianer", "Andy Weir")] == ["cd"]
    assert werke.editions("!", "X") == []


def test_verlag_vor_google_und_gemerkt(monkeypatch):
    info = {"title": "Dark Matter", "authors": ["Blake Crouch"], "description": f"<p>{PLOT}</p>"}
    google = [{"id": "g1", "volumeInfo": info}]
    monkeypatch.setattr(buecher, "google", lambda **kw: google)

    def get(title, book_id="g1"):
        return call("GET", "/api/blurb", query={"id": book_id, "title": title, "author": "Blake Crouch"})

    assert get("Dark Matter") == (200, {"blurb": PLOT})
    assert get("Recursion", "r9") == (200, {"blurb": None})  # fremder Treffer zählt nicht
    google.clear()
    assert get("Dark Matter") == (200, {"blurb": PLOT})  # aus der Tabelle
    monkeypatch.setattr(werke, "publisher_blurb", lambda title, author: "Verlag")
    assert get("Recursion", "r9") == (200, {"blurb": "Verlag"})
    # Vor dem 26.12. Gemerktes (Hörbuch-Texte) wird neu geholt
    key = {"PK": "BLURB", "SK": "darkmatterblakecrouch"}
    buecher.table.put_item(Item={**key, "text": "Hörbuch"})
    assert get("Dark Matter") == (200, {"blurb": "Verlag"})


def test_cover_eigene_ausgabe_zuerst(monkeypatch):
    monkeypatch.setattr(buecher, "dnb_cover", lambda isbn: None if isbn == "ohne" else f"https://dnb/{isbn}")
    monkeypatch.setattr(werke, "cover_width", lambda url: 410)
    assert werke.best_cover([ausgabe("a"), ausgabe("b")], "b") == "https://dnb/b"
    assert werke.best_cover([ausgabe("ohne"), ausgabe("a")]) == "https://dnb/a"
    assert werke.best_cover([]) is None


def test_stoerung_bleibt_offen_statt_fuer_immer_leer(monkeypatch):
    """Quelle gestört und Cover oder Text fehlt: nächstes Mal neu versuchen."""
    work = {"SK": "1", **ausgabe("1")}
    monkeypatch.setattr(werke, "openlibrary_pop", lambda *a: (0, None, None, None))
    monkeypatch.setattr(buecher, "google", lambda **kw: [])
    monkeypatch.setattr(werke, "best_cover", lambda *a: None)
    monkeypatch.setattr(werke, "dnb_blurb", lambda url: PLOT)
    assert werke.extras(work)["enriched"] == werke.ENRICH_V  # alle Quellen da, es gibt eben kein Cover

    def weg(*a):
        raise OSError("weg")

    monkeypatch.setattr(werke, "best_cover", weg)
    assert "enriched" not in werke.extras(work)
