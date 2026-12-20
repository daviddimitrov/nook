import base64

import api
import buecher
import empfehlungen
import regal
from conftest import USER, call

FOTO = base64.b64encode(b"jpeg").decode()
CROP = "data:image/jpeg;base64,AAAA"
HIT = {"googleId": "g1", "title": "Dark Matter", "author": "Blake Crouch"}


def test_foto_findet_rechtecke_ohne_doppelte(monkeypatch):
    answer = (
        '[{"x0": 5, "y0": 10, "x1": 50, "y1": 20}, {"x0": 6, "y0": 11, "x1": 49, "y1": 19},'
        ' {"x0": 5, "y0": 10, "x1": 5.2, "y1": 20}, {"x0": -3, "y0": 1, "x1": 9, "y1": 9},'
        ' {"x0": 60, "y0": 0, "x1": 70, "y1": 80}]'
    )
    monkeypatch.setattr(empfehlungen, "claude", lambda *a, **k: answer)
    status, out = api.regal_foto({}, {}, {}, {"image": FOTO})
    assert status == 200 and [b["x0"] for b in out] == [5, 60]


def test_lesen_liest_ausschnitte_und_schlaegt_nach(monkeypatch):
    seen = {}
    answer = (
        '[{"book": true, "title": "Dark Matter", "author": "Crouch", "turn": 270,'
        ' "x0": 10, "y0": 5, "x1": 60, "y1": 90},'
        ' {"book": true, "title": "Das Buch, von dem du dir wünschest", "author": null, "turn": 7},'
        ' {"book": false}]'
    )
    monkeypatch.setattr(empfehlungen, "claude", lambda p, m, img, **k: seen.update(n=len(img)) or answer)
    monkeypatch.setattr(
        buecher,
        "search",
        lambda q, *a: [{**HIT, "title": "Ganz anderes Buch"}, HIT] if "Dark" in q else [{**HIT, "title": "Alphabet"}],
    )
    status, out = api.regal_lesen({}, {}, {}, {"images": [FOTO, FOTO, FOTO]})
    assert status == 200 and seen["n"] == 3
    assert out[0]["hit"] == HIT and out[0]["turn"] == 270 and out[0]["box"]["x1"] == 60
    assert out[1]["hit"] is None and out[1]["turn"] == 0 and out[1]["box"] is None
    assert out[2]["book"] is False


def test_foto_deckel_und_ohne_bild(monkeypatch):
    monkeypatch.setattr(empfehlungen, "claude", lambda *a, **k: None)
    assert api.regal_foto({}, {}, {}, {"image": FOTO})[0] == 429
    assert api.regal_foto({}, {}, {}, {})[0] == 400
    assert api.regal_lesen({}, {}, {}, {"images": [FOTO]})[0] == 429
    assert api.regal_lesen({}, {}, {}, {"images": []})[0] == 400


def test_stapel_bis_fertig(profile, monkeypatch):
    status, added = call(
        "POST",
        "/api/regal",
        {
            "items": [
                {"title": "Dark Matter", "author": "Blake Crouch", "hit": HIT},
                {"title": "Eva", "author": "", "crop": CROP},
                {"title": "Neu", "author": "A B", "hit": {**HIT, "googleId": "g3", "title": "Neu", "author": "A B"}},
                {"title": ""},
            ]
        },
    )
    assert status == 201 and len(added) == 4 and added[1]["crop"] == CROP
    a, b, c, _ = (i["id"] for i in added)
    assert call("PUT", f"/api/regal/{a}", {"status": "gelesen"})[0] == 400  # Herzen fehlen
    assert call("PUT", f"/api/regal/{a}", {"status": "gelesen", "rating": 2, "year": 0})[0] == 200
    assert call("PUT", f"/api/regal/{b}", {"status": "merk"})[0] == 200  # ohne Treffer: wird übersprungen
    assert call("PUT", f"/api/regal/{c}", {"status": "lese"})[0] == 200
    assert [i.get("status") for i in call("GET", "/api/regal")[1]] == ["gelesen", "merk", "lese", None]
    assert call("POST", "/api/regal/fertig")[1] == {"imported": 2}
    books = {x["title"]: x for x in call("GET", "/api/books")[1]}
    assert books["Dark Matter"]["status"] == "gelesen" and books["Dark Matter"]["rating"] == 2
    assert books["Neu"]["status"] == "lese"
    assert call("GET", "/api/regal")[1] == []


def test_schon_im_regal_wird_uebersprungen(profile):
    buecher.add(USER, {**HIT, "status": "merk"})
    _, (item,) = call("POST", "/api/regal", {"items": [{"title": "Dark Matter", "hit": {**HIT, "googleId": "andere"}}]})
    assert item["have"]
    call("PUT", f"/api/regal/{item['id']}", {"status": "merk"})
    assert call("POST", "/api/regal/fertig")[1] == {"imported": 0}


def test_per_titel_suchen_ersetzt_treffer_und_verwerfen(profile):
    _, (item,) = call("POST", "/api/regal", {"items": [{"title": "?"}]})
    _, out = call("PUT", f"/api/regal/{item['id']}", {"hit": HIT})
    assert out["hit"]["googleId"] == "g1"
    assert call("PUT", "/api/regal/gibtsnicht", {"status": "nein"})[0] == 404
    call("DELETE", "/api/regal")
    assert call("GET", "/api/regal")[1] == []
    assert regal.list_items(USER) == []
