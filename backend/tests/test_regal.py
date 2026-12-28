import base64

import api
import buecher
import empfehlungen
import regal
import suche
from conftest import USER, call

FOTO = base64.b64encode(b"jpeg").decode()
HIT = {"googleId": "g1", "title": "Dark Matter", "author": "Blake Crouch"}


def test_foto_liest_titel_und_schlaegt_nach(monkeypatch):
    answer = (
        '[{"title": "Dark Matter", "author": "Crouch"}, {"title": ""}, '
        '{"title": "Das Buch, von dem du dir wünschest", "author": null}]'
    )
    monkeypatch.setattr(empfehlungen, "claude", lambda *a, **k: answer)
    monkeypatch.setattr(
        suche,
        "search",
        lambda q, *a: [{**HIT, "title": "Ganz anderes Buch"}, HIT] if "Dark" in q else [{**HIT, "title": "Alphabet"}],
    )
    status, out = api.regal_foto({}, {}, {}, {"image": FOTO})
    assert status == 200 and len(out) == 2
    assert out[0]["hit"] == HIT and out[1]["hit"] is None


def test_foto_deckel_und_ohne_bild(monkeypatch):
    monkeypatch.setattr(empfehlungen, "claude", lambda *a, **k: None)
    assert api.regal_foto({}, {}, {}, {"image": FOTO})[0] == 429
    assert api.regal_foto({}, {}, {}, {})[0] == 400


def test_stapel_bis_fertig(profile, monkeypatch):
    status, added = call(
        "POST",
        "/api/regal",
        {
            "items": [
                {"title": "Dark Matter", "author": "Blake Crouch", "hit": HIT},
                {"title": "Eva", "author": ""},
                {"title": "Neu", "author": "A B", "hit": {**HIT, "googleId": "g3", "title": "Neu", "author": "A B"}},
                {"title": ""},
            ]
        },
    )
    assert status == 201 and len(added) == 4
    a, b, c, _ = (i["id"] for i in added)
    assert call("PUT", f"/api/regal/{a}", {"status": "gelesen"})[0] == 400  # Sterne fehlen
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


def test_alte_herzen_im_stapel_noch_mal_fragen(profile):
    buecher.table.put_item(
        Item={**regal.key(USER, "1"), "title": "A", "hit": HIT, "status": "gelesen", "rating": 3, "year": 0}
    )
    (item,) = call("GET", "/api/regal")[1]
    assert "status" not in item and "rating" not in item
