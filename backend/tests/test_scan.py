import base64

import api
import buecher
import empfehlungen
import suche

VOLUME = {"id": "g1", "volumeInfo": {"title": "Dark Matter", "authors": ["Blake Crouch"]}}
FOTO = base64.b64encode(b"jpeg").decode()


def test_isbn_findet_ein_buch(monkeypatch):
    seen = {}
    monkeypatch.setattr(buecher, "google", lambda **kw: seen.update(kw) or [VOLUME])
    hits = suche.by_isbn("978-3-453-31836-4")
    assert seen["q"] == "isbn:9783453318364"
    assert [h["title"] for h in hits] == ["Dark Matter"]


def test_isbn_ungueltig_fragt_google_nicht(monkeypatch):
    monkeypatch.setattr(buecher, "google", lambda **kw: 1 / 0)
    assert suche.by_isbn("hallo") == []


def test_cover_foto_liest_titel_und_sucht(monkeypatch):
    answer = '{"title": "Dark Matter", "author": "Crouch"}'
    monkeypatch.setattr(empfehlungen, "claude", lambda prompt, month, image=None: answer if image == b"jpeg" else None)
    monkeypatch.setattr(suche, "search", lambda q, *a: [q])
    assert api.books_scan({}, {}, {}, {"image": FOTO}) == (200, ["Dark Matter Crouch"])


def test_cover_foto_deckel_erreicht(monkeypatch):
    monkeypatch.setattr(empfehlungen, "claude", lambda *a, **k: None)
    assert api.books_scan({}, {}, {}, {"image": FOTO})[0] == 429


def test_cover_foto_ohne_bild():
    assert api.books_scan({}, {}, {}, {})[0] == 400
