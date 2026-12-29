import json
import re
from datetime import date, timedelta
from decimal import Decimal

import pytest

import buecher
import empfehlungen
import freunde
import werke
from conftest import DNB, call

TODAY = date(2026, 12, 19)

ANALYSE = {
    "genres": ["Fantasy/Dark Fantasy"],
    "tempo": "rasant",
    "laenge": "lang",
    "ton": "duester",
    "welt": "fantastisch",
    "komplexitaet": "linear",
    "spannung": "hoch",
    "themen": ["Macht"],
    "reihe": None,
    "konfidenz": 0.9,
}


def marc(isbn, title, author, year=2026, orig=None, pages=None, genre="Fantasy", planned=None, blurb=False):
    """Ein DNB-Datensatz (MARC21-xml) wie von der SRU-Schnittstelle."""
    field = lambda tag, code, value: (  # noqa: E731
        f'<datafield tag="{tag}" ind1=" " ind2=" "><subfield code="{code}">{value}</subfield></datafield>'
    )
    return (
        '<record xmlns="http://www.loc.gov/MARC21/slim">'
        + field("020", "a", isbn)
        + field("100", "a", author)
        + field("245", "a", title)
        + (field("240", "a", orig) if orig else "")
        + field("264", "c", str(year))
        + (field("263", "a", planned) if planned else "")
        + (field("856", "u", f"https://services.dnb.de/plus/idn/{isbn}/blurb/") if blurb else "")
        + (field("300", "a", f"{pages} Seiten") if pages else "")
        + field("655", "a", genre)
        + "</record>"
    )


def book(db, sub, gid, title, author, rating, year=2026, genre="Fantasy", status="gelesen"):
    item = {"PK": f"USER#{sub}", "SK": f"BOOK#{gid}", "title": title, "author": author, "status": status}
    if status == "gelesen":
        item |= {"stars": rating, "year": year, "genre": genre}
    db.put_item(Item=item)


class Bedrock:
    """Leseberater ohne Netz: schlägt alle Neuheiten und Freundes-Lieblinge aus dem Prompt vor, dazu extra.
    fail: Modelle, die nicht erreichbar sind."""

    def __init__(self):
        self.prompts, self.models, self.extra, self.fail = [], [], [], set()

    def converse(self, **kw):
        self.models.append(kw["modelId"])
        if kw["modelId"] in self.fail:
            raise RuntimeError("nicht freigeschaltet")
        prompt = kw["messages"][0]["content"][-1]["text"]
        self.prompts.append(prompt)
        picks = [
            {"titel": t, "autor": a, "grund": f"Freundin mag {t}", "passt": 5, "neu": None}
            for t, a in re.findall(r"^- (.+?) – (.+?) \([A-Z]\w* ★", prompt, re.M)
        ]
        picks += [
            {"titel": t, "autor": a, "grund": f"Grund {t}", "passt": 4, "neu": n}
            for n, t, a in re.findall(r"^\[(N\d+)\] (.+?) – (.+?) \(", prompt, re.M)
        ]
        return {
            "output": {"message": {"content": [{"text": "Hier: " + json.dumps(picks + self.extra)}]}},
            "usage": {"inputTokens": 1000, "outputTokens": 100},
        }


@pytest.fixture
def netz(monkeypatch):
    """DNB, Google und Open Library ohne Netz. dnb_hits: CQL-Teil -> Datensätze."""
    calls = {"dnb": [], "dnb_hits": {}, "ol": {}}
    ol = calls["ol"]  # Titel -> Open-Library-Werk

    def dnb(cql, n=50, **kw):
        calls["dnb"].append(cql)
        records = next((r for part, r in calls["dnb_hits"].items() if part in cql), [])
        return [e for e in map(werke.edition, records) if e]

    def google(q, **kw):
        isbn = q.removeprefix("isbn:")
        if isbn.endswith(("9999", "8888")):  # ohne Cover (8888: aber mit Verlagscover bei der DNB)
            return [{"id": "g9999", "volumeInfo": {"title": "x"}}]
        info = {
            "title": "x",
            "description": "" if isbn.endswith("6666") else "<b>Klappentext</b>" + " lang" * 100,
            "imageLinks": {"thumbnail": f"http://c/{isbn}?zoom=1"},
        }
        return [{"id": f"g{isbn[-4:]}", "volumeInfo": info}]

    monkeypatch.setattr(werke, "dnb", dnb)
    monkeypatch.setattr(buecher, "google", google)
    monkeypatch.setattr(buecher, "dnb_cover", lambda isbn: f"https://dnb/{isbn}" if isbn.endswith("8888") else None)
    monkeypatch.setattr(werke, "dnb_blurb", lambda url: "Verlagstext" + " lang" * 100)
    monkeypatch.setattr(werke, "cover_width", lambda url: 128 if "5555" in url else 600)  # 5555: Google-Platzhalter
    monkeypatch.setattr(
        werke, "openlibrary_pop", lambda title, author: (100 if "Bestseller" in title else 1, None, None, ol.get(title))
    )
    bedrock = Bedrock()
    monkeypatch.setattr(buecher, "bedrock", bedrock)
    calls["bedrock"] = bedrock
    return calls


@pytest.fixture
def welt(db, profile, netz, monkeypatch):
    """david hat 10 Fantasy-Bücher bewertet, Freundin judith mag „Drachen“; Neuheiten bei der DNB."""
    monkeypatch.setattr(
        empfehlungen, "MIN_RESULTS", 1
    )  # eine Runde reicht in der kleinen Testwelt (zweite Runde: eigener Test)
    call("GET", "/api/me", sub="u2", name="judith")
    for a, b in (("u1", "u2"), ("u2", "u1")):
        db.put_item(Item={"PK": f"USER#{a}", "SK": f"FRIEND#{b}", "name": "x"})
    for n in range(10):
        book(db, "u1", f"g{n}", f"Gelesen {n}", "Anna Autor", 5 if n < 8 else 0)
        netz["dnb_hits"][f"tit=Gelesen and tit={n}"] = [marc(f"97830000000{n:02d}", f"Gelesen {n}", "Autor, Anna")]
    book(db, "u1", "m1", "Gemerkt", "Mia Merk", None, status="merk")
    book(db, "u2", "j1", "Drachen", "Zoe Drache", 5)
    db.put_item(Item={"PK": "USER#u1", "SK": "REC_NO#9783000000201", "title": "Nie wieder", "author": "Nina Nein"})
    netz["ol"].update({"Gelesen 2": "/works/OL2W", "Original Zwei": "/works/OL2W"})  # Übersetzung von „Gelesen 2“
    netz["dnb_hits"]["tit=Drachen"] = [marc("9783000000100", "Drachen", "Drache, Zoe")]
    netz["dnb_hits"]["fsw="] = [
        marc("9783000000200", "Bestseller", "Neu, Nora"),
        marc("9783000000201", "Nie wieder", "Nein, Nina"),
        marc("9783000000202", "Gemerkt", "Merk, Mia"),
        marc("9783000000203", "Das Malbuch zur Serie", "Neu, Nora"),
        marc("9783000009999", "Ohne Cover", "Neu, Nora"),
        marc("9783000000205", "Gelesen 1. Bd. 1 - Neuausgabe", "Autor, Anna"),
        marc("9783000000206", "Original Zwei", "Autor, Anna"),
    ]
    return netz


def test_liste_freunde_neuheiten_ohne_gelesenes(welt, db):
    assert empfehlungen.build("u1", TODAY) == 2
    _, recs = call("GET", "/api/recs")
    assert [r["title"] for r in recs] == ["Bestseller", "Drachen"]  # Freundes-Lieblinge an 2., 5., 8. Stelle
    bestseller, drachen = recs
    why = {k: drachen.pop(k) for k in ("band", "head", "bars", "release", "status")}
    assert why == {
        "band": 5,
        "head": "Freundin mag Drachen",
        "bars": [{"label": "X", "level": 5, "stars": 5, "friend": True, "avatar": freunde.avatar_of("u2")}],
        "release": None,
        "status": None,
    }
    assert drachen == {
        "id": "9783000000100",
        "title": "Drachen",
        "author": "Zoe Drache",
        "cover": "https://c/9783000000100?zoom=1&fife=w600",
        "published": "2026",
        "genre": None,
        "blurb": "Klappentext" + " lang" * 100,  # ganz, nicht nach 400 Zeichen gekürzt
        "reason": "Bei deinen Freunden beliebt",
        "new": True,
    }
    assert bestseller["head"] == "Grund Bestseller" and bestseller["band"] == 4 and bestseller["bars"] == []
    # Der Berater sieht alles: Bewertungen samt Abbrüchen, Merkliste, Abgelehntes, Freundes-Lieblinge, Neuheiten
    (prompt,) = welt["bedrock"].prompts
    assert "- Gelesen 8 – Anna Autor: abgebrochen" in prompt and "- Gelesen 0 – Anna Autor: ★★★★★" in prompt
    assert "- Lieblingsgenres: Fantasy (8)\n" in prompt and "- Anteil Reihen: 0 %" in prompt
    assert "- Gemerkt – Mia Merk\n" in prompt and "- Nie wieder – Nina Nein\n" in prompt
    assert "- Drachen – Zoe Drache (X ★★★★★)" in prompt and "] Bestseller – Nora Neu (" in prompt
    assert empfehlungen.stats["model"] == empfehlungen.ADVISORS[0][0]
    _, usd_in, usd_out = empfehlungen.ADVISORS[0]
    assert empfehlungen.stats["usd"] == pytest.approx(1000 * usd_in / 1e6 + 100 * usd_out / 1e6)


def test_freunde_nur_mit_drei_herzen(welt, db):
    book(db, "u2", "j1", "Drachen", "Zoe Drache", 3)
    empfehlungen.build("u1", TODAY)
    assert "Drachen" not in {r["title"] for r in call("GET", "/api/recs")[1]}


def test_wischen_merken_und_nie_wieder(welt, db):
    empfehlungen.build("u1", TODAY)
    status, b = call("POST", "/api/recs/9783000000100/merk")
    assert status == 200 and b["status"] == "merk" and b["title"] == "Drachen"
    assert call("POST", "/api/recs/9783000000200/nein") == (204, None)
    assert call("GET", "/api/recs")[1] == []
    assert call("POST", "/api/recs/9783000000200/nein")[0] == 404
    assert call("POST", "/api/recs/9783000000200/merk")[0] == 404
    # Nächste Berechnung: Gemerktes und Abgelehntes kommen nicht wieder
    empfehlungen.build("u1", TODAY)
    assert call("GET", "/api/recs")[1] == []


def test_unbekannte_und_schon_gelesene_vorschlaege_fallen_weg(welt, db):
    welt["bedrock"].extra = [
        {"titel": "Gibt es nicht", "autor": "Nie Mand", "grund": "x", "passt": 5},
        {"titel": "Gelesen 3", "autor": "Anna Autor", "grund": "x", "passt": 5},
        {"titel": "Perle", "autor": "Paula Alt", "grund": "Alte Perle", "passt": "viel"},
    ]
    welt["dnb_hits"]["tit=Perle"] = [marc("9783000000300", "Perle", "Alt, Paula", 2001)]
    empfehlungen.build("u1", TODAY)
    perle = next(r for r in call("GET", "/api/recs")[1] if r["title"] == "Perle")
    assert perle["head"] == "Alte Perle" and perle["band"] == 3 and perle["reason"] == "Passt zu deinem Geschmack"
    assert {r["title"] for r in call("GET", "/api/recs")[1]} == {"Drachen", "Bestseller", "Perle"}


def test_ausweichmodell(welt, db):
    welt["bedrock"].fail = {empfehlungen.ADVISORS[0][0]}
    assert empfehlungen.build("u1", TODAY) == 2
    model, usd_in, usd_out = empfehlungen.ADVISORS[1]
    assert empfehlungen.stats["model"] == model
    assert empfehlungen.stats["usd"] == pytest.approx(1000 * usd_in / 1e6 + 100 * usd_out / 1e6)


def test_budget_je_lauf(welt, db, monkeypatch):
    """26.12.: Das Budget galt je Monat. Nach mehreren Läufen war es leer, die neue Liste hatte nur 2 bis 3 Bücher."""
    db.put_item(Item={"PK": "USER#u1", "SK": "REC_META", "calls": 2500, "calls_month": "2026-12"})
    assert empfehlungen.build("u1", TODAY) == 2
    full = call("GET", "/api/recs")[1]
    # Neue Anreicherung (Version), aber Budget fast aus: alte Anreicherung reicht, Liste bleibt voll
    for w in empfehlungen.werke.pool():
        db.update_item(
            Key={"PK": "WORK", "SK": w["SK"]}, UpdateExpression="SET enriched = :v", ExpressionAttributeValues={":v": 1}
        )
    monkeypatch.setattr(empfehlungen, "API_BUDGET", 5)
    empfehlungen.build("u1", TODAY)
    assert empfehlungen.stats["api"] <= 5
    kept = call("GET", "/api/recs")[1]
    assert kept and {r["id"] for r in kept} <= {r["id"] for r in full}
    # Gar nichts gefunden: leere Liste überschreibt die volle nicht
    monkeypatch.setattr(empfehlungen, "API_BUDGET", 0)
    for w in empfehlungen.werke.pool():
        db.delete_item(Key={"PK": "WORK", "SK": w["SK"]})
    empfehlungen.build("u1", TODAY)
    assert call("GET", "/api/recs")[1] == kept


def test_kostendeckel_oder_kein_modell_alte_liste_bleibt(welt, db):
    empfehlungen.build("u1", TODAY)
    before = call("GET", "/api/recs")[1]
    welt["bedrock"].prompts.clear()
    db.put_item(Item={"PK": "COST", "SK": "2026-12", "usd": 10})
    assert empfehlungen.run("u1", TODAY) is False
    assert welt["bedrock"].prompts == [] and call("GET", "/api/recs")[1] == before
    db.delete_item(Key={"PK": "COST", "SK": "2026-12"})
    welt["bedrock"].fail = {m for m, _, _ in empfehlungen.ADVISORS}
    assert empfehlungen.run("u1", TODAY) is False
    assert call("GET", "/api/recs")[1] == before
    assert "nicht freigeschaltet" in db.get_item(Key={"PK": "USER#u1", "SK": "REC_META"})["Item"]["error"]


def test_fehler_alte_liste_bleibt_zwei_versuche(welt, db, monkeypatch):
    empfehlungen.build("u1", TODAY)
    before = call("GET", "/api/recs")[1]
    tries = []
    monkeypatch.setattr(empfehlungen, "build", lambda *a: tries.append(1) or 1 / 0)
    assert empfehlungen.run("u1", TODAY) is False
    assert len(tries) == empfehlungen.ATTEMPTS
    assert call("GET", "/api/recs")[1] == before
    assert "division" in db.get_item(Key={"PK": "USER#u1", "SK": "REC_META"})["Item"]["error"]


def test_lauf_protokolliert_kosten(welt, db):
    assert empfehlungen.run("u1", TODAY)
    meta = db.get_item(Key={"PK": "USER#u1", "SK": "REC_META"})["Item"]
    assert meta["stats"]["tokens_in"] == 1000 and meta["stats"]["retries"] == 0 and meta["stats"]["count"] == 2
    _, lauf = call("GET", "/api/recs/lauf")
    assert lauf["stats"]["model"] == empfehlungen.ADVISORS[0][0] and float(lauf["stats"]["usd"]) > 0 and lauf["at"]


def test_nachts_nur_faellige_alle_30_tage(welt, db, monkeypatch):
    built = []
    monkeypatch.setattr(empfehlungen, "run", lambda sub, *a: built.append(sub) or True)
    now = date.today().isoformat() + "T00:00:00"
    old = (date.today() - timedelta(days=30)).isoformat() + "T00:00:00"
    db.put_item(Item={"PK": "USER#u1", "SK": "REC_META", "done_at": now})  # altes Verfahren: neu
    db.put_item(Item={"PK": "USER#u2", "SK": "REC_META", "done_at": old, "v": empfehlungen.REC_V})  # 30 Tage
    # Eine Person je Nacht, älteste Liste zuerst (Davids Wunsch 22.12.)
    assert empfehlungen.nightly({}, None) == {"done": 1} and built == ["u2"]
    db.put_item(Item={"PK": "USER#u2", "SK": "REC_META", "done_at": now, "v": empfehlungen.REC_V})
    assert empfehlungen.nightly({}, None) == {"done": 1} and built == ["u2", "u1"]
    # Frisch und aktuelles Verfahren: nichts zu tun, auch nach neuer Bewertung oder leer gewischt
    for sub in ("u1", "u2"):
        db.put_item(Item={"PK": f"USER#{sub}", "SK": "REC_META", "done_at": now, "v": empfehlungen.REC_V})
        db.put_item(Item={"PK": f"USER#{sub}", "SK": "REC_LIST", "items": []})
    status, _ = call("PUT", "/api/books/j1", {"status": "gelesen", "rating": 2}, sub="u2", name="judith")
    assert status == 200
    built.clear()
    empfehlungen.nightly({}, None)
    assert built == []


def test_nachts_je_person_eigener_lauf(welt, monkeypatch):
    invoked, built = [], []
    monkeypatch.setattr(empfehlungen.lambda_client, "invoke", lambda **kw: invoked.append(json.loads(kw["Payload"])))
    monkeypatch.setattr(empfehlungen, "run", lambda sub, *a: built.append(sub) or True)
    ctx = type("Ctx", (), {"function_name": "RecsFn"})()
    assert empfehlungen.nightly({}, ctx) == {"done": 1}
    assert len(invoked) == 1 and built == []
    assert empfehlungen.nightly({"sub": "u1"}, ctx) == {"done": 1} and built == ["u1"]


def test_einmal_ausloeser_eine_person(welt, db, monkeypatch):
    built = []
    monkeypatch.setattr(empfehlungen, "run", lambda sub, *a: built.append(sub) or True)
    assert empfehlungen.nightly({"name": "judith"}, None) == {"done": 1}
    assert built == ["u2"]


def test_einmal_ausloeser_nur_importierte(welt, db, monkeypatch):
    built = []
    monkeypatch.setattr(empfehlungen, "run", lambda sub, *a: built.append(sub) or True)
    db.put_item(Item={"PK": "USER#u1", "SK": "IMPORT#quarto"})
    assert empfehlungen.nightly({"sk": "IMPORT#quarto"}, None) == {"done": 1}
    assert built == ["u1"]


# ---------- Bausteine ----------


def test_validierung():
    assert werke.validate(ANALYSE)["konfidenz"] == Decimal("0.9")
    for broken in ({**ANALYSE, "tempo": "schnell"}, {**ANALYSE, "genres": ["Magie"]}, {**ANALYSE, "konfidenz": 2}):
        with pytest.raises(ValueError):
            werke.validate(broken)
    with pytest.raises(ValueError, match="reihe"):
        werke.validate({**ANALYSE, "reihe": {"name": "X"}})
    with pytest.raises(ValueError):
        werke.validate(None)
    assert werke.validate({**ANALYSE, "reihe": {"name": "X", "band": 2}})["reihe"] == {"name": "X", "band": 2}
    assert set(werke.TAXONOMY) == set(buecher.GENRE_LIST)


def test_analyse_ein_korrekturversuch():
    work = {"SK": "1", "title": "T", "pages": 120}
    answers = iter(["kein json", json.dumps(ANALYSE)])
    result = werke.analyze(work, lambda prompt: next(answers))
    assert result["laenge"] == "kurz"  # Seitenzahl der DNB geht vor Claudes Schätzung
    with pytest.raises(ValueError):
        werke.analyze(work, lambda prompt: "{}")
    assert werke.analyze(work, lambda prompt: None) is None


def test_nachdruck_ist_nicht_neu():
    assert empfehlungen.fresh({"year": 2026, "first_year": 2025}, TODAY)
    assert not empfehlungen.fresh({"year": 2026, "first_year": 2021}, TODAY)


def test_dnb_datensatz():
    e = werke.edition(
        marc("3-423-28587-X", "&#152;Die&#156; Bibliothek", "Maas, Sarah J.", orig="The Library", pages=381)
    )
    assert e["isbn"] == "9783423285872" and e["title"] == "Die Bibliothek" and e["author"] == "Sarah J. Maas"
    assert e["orig_title"] == "The Library" and e["pages"] == 381 and e["year"] == 2026 and e["hints"] == ["Fantasy"]
    assert werke.edition(marc("", "Ohne ISBN", "A, B")) is None
    assert werke.edition(marc("9783000000001", "Fourth Wing Tarot", "A, B")) is None
    assert werke.isbn13("123") is None


def test_ausgaben_und_uebersetzungen_ein_werk(db):
    de = werke.edition(marc("9783000000001", "Der Astronaut", "Weir, Andy", orig="Project Hail Mary"))
    en = werke.edition(marc("9781000000002", "Project Hail Mary", "Weir, Andy"))
    tb = werke.edition(marc("9783000000003", "Der Astronaut: Roman", "Weir, Andy", orig="Project Hail Mary"))
    a, b, c = werke.from_edition(de), werke.from_edition(en), werke.from_edition(tb)
    assert a["SK"] == b["SK"] == c["SK"] == "9783000000001"
    assert "isbn:9783000000003" in c["keys"]
    assert werke.find(["isbn:9783000000003"])["SK"] == "9783000000001"


def test_pool_aufraeumen(db, monkeypatch):
    monkeypatch.setattr(werke, "MAX_WORKS", 2)
    for n, pop in enumerate((5, 1, 9)):
        werke.save({"PK": "WORK", "SK": str(n), "title": "t", "pop": pop, "keys": [f"k{n}"]})
    assert werke.prune(werke.pool(), set()) == 1
    assert {w["SK"] for w in werke.pool()} == {"0", "2"}
    assert "Item" not in db.get_item(Key={"PK": "WKEY", "SK": "k1"})


def test_hilfen():
    assert empfehlungen.json_part("kein json [1,", int) == []
    assert empfehlungen.json_part('{"a": [1]}', int) == [1]
    assert empfehlungen.is_new(2026, TODAY) and not empfehlungen.is_new(2025, TODAY)
    assert empfehlungen.is_new(2025, date(2026, 3, 1)) and not empfehlungen.is_new(None, TODAY)
    v = empfehlungen.REC_V
    assert empfehlungen.due({}, TODAY) and empfehlungen.due({"done_at": "2026-12-19T01:00:00"}, TODAY)
    assert not empfehlungen.due({"done_at": "2026-11-20T01:00:00", "v": v}, TODAY)
    assert empfehlungen.due({"done_at": "2026-11-19T01:00:00", "v": v}, TODAY)
    assert empfehlungen.weeks(date(2026, 1, 5), 2) == "wvn=26,A02 or wvn=26,A01"
    assert empfehlungen.weeks(date(2026, 1, 5), 1, "N") == "wvn=26,N02"
    page = "<div><p><strong>Love your Enemy …</strong></p><p>Seit 150 Jahren &amp; mehr.<br />Iris</p>"
    page += "<br/>Quelle/Source: <a>x</a></div>"
    assert werke.blurb_text(page) == "Love your Enemy …\nSeit 150 Jahren & mehr.\nIris"
    assert werke.blurb_text("<p></p>") is None
    assert werke.surname("Verena Keßler") == werke.surname("Kessler, Verena") == "kessler"
    assert empfehlungen.main_title("Straße: Roman") == empfehlungen.main_title("Strasse")
    assert empfehlungen.status("2027-01-02", TODAY) == ("bald", 14)
    assert empfehlungen.status("2026-12", TODAY) == ("brandneu", -18)
    assert empfehlungen.status("2026-10-01", TODAY) == ("neu", -79)
    assert empfehlungen.status("2026-06", TODAY)[0] is None and empfehlungen.status("2027-06", TODAY)[0] is None
    assert empfehlungen.status(None, TODAY) == (None, None)
    assert werke.release_of("202703", "2027") == "2027-03"
    assert werke.release_of("", "August 2026") == "2026-08" and werke.release_of("", "2026") is None


def test_bald_erscheinend_mit_verlagscover(welt, db):
    welt["dnb_hits"]["fsw="] += [
        marc("9783000008888", "Bald da", "Neu, Nora", 2027, planned="202702", blurb=True),
        marc("9783000006666", "Ohne Klappentext", "Neu, Nora", 2026),
        marc("9783000007777", "Viel später", "Neu, Nora", 2027, planned="202706"),
        marc("9783000005555", "Platzhalter", "Neu, Nora", 2026),
    ]
    empfehlungen.build("u1", TODAY)
    items = {i["title"]: i for i in empfehlungen.current("u1")["items"]}
    assert "Viel später" not in items  # erst in über 3 Monaten
    assert "Ohne Klappentext" not in items
    assert "Platzhalter" not in items  # Google-Cover nur ein Platzhalter, sonst keins
    assert (
        empfehlungen.stats["no_cover"] >= 1 and empfehlungen.stats["no_blurb"] == 1 and empfehlungen.stats["later"] == 1
    )
    assert items["Bald da"]["blurb"].startswith("Verlagstext ")  # Klappentext vom Verlag (DNB)
    bald = empfehlungen.to_dto(items["Bald da"], TODAY)
    assert bald["status"] == "bald" and bald["release"] == "2027-02" and bald["cover"] == "https://dnb/9783000008888"
    assert bald["head"] and 1 <= bald["band"] <= 5


def test_wischen_waehrend_liste_sich_aendert(welt, db, monkeypatch):
    empfehlungen.build("u1", TODAY)
    real = empfehlungen.current
    stale = real("u1")
    calls = []

    def first_stale(sub):  # erster Lesevorgang sieht noch das alte Bild, als hätte jemand gleichzeitig gewischt
        calls.append(1)
        return stale if len(calls) == 1 else real(sub)

    db.update_item(
        Key={"PK": "USER#u1", "SK": "REC_LIST"},
        UpdateExpression="REMOVE #i[0]",
        ExpressionAttributeNames={"#i": "items"},
    )
    monkeypatch.setattr(empfehlungen, "current", first_stale)
    second = stale["items"][1]["id"]
    assert empfehlungen.reject("u1", second)
    assert len(calls) == 2
    assert empfehlungen.recs("u1") == []


def test_eigenes_buch_ueber_google_isbn(db, netz, monkeypatch):
    """„Flammengeküsst“ heißt bei der DNB „Fourth Wing – Flammengeküsst“: über Googles ISBN trotzdem dasselbe Werk."""
    empfehlungen.stats.update(api=0, budget=10)
    monkeypatch.setattr(
        werke, "google_isbn", lambda volume_id: "9783423220996" if volume_id == "abcdefghijkl" else None
    )
    netz["dnb_hits"]["num=9783423220996"] = [marc("9783423220996", "Fourth Wing – Flammengeküsst", "Yarros, Rebecca")]
    work = empfehlungen.resolve("Flammengeküsst", "Rebecca Yarros", "abcdefghijkl")
    assert work["SK"] == "9783423220996"
    assert "t:flammengekusst|yarros" in work["keys"]
    # Nächstes Mal reicht der Pool, keine externe Abfrage
    calls = empfehlungen.stats["api"]
    assert empfehlungen.resolve("Flammengeküsst", "Rebecca Yarros", "abcdefghijkl")["SK"] == "9783423220996"
    assert empfehlungen.stats["api"] == calls
    assert empfehlungen.main_title("Der Herr der Ringe. Bd. 1 - Die Gefährten") == empfehlungen.main_title(
        "Der Herr der Ringe"
    )
    assert empfehlungen.main_title("Die Tribute von Panem 2. Gefährliche Liebe") != empfehlungen.main_title(
        "Die Tribute von Panem"
    )


def test_bildbreite():
    png = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + (128).to_bytes(4, "big") + (170).to_bytes(4, "big")
    assert werke.image_width(png) == 128
    assert werke.image_width(b"GIF89a" + (300).to_bytes(2, "little")) == 300
    jpeg = b"\xff\xd8" + b"\xff\xe0\x00\x04xx" + b"\xff\xc0\x00\x11\x08" + (929).to_bytes(2, "big")
    jpeg += (600).to_bytes(2, "big") + b"\0" * 12
    assert werke.image_width(jpeg) == 600
    assert werke.image_width(b"<html>") == 0


def test_zweite_runde_bei_zu_wenigen(welt, db, monkeypatch):
    monkeypatch.setattr(empfehlungen, "MIN_RESULTS", 30)
    assert empfehlungen.build("u1", TODAY) == 2
    first, second = welt["bedrock"].prompts
    assert "nicht wiederholen" not in first
    assert "nicht wiederholen):\n- Drachen – Zoe Drache\n" in second
    assert empfehlungen.stats["tokens_in"] == 2000


def test_ignoriert_und_genres(welt, db, monkeypatch):
    invoked = []
    monkeypatch.setattr(empfehlungen.lambda_client, "invoke", lambda **kw: invoked.append(kw))
    assert call("PUT", "/api/books/g0", {"recIgnore": True})[1]["recIgnore"] is True
    assert call("PUT", "/api/me", {"recGenres": {"Fantasy": "no", "Horror": "love"}}) == (204, None)
    assert call("PUT", "/api/me", {"recGenres": {"Quatsch": "love"}})[0] == 400
    assert call("GET", "/api/me")[1]["recGenres"] == {"Fantasy": "no", "Horror": "love"}
    assert invoked == []  # keine neue Liste nach Änderung, erst nach 30 Tagen (Davids Wunsch 21.12.)
    empfehlungen.build("u1", TODAY)
    (prompt,) = welt["bedrock"].prompts
    assert "Lieblingsgenres (bevorzugen): Horror\nDiese Genres nie empfehlen: Fantasy\n" in prompt
    assert "- Gelesen 0 – Anna Autor: ★★★★★" not in prompt and "- Lieblingsgenres: Fantasy (7)\n" in prompt
    assert "nichts deswegen empfehlen):\n- Gelesen 0 – Anna Autor\n" in prompt
    assert not any('fsw="Fantasy' in q for q in welt["dnb"])  # keine Fantasy-Neuheiten mehr


def test_freunde_gemischt():
    chosen = [(n, None, ["f"] if n.startswith("f") else []) for n in ["f1", "f2", "f3", "o1", "o2", "o3", "o4"]]
    assert [c[0] for c in empfehlungen.mix(chosen)] == ["o1", "f1", "o2", "o3", "f2", "o4", "f3"]


def test_rec_zeigt_erstausgabe_und_genre_nur_aus_der_liste():
    work = {"SK": "978", "title": "Dark Matter", "author": "Blake Crouch", "year": 2017, "first_year": 2016}
    r = empfehlungen.rec(work, {"genre": "Science-Fiction"}, [], date(2026, 12, 21))
    assert (r["published"], r["genre"]) == ("2016", "Science-Fiction")
    r = empfehlungen.rec({**work, "first_year": None}, {"genre": "Weltraumoper"}, [], date(2026, 12, 21))
    assert (r["published"], r["genre"]) == ("2017", None)


def test_dnb_wartet_bei_429(monkeypatch):
    """Nachtlauf 22.12.: alle Läufe gleichzeitig, DNB antwortet 429. Warten und neu fragen statt abbrechen."""
    import io
    import urllib.error

    calls, waits = [], []

    def urlopen(url, timeout):
        calls.append(url)
        if len(calls) < 3:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        return io.BytesIO(b"<records></records>")

    monkeypatch.setattr(werke.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(werke.time, "sleep", waits.append)
    assert DNB("tit=X") == [] and len(calls) == 3 and waits == [5, 20]
    calls.clear()
    monkeypatch.setattr(werke, "DNB_WAITS", (None,))
    with pytest.raises(urllib.error.HTTPError):
        DNB("tit=X")


def test_klappentexte_in_fertigen_listen_ersetzen(welt, db, monkeypatch):
    """26.12.: Texte von Hörbüchern und Sonderausgaben raus, Auswahl und Cover bleiben."""
    neu = "Eine Handlung. " * 10
    alt = f"Ungekürzte Lesung mit 2 CDs.\n{neu}"
    items = [{"id": t, "title": t, "author": "X", "cover": "https://c", "blurb": alt} for t in "ABC"]
    monkeypatch.setattr(werke, "publisher_blurb", lambda t, a: {"A": neu, "B": None}[t])  # C: Störung
    db.put_item(Item={"PK": "USER#u1", "SK": "REC_LIST", "items": items, "at": date.today().isoformat()})
    assert empfehlungen.nightly({"texte": 1}, None) == {"texte": 3}
    got = empfehlungen.current("u1")["items"]
    assert [i["blurb"].strip() for i in got] == [neu.strip()] * 3
    assert [(i["id"], i["cover"]) for i in got] == [(t, "https://c") for t in "ABC"]
    monkeypatch.setattr(werke, "publisher_blurb", lambda t, a: pytest.fail("schon fertig"))
    assert empfehlungen.nightly({"texte": 1}, None) == {"texte": 0}
    assert empfehlungen.counts(TODAY) == "Texte ersetzt in 1 von 1 Listen"


def test_stand_ohne_namen(welt, db, monkeypatch):
    stand = lambda: empfehlungen.nightly({"stand": 1}, None)["stand"]  # noqa: E731
    assert stand() == "Texte ersetzt in 0 von 0 Listen"
    assert empfehlungen.run("u1", TODAY)
    assert re.fullmatch(r"Start \d\d:\d\d: 2 Bücher in [\d.]+ s; Texte .+", stand())
    monkeypatch.setattr(empfehlungen, "build", lambda *a: 1 / 0)
    done = "2026-12-01T00:00:00"
    db.put_item(Item={"PK": "USER#u1", "SK": "REC_META", "done_at": done})
    empfehlungen.run("u1", TODAY)
    assert "Fehler division by zero" in stand()
    now = date.today().isoformat() + "T10:00:00"
    db.put_item(Item={"PK": "USER#u1", "SK": "REC_META", "done_at": done, "started_at": now})
    assert "Start 10:00: läuft oder abgebrochen" in stand()
    assert "Start" not in empfehlungen.counts(date.today() + timedelta(days=5))


def test_nachts_testkonto_zuerst(welt, db, monkeypatch):
    built = []
    monkeypatch.setattr(empfehlungen, "run", lambda sub, *a: built.append(sub) or True)
    call("GET", "/api/me", sub="u3", name="moonboy")
    empfehlungen.nightly({}, None)
    assert built == ["u3"]


def test_dnb_cover_ueber_eigene_domain():
    url = "https://portal.dnb.de/opac/mvb/cover?isbn=9783446250659&size=l"
    assert buecher.shown(url) == "/opac/mvb/cover?isbn=9783446250659&size=l"
    assert buecher.shown("https://books.google.com/x") == "https://books.google.com/x" and buecher.shown(None) is None


def test_termine_fuer_alle_merklisten(db, monkeypatch):
    monkeypatch.setattr(buecher, "release_date", lambda item: {"A": "2999-01-18", "B": "2999-02"}.get(item["title"]))
    for sub, title, published in (("u1", "A", "2999"), ("u2", "B", "2999"), ("u2", "C", "2999"), ("u2", "D", None)):
        call("GET", "/api/me", sub=sub, name=sub)
        book = {**buecher.key(sub, title), "title": title, "status": "merk", "published": published}
        db.put_item(Item={k: v for k, v in book.items() if v})
    assert empfehlungen.nightly({"termine": 1}, None) == {"termine": "Tag bei 1, Monat bei 1, nur Jahr bei 1"}
    assert [b["published"] for b in map(buecher.to_dto, buecher.books_of("u2"))] == ["2999-02", "2999", None]


def test_nachtlauf_wartet_bis_alles_neu_bewertet_ist(db, monkeypatch):
    runs = []
    monkeypatch.setattr(empfehlungen, "run", lambda sub, today: runs.append(sub))
    monkeypatch.setattr(empfehlungen, "all_users", lambda sk: ["u1"])
    monkeypatch.setattr(empfehlungen.buecher, "fill_works", lambda *a, **k: None)
    for gid in ("a", "b"):
        book(db, "u1", gid, f"Titel {gid}", "Anna Autor", None)
        db.update_item(
            Key=buecher.key("u1", gid),
            UpdateExpression="SET rating = :r REMOVE stars",
            ExpressionAttributeValues={":r": 3},
        )
    book(db, "u1", "c", "Merkliste", "Anna Autor", None, status="merk")
    empfehlungen.nightly({}, None)
    buecher.update("u1", "a", {"status": "gelesen", "rating": 4})
    empfehlungen.nightly({}, None)
    assert runs == []  # eins von zweien reicht nicht
    buecher.update("u1", "b", {"status": "gelesen", "rating": 0})
    empfehlungen.nightly({}, None)
    assert runs == ["u1"]
