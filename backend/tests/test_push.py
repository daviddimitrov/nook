import urllib.error

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import push
from conftest import call
from test_freunde import people  # noqa: F401


def abo(name="a"):
    pub = ec.generate_private_key(ec.SECP256R1()).public_key()
    p256dh = push.b64u(pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    return {
        "endpoint": f"https://push.example/{name}",
        "keys": {"p256dh": p256dh, "auth": push.b64u(b"0123456789abcdef")},
    }


@pytest.fixture
def gesendet(monkeypatch):
    log = []
    monkeypatch.setattr(push, "send", lambda sub, msg: log.append((sub["endpoint"], msg)) or 201)
    return log


def test_schluessel_einmal_erzeugt_und_stabil(profile):
    push.vapid_keys.cache_clear()
    first = push.vapid_keys()
    push.vapid_keys.cache_clear()
    assert push.vapid_keys() == first
    assert call("GET", "/api/push/key")[1] == {"key": first["publicKey"]}
    assert push.vapid_header("https://push.example/x").startswith("vapid t=")


def test_abo_speichern_testen_und_loeschen(profile, gesendet):
    a = abo()
    assert call("POST", "/api/push", a)[0] == 204
    assert call("POST", "/api/push/test")[1] == {"sent": 1}
    assert gesendet[0][0] == a["endpoint"]
    assert call("DELETE", "/api/push", {"endpoint": a["endpoint"]})[0] == 204
    assert call("POST", "/api/push/test")[1] == {"sent": 0}


def test_ungueltiges_abo_400(profile):
    assert call("POST", "/api/push", {"endpoint": "http://x", "keys": {}})[0] == 400
    assert call("POST", "/api/push", {})[0] == 400


def test_totes_abo_wird_geloescht_fehler_bleiben_still(profile, monkeypatch):
    call("POST", "/api/push", abo())
    monkeypatch.setattr(push, "send", lambda sub, msg: 410)
    assert push.notify("u1", "t", "b") == 0
    monkeypatch.setattr(push, "send", lambda sub, msg: 1 / 0)
    call("POST", "/api/push", abo())
    assert push.notify("u1", "t", "b") == 0


def test_verschluesselung_und_versand(monkeypatch):
    body = push.encrypt(abo()["keys"]["p256dh"], abo()["keys"]["auth"], b"hallo")
    assert len(body) > 86 + 5 and body[16:20] == (4096).to_bytes(4, "big")

    seen = {}

    class Antwort:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake(request, timeout):
        seen["h"] = dict(request.header_items())
        return Antwort()

    monkeypatch.setattr(push.urllib.request, "urlopen", fake)
    monkeypatch.setattr(push, "vapid_header", lambda endpoint: "vapid x")
    assert push.send(abo(), {"title": "x"}) == 201
    assert seen["h"]["Content-encoding"] == "aes128gcm"
    with pytest.raises(ValueError):
        push.send({"endpoint": "http://x", "keys": abo()["keys"]}, {})

    def kaputt(request, timeout):
        raise urllib.error.HTTPError("u", 410, "gone", {}, None)

    monkeypatch.setattr(push.urllib.request, "urlopen", kaputt)
    assert push.send(abo(), {}) == 410

    def offline(request, timeout):
        raise OSError("weg")

    monkeypatch.setattr(push.urllib.request, "urlopen", offline)
    assert push.send(abo(), {}) == 0


def test_mitteilungen_bei_anfrage_annehmen_und_teilen(people, gesendet):  # noqa: F811
    david, judith, _ = people
    judith("POST", "/api/push", abo("judith"))
    david("POST", "/api/push", abo("david"))
    assert david("POST", "/api/requests", {"id": "u2"})[1] == {"state": "out"}
    assert gesendet[-1][1]["title"] == "Neue Freundschaftsanfrage"
    assert "david" in gesendet[-1][1]["body"]
    assert judith("POST", "/api/requests/u1/accept")[0] == 204
    assert gesendet[-1][0].endswith("/david") and gesendet[-1][1]["title"] == "Anfrage angenommen"
    # Gegenanfrage verbindet sofort
    judith("DELETE", "/api/friends/u1")
    david("POST", "/api/requests", {"id": "u2"})
    assert judith("POST", "/api/requests", {"id": "u1"})[1] == {"state": "friend"}
    assert gesendet[-1][1]["title"] == "Neue Freundschaft"


def test_mitteilung_beim_teilen(people, gesendet):  # noqa: F811
    david, judith, _ = people
    judith("POST", "/api/push", abo("judith"))
    david("POST", "/api/requests", {"id": "u2"})
    judith("POST", "/api/requests/u1/accept")
    david("POST", "/api/books", {"googleId": "g1", "title": "Eva", "status": "lese"})
    assert david("POST", "/api/shares", {"bookId": "g1", "kind": "lese", "to": ["u2"]})[1] == {"sent": 1}
    assert gesendet[-1][1]["title"] == "david teilt ein Buch" and gesendet[-1][1]["body"] == "Eva"


def test_jahresrueckblick_nur_wer_dieses_jahr_gelesen_hat(db, gesendet, monkeypatch):
    monkeypatch.setattr(push.buecher, "today", lambda: "2026-12-31")
    for u, book in {
        "u1": {"status": "gelesen", "stars": 2, "year": 2026},
        "u2": {"status": "gelesen", "stars": 2, "year": 2025, "reads": [{"year": 2026}]},
        "u3": {"status": "gelesen", "stars": 3, "year": 2025},
        "u4": {"status": "lese", "year": 2026},
        "u5": {"status": "gelesen", "rating": 3, "year": 2026, "reads": [{"year": 2026}]},  # noch alte Herzen
    }.items():
        db.put_item(Item={"PK": f"USER#{u}", "SK": "PROFILE"})
        db.put_item(Item={"PK": f"USER#{u}", "SK": "BOOK#b", "title": "T", **book})
        push.save_subscription(u, abo(u))
    assert push.new_year(None, None) == {"sent": 2}
    assert sorted(e for e, _ in gesendet) == ["https://push.example/u1", "https://push.example/u2"]
    assert gesendet[0][1]["title"] == "Dein Jahr 2026 in Büchern"


@pytest.mark.parametrize(
    ("published", "added", "today", "out"),
    [
        ("2027-01-15", "2026-12-28", "2027-01-15", True),
        ("2027-01-15", "2026-12-28", "2027-01-14", False),
        ("2027-01-15", "2026-12-28", "2027-01-21", True),  # Lauf ausgefallen: nachholen
        ("2027-01-15", "2026-12-28", "2027-01-22", False),
        ("2027-01-15", "2027-01-15", "2027-01-15", False),  # beim Merken schon da
        ("2027-04", "2026-12-28", "2027-04-30", False),
        ("2027-04", "2026-12-28", "2027-05-01", True),
        ("2026-12", "2026-11-28", "2027-01-01", True),
        ("2026", "2025-12-28", "2027-01-01", False),
        ("2027-13", "2026-12-28", "2027-01-01", False),
        (None, None, "2027-01-01", False),
    ],
)
def test_wann_ein_buch_als_erschienen_gilt(published, added, today, out):
    book = {"status": "merk", "published": published, "added": added}
    day = push.date.fromisoformat(today)
    assert push.just_out(book, day) is out
    assert not push.just_out({**book, "status": "lese"}, day)


def test_neuerscheinung_meldet_einmal_und_blase_bleibt_bis_zum_antippen(db, gesendet, monkeypatch):
    monkeypatch.setattr(push.buecher, "today", lambda: "2027-01-15")
    monkeypatch.setattr(push.buecher, "release_date", lambda item: item.get("neu") or item["published"])
    base = {"status": "merk", "published": "2027-01-15", "added": "2026-12-28"}
    for u, books in {
        "u1": {"a": {"title": "Eva"}, "b": {"title": "Alt", "published": "2020"}},
        "u2": {"a": {"title": "Eva"}, "c": {"title": "Gym"}},
        "u3": {"a": {"title": "Verschoben", "neu": "2027-02-20"}},
    }.items():
        db.put_item(Item={"PK": f"USER#{u}", "SK": "PROFILE"})
        for b, extra in books.items():
            db.put_item(Item={"PK": f"USER#{u}", "SK": f"BOOK#{b}", **base, **extra})
        push.save_subscription(u, abo(u))
    assert push.releases(None, None) == {"found": 3, "sent": 2}
    texts = {e[-2:]: (m["title"], m["body"]) for e, m in gesendet}
    assert texts == {
        "u1": ("Eva", "Ist heute erschienen"),
        "u2": ("2 Bücher deiner Merkliste sind da", "Eva, Gym"),
    }
    assert push.releases(None, None) == {"found": 0, "sent": 0}
    out = lambda: {b["SK"]: push.buecher.to_dto(b)["out"] for b in push.buecher.books_of("u1")}  # noqa: E731
    assert out() == {"BOOK#a": True, "BOOK#b": False}
    assert push.buecher.update("u1", "a", {"out": False})["out"] is False
    assert push.releases(None, None) == {"found": 0, "sent": 0}
    assert out()["BOOK#a"] is False
