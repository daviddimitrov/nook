import time

import pytest

import buecher
import freunde
import signup
import umzug
from conftest import call, create


def login(sub, name):
    call("GET", "/api/me", sub=sub, name=name)


def as_(sub, name):
    return lambda method, path, body=None, query=None: call(method, path, body, query, sub=sub, name=name)


@pytest.fixture
def people(profile):
    login("u2", "judith")
    login("u3", "lena")
    return as_("u1", "david"), as_("u2", "judith"), as_("u3", "lena")


def befreunden(a, b, b_id, a_id):
    assert a("POST", "/api/requests", {"id": b_id})[1] == {"state": "out"}
    assert b("POST", f"/api/requests/{a_id}/accept")[0] == 204


def test_ohne_login_401_und_unbekannte_route():
    assert call("GET", "/api/books", sub=None)[0] == 401
    assert call("GET", "/api/nix")[0] == 404
    assert call("POST", "/api/books", raw="kaputt")[0] == 400


def test_einladung_oeffentlich_pruefen_immer_neu_14_tage(profile, monkeypatch):
    assert call("GET", "/api/me")[1] == {"name": "david", "avatar": freunde.avatar_of("u1"), "recGenres": {}}
    code = call("POST", "/api/invite")[1]["invite"]
    assert call("GET", f"/api/invite/{code}", sub=None) == (200, {"name": "david"})
    new = call("POST", "/api/invite")[1]["invite"]
    assert new != code
    assert call("GET", f"/api/invite/{code}", sub=None)[0] == 200  # alter Link gilt weiter
    assert freunde.invite_owner("../x") is None
    later = time.time() + 15 * 86400
    monkeypatch.setattr(freunde.time, "time", lambda: later)
    assert call("GET", f"/api/invite/{code}", sub=None)[0] == 404  # abgelaufen


def test_profilbild_waehlen_und_standard(profile):
    start = call("GET", "/api/me")[1]["avatar"]
    assert start in freunde.AVATARS
    assert call("PUT", "/api/me", {"avatar": "36"})[0] == 204
    assert call("GET", "/api/me")[1]["avatar"] == "36"
    assert call("PUT", "/api/me", {"avatar": "drache.gold"})[0] == 400
    assert call("PUT", "/api/me", {"avatar": "nix"})[0] == 400


def test_registrieren_nur_mit_link_und_gueltigem_namen(profile):
    code = freunde.invite_code("u1")
    ev = lambda name, invite: {  # noqa: E731
        "userName": name,
        "request": {"validationData": {"invite": invite}, "userAttributes": {"email": "x@y.z"}},
    }
    out = signup.handler(ev("lena.k", code), None)
    assert out["response"] == {"autoConfirmUser": True, "autoVerifyEmail": True}
    with pytest.raises(ValueError, match="Einladung"):
        signup.handler(ev("lena", "falsch"), None)
    with pytest.raises(ValueError, match="Benutzername"):
        signup.handler(ev("Lena!", code), None)
    assert signup.handler(ev("MoonBoy", code), None)["response"]["autoConfirmUser"] is True


def test_startlink_fuer_das_erste_konto(monkeypatch):
    monkeypatch.setenv("NOOK_START_INVITE", "s" * 20)
    assert call("GET", f"/api/invite/{'s' * 20}", sub=None) == (200, {"name": "Purl"})
    monkeypatch.setenv("NOOK_START_INVITE", "kurz")  # zu kurze Startcodes gelten nie
    assert call("GET", "/api/invite/kurz12", sub=None)[0] == 404


def test_name_wie_gewaehlt_suche_ohne_gross_klein(profile):
    call("GET", "/api/me", sub="m", name="MoonBoy")
    assert call("GET", "/api/users", query={"name": "moonboy"})[1] == {
        "id": "m",
        "name": "MoonBoy",
        "avatar": freunde.avatar_of("m"),
        "state": "none",
    }


def test_suche_nur_exakt_und_anfrage_annehmen(people):
    david, judith, lena = people
    assert david("GET", "/api/users", query={"name": "jud"})[0] == 404
    assert david("GET", "/api/users", query={"name": "david"})[0] == 404  # sich selbst nicht
    assert david("GET", "/api/users", query={"name": " Judith "})[1] == {
        "id": "u2",
        "name": "judith",
        "avatar": freunde.avatar_of("u2"),
        "state": "none",
    }
    befreunden(david, judith, "u2", "u1")
    assert david("GET", "/api/users", query={"name": "judith"})[1]["state"] == "friend"
    assert david("POST", "/api/requests", {"id": "u2"})[1] == {"state": "friend"}
    assert david("POST", "/api/requests", {"id": "u1"})[0] == 400
    assert david("POST", "/api/requests", {"id": "gibtsnicht"})[0] == 400
    # Lena fragt David, David fragt zurück: sofort verbunden
    lena("POST", "/api/requests", {"id": "u1"})
    assert david("GET", "/api/users", query={"name": "lena"})[1]["state"] == "in"
    assert lena("GET", "/api/users", query={"name": "david"})[1]["state"] == "out"
    assert david("GET", "/api/friends")[1]["incoming"] == [
        {"id": "u3", "name": "lena", "avatar": freunde.avatar_of("u3")}
    ]
    assert david("POST", "/api/requests", {"id": "u3"})[1] == {"state": "friend"}
    assert [f["name"] for f in david("GET", "/api/friends")[1]["friends"]] == ["judith", "lena"]
    assert david("POST", "/api/requests/u3/accept")[0] == 400  # keine offene Anfrage mehr


def test_ablehnen_und_entfernen(people):
    david, judith, _ = people
    david("POST", "/api/requests", {"id": "u2"})
    assert judith("DELETE", "/api/requests/u1")[0] == 204
    assert david("GET", "/api/friends")[1]["outgoing"] == []
    befreunden(david, judith, "u2", "u1")
    assert judith("DELETE", "/api/friends/u1")[0] == 204
    assert david("GET", "/api/friends")[1]["friends"] == []


def gelesen(sub, bid, title, rating, year=2026, author="Eva Muster", pages=None):
    item = {**buecher.key(sub, bid), "title": title, "author": author, "status": "gelesen", "rating": rating}
    item |= {"year": year, **({"pages": pages} if pages else {})}
    buecher.table.put_item(Item=item)


def test_gemeinsam_gelesen_und_rueckblick(people, monkeypatch):
    for f in (
        "fill_covers",
        "fill_genres",
        "fill_first_years",
        "fill_releases",
        "fill_works",
        "fill_pages",
        "fill_authors",
    ):
        monkeypatch.setattr(buecher, f, lambda *a: None)
    david, judith, lena = people
    befreunden(david, judith, "u2", "u1")
    befreunden(david, lena, "u3", "u1")
    gelesen("u1", "a", "Eva", 2, pages=200)
    gelesen("u1", "b", "Heimat: Roman", 3, year=2025)
    gelesen("u2", "x", "Eva", 3, pages=300)  # andere Ausgabe, gleicher Titel und Autor
    gelesen("u2", "y", "Geheim", 1, pages=100)
    gelesen("u2", "z", "Heimat", 1, year=2025, author="Andere Person")  # anderer Autor
    gelesen("u3", "b", "Heimat: Roman", 2, year=2025)
    friends = {f["name"]: f["common"] for f in david("GET", "/api/friends")[1]["friends"]}
    assert friends == {"judith": 1, "lena": 1}
    common = david("GET", "/api/friends/u2/common")[1]
    assert [(b["title"], b["mine"], b["theirs"]) for b in common] == [("Eva", 2, 3)]
    assert david("GET", "/api/friends/u9/common")[0] == 404
    status, body = david("GET", "/api/books/together", query={"year": "2026"})
    assert status == 200
    j = next(p for p in body if p["name"] == "judith")
    assert j["avatar"]  # Profilbild für die Rangliste im Rückblick
    shared = [b for b in j["books"] if b["title"]]
    assert [(b["title"], b["rating"], b["pages"]) for b in shared] == [("Eva", 3, 300)]
    hidden = next(b for b in j["books"] if not b["title"])
    assert hidden == {"rating": 1, "pages": 100, "id": "", "title": "", "author": "", "cover": None}
    assert next(p for p in body if p["name"] == "lena")["books"] == []  # Freunde ohne Bücher bleiben drin
    assert david("GET", "/api/books/together", query={"year": "x"})[0] == 400
    gelesen("u3", "a", "Eva", 0)  # abgebrochen zählt mit
    ratings = david("GET", "/api/books/a/friends")[1]
    assert [(f["name"], f["rating"]) for f in ratings] == [("judith", 3), ("lena", 0)]
    assert david("GET", "/api/books/nix/friends")[0] == 404
    assert david("GET", "/api/books/together", query={"year": "alle"})[0] == 200


def test_teilen_nur_an_freunde_mit_herz_zurueck(people):
    david, judith, lena = people
    befreunden(david, judith, "u2", "u1")
    david("POST", "/api/books", {"googleId": "g1", "title": "Eva", "status": "lese", "cover": "https://c"})
    assert david("POST", "/api/shares", {"bookId": "g1", "kind": "bewertet", "to": ["u2"]})[0] == 400
    assert david("POST", "/api/shares", {"bookId": "g1", "kind": "lese", "to": ["u3"]})[0] == 400  # kein Freund
    assert david("POST", "/api/shares", {"bookId": "g1", "kind": "x", "to": ["u2"]})[0] == 400
    assert david("POST", "/api/shares", {"bookId": "nix", "kind": "lese", "to": ["u2"]})[0] == 404
    assert david("POST", "/api/shares", {"bookId": "g1", "kind": "lese", "to": ["u2"]})[1] == {"sent": 1}
    david("PUT", "/api/books/g1", {"status": "gelesen", "rating": 3})
    david("POST", "/api/shares", {"bookId": "g1", "kind": "bewertet", "to": ["u2"]})
    bubbles = judith("GET", "/api/shares")[1]
    assert [(b["kind"], b["rating"], b["name"]) for b in bubbles] == [("bewertet", 3, "david"), ("lese", None, "david")]
    assert bubbles[0]["book"] == {"title": "Eva", "cover": "https://c"}
    assert lena("GET", "/api/shares")[1] == []
    assert judith("POST", f"/api/shares/{bubbles[0]['id']}/heart")[0] == 204
    assert judith("POST", f"/api/shares/{bubbles[0]['id']}/heart")[0] == 404
    [back] = david("GET", "/api/shares")[1]
    assert (back["kind"], back["name"], back["bookId"]) == ("herz", "judith", "g1")
    assert david("POST", f"/api/shares/{back['id']}/heart")[0] == 404  # Herz auf Herz gibt es nicht
    assert judith("DELETE", f"/api/shares/{bubbles[1]['id']}")[0] == 204
    assert judith("GET", "/api/shares")[1] == []


def test_blasen_laufen_ab(people, monkeypatch):
    david, judith, _ = people
    befreunden(david, judith, "u2", "u1")
    david("POST", "/api/books", {"googleId": "g1", "title": "Eva", "status": "merk"})
    david("POST", "/api/shares", {"bookId": "g1", "kind": "merk", "to": ["u2"]})
    later = time.time() + 15 * 86400
    monkeypatch.setattr(freunde.time, "time", lambda: later)
    assert judith("GET", "/api/shares")[1] == []


def test_umzug_aus_quarto_einmalig(profile, monkeypatch):
    create("quarto")
    qt = umzug.quarto_table()
    qt.put_item(Item={"PK": "USER#q1", "SK": "PROFILE", "name": "David"})
    qt.put_item(Item={"PK": "USER#q1", "SK": "BOOK#sheet-0", "title": "Eva", "status": "gelesen", "rating": 3})
    qt.put_item(Item={"PK": "USER#q1", "SK": "BOOK_SEED#v1"})
    qt.put_item(Item={"PK": "USER#q2", "SK": "BOOK#x", "title": "Fremd", "status": "merk"})
    monkeypatch.setenv("NOOK_IMPORT", "David=David, lena=niemand")
    for f in (
        "fill_covers",
        "fill_genres",
        "fill_first_years",
        "fill_releases",
        "fill_works",
        "fill_pages",
        "fill_authors",
    ):
        monkeypatch.setattr(buecher, f, lambda *a: None)
    assert [b["id"] for b in call("GET", "/api/books")[1]] == ["sheet-0"]
    qt.put_item(Item={"PK": "USER#q1", "SK": "BOOK#neu", "title": "Neu", "status": "merk"})
    assert len(call("GET", "/api/books")[1]) == 1  # nur einmal
    assert umzug.run("u3", "lena") is False  # kein Quarto-Profil
    assert umzug.run("u4", "jonas") is False  # nicht in der Liste


class FakeCognito:
    def __init__(self, ok=True):
        self.ok, self.deleted = ok, []

    def initiate_auth(self, **kw):
        if not self.ok:
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "NotAuthorizedException", "Message": "x"}}, "InitiateAuth")
        assert kw["AuthParameters"] == {"USERNAME": "david", "PASSWORD": "geheim123"}
        return {"AuthenticationResult": {"AccessToken": "at"}}

    def delete_user(self, AccessToken):
        self.deleted.append(AccessToken)


def test_konto_loeschen_braucht_passwort_und_raeumt_alles_auf(people, monkeypatch):
    import session

    david, judith, lena = people
    befreunden(david, judith, "u2", "u1")
    david("POST", "/api/requests", {"id": "u3"})
    code = david("POST", "/api/invite")[1]["invite"]
    book = buecher.add("u1", {"googleId": "g1", "title": "Momo", "author": "Ende", "status": "lese"})
    assert david("POST", "/api/shares", {"bookId": book["id"], "kind": "lese", "to": ["u2"]})[0] == 200
    judith_share = buecher.add("u2", {"googleId": "g2", "title": "Emil", "author": "Kästner", "status": "lese"})
    judith("POST", "/api/shares", {"bookId": judith_share["id"], "kind": "lese", "to": ["u1"]})

    fake = FakeCognito(ok=False)
    monkeypatch.setattr(session, "cognito", lambda: fake)
    assert david("DELETE", "/api/me", {"password": "falsch"})[0] == 403
    assert david("DELETE", "/api/me", {})[0] == 400
    assert freunde.is_friend("u1", "u2")

    fake.ok = True
    assert david("DELETE", "/api/me", {"password": "geheim123"})[0] == 204
    assert fake.deleted == ["at"]
    left = [i for i in freunde.table.scan()["Items"] if "u1" in str(i)]
    assert left == []
    assert judith("GET", "/api/friends")[1]["friends"] == []
    assert judith("GET", "/api/shares")[1] == []
    assert lena("GET", "/api/friends")[1]["incoming"] == []
    assert freunde.invite_owner(code) is None
    assert judith("GET", "/api/users", query={"name": "david"})[0] == 404


def test_geliebt_und_unbekannt(people, monkeypatch):
    david, judith, _ = people
    befreunden(david, judith, "u2", "u1")
    gelesen("u1", "a", "Eva", 2)
    gelesen("u2", "x", "Eva", 3)  # andere Ausgabe, bei mir gelesen
    gelesen("u2", "m", "Merkbuch", 3)
    gelesen("u2", "n", "Nur zwei", 2)
    buecher.table.put_item(
        Item={**buecher.key("u1", "m"), "title": "Merkbuch", "author": "Eva Muster", "status": "merk"}
    )
    gelesen("u2", "k", "Kennst du nicht", 3)
    loved = david("GET", "/api/friends/u2/loved")[1]
    assert [b["title"] for b in loved] == ["Kennst du nicht"]  # Eva (gelesen), Merkbuch (gemerkt), 2 Herzen fallen raus
    assert david("GET", "/api/friends/u9/loved")[0] == 404


def test_dna_nur_zahlen_ohne_titel_und_nur_fuer_freunde(people):
    david, judith, _ = people
    befreunden(david, judith, "u2", "u1")
    gelesen("u2", "y", "Geheim", 1, pages=100)
    status, body = david("GET", "/api/friends/u2/dna")
    assert status == 200 and len(body) == 1
    assert body[0]["pages"] == 100 and body[0]["rating"] == 1
    assert "title" not in body[0] and "author" not in body[0] and "cover" not in body[0]
    assert david("GET", "/api/friends/u3/dna")[0] == 404


def test_uebersetzung_gleiches_werk_kein_tipp(people):
    david, judith, _ = people
    befreunden(david, judith, "u2", "u1")
    gelesen("u1", "a", "Der Report der Magd", 3, author="Margaret Atwood")
    gelesen("u2", "x", "The Handmaid's Tale", 3, author="Margaret Atwood")
    gelesen("u2", "y", "Oryx and Crake", 3, author="Margaret Atwood")
    for sub, bid, year in (("u1", "a", 1985), ("u2", "x", 1985), ("u2", "y", 2003)):
        buecher.table.update_item(
            Key=buecher.key(sub, bid), UpdateExpression="SET first_year = :y", ExpressionAttributeValues={":y": year}
        )
    assert [b["title"] for b in david("GET", "/api/friends/u2/common")[1]] == ["Der Report der Magd"]
    assert [b["title"] for b in david("GET", "/api/friends/u2/loved")[1]] == ["Oryx and Crake"]


def test_neue_konten_warten_auf_freigabe(people, monkeypatch):
    import push
    import session

    david, _, _ = people
    login("u9", "moonboy")
    boss = as_("u9", "moonboy")
    sent = []
    monkeypatch.setattr(push, "notify", lambda *a: sent.append(a))
    code = freunde.invite_code("u2")
    ev = lambda name: {"userName": name, "request": {"validationData": {"invite": code}, "userAttributes": {}}}  # noqa: E731
    signup.handler(ev("Maxi"), None)
    signup.handler(ev("tom"), None)
    maxi, tom = as_("n1", "Maxi"), as_("n2", "tom")

    # Wartet: nur /me, sonst 403, Push an moonboy, nicht auffindbar
    assert maxi("GET", "/api/me")[1]["pending"] is True
    assert maxi("GET", "/api/books")[0] == 403
    assert sent[0][0] == "u9" and "MAXI möchte rein. Eingeladen von JUDITH" in sent[0][2]
    assert david("GET", "/api/users", query={"name": "maxi"})[0] == 404
    tom("GET", "/api/me")
    assert "pending" not in david("GET", "/api/me")[1] and "freigaben" not in david("GET", "/api/me")[1]
    assert boss("GET", "/api/me")[1]["freigaben"] == 2
    assert [x["name"] for x in boss("GET", "/api/freigaben")[1]] == ["Maxi", "tom"]
    assert boss("GET", "/api/freigaben")[1][0]["by"] == "judith"
    assert david("GET", "/api/freigaben")[0] == 403
    assert david("POST", "/api/freigaben/n1")[0] == 403

    # Freigeben: darf alles, mit Einladerin befreundet
    assert boss("POST", "/api/freigaben/n1")[0] == 204
    assert "pending" not in maxi("GET", "/api/me")[1]
    assert maxi("GET", "/api/books")[0] == 200
    assert freunde.is_friend("n1", "u2")
    assert david("GET", "/api/users", query={"name": "maxi"})[0] == 200
    assert boss("POST", "/api/freigaben/n1")[0] == 400

    # Ablehnen: Daten und Cognito-Konto weg
    deleted = []
    fake = type("C", (), {"admin_delete_user": lambda self, **kw: deleted.append(kw["Username"])})()
    monkeypatch.setattr(session, "cognito", lambda: fake)
    monkeypatch.setenv("USER_POOL_ID", "pool")
    assert boss("DELETE", "/api/freigaben/n2")[0] == 204
    assert deleted == ["tom"]
    assert [i for i in freunde.table.scan()["Items"] if i["PK"] != "GONE" and "n2" in str(i)] == []
    assert boss("GET", "/api/freigaben")[1] == []
    # Alter Login des Abgelehnten legt kein neues Profil an
    assert tom("GET", "/api/me")[0] == 401
    assert freunde.get(freunde.user_key("n2", "PROFILE")) is None


def test_purge_raeumt_konto_ohne_login_auf(people):
    import api

    login("z1", "yes")
    assert api.handler({"purge": "yes"}, None) == {"ok": True}
    assert [i for i in freunde.table.scan()["Items"] if i["PK"] != "GONE" and "z1" in str(i)] == []
    assert call("GET", "/api/me", sub="z1", name="yes")[0] == 401
    assert call("GET", "/api/users", query={"name": "yes"})[0] == 404


def test_uebersetzung_ueber_open_library_werk(people, monkeypatch):
    """Erstausgabe-Jahr fehlt, das Werk stimmt: gemeinsam gelesen, kein Tipp. Werk kommt aus dem Nachtlauf,
    der Freund muss Purl nicht öffnen."""
    import empfehlungen

    monkeypatch.setattr(buecher, "work_key", lambda title, author: "/works/OL675783W")
    david, judith, _ = people
    befreunden(david, judith, "u2", "u1")
    gelesen("u1", "a", "Der Report der Magd", 2, author="Margaret Atwood")
    gelesen("u2", "x", "The Handmaid's Tale", 3, author="Margaret Atwood")
    assert david("GET", "/api/friends/u2/loved")[1] != []  # vor dem Nachtlauf noch kein Werk
    assert empfehlungen.nightly({"werke": 1}, None) == {"done": 0}
    assert [b["title"] for b in david("GET", "/api/friends/u2/common")[1]] == ["Der Report der Magd"]
    assert david("GET", "/api/friends/u2/loved")[1] == []


def test_baende_einer_reihe_anders_geschrieben():
    b = lambda sk, title: {"SK": sk, "title": title, "author": "J. R. R. Tolkien"}  # noqa: E731
    mein = b("a", "Die Gefährten (Der Herr der Ringe 1)")
    assert freunde.same_book(mein, b("x", "Der Herr der Ringe - Band 1 - Die Gefährten"))
    assert freunde.same_book(mein, b("x", "Der Herr der Ringe Bd. 1 Die Gefährten"))
    assert freunde.same_book(mein, b("x", "Der Herr der Ringe"))  # Gesamtausgabe
    assert not freunde.same_book(mein, b("x", "Die zwei Türme (Der Herr der Ringe 2)"))
    assert not freunde.same_book(mein, b("x", "Der Herr der Ringe - Band 2 - Die zwei Türme"))
    assert not freunde.same_book(b("a", "1984"), b("x", "1985"))
