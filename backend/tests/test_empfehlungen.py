import json
from datetime import date

import pytest

import buecher
import empfehlungen
from conftest import call

TODAY = date(2026, 12, 19)


def vol(gid, title, author, published="2020", desc="<p>Klappentext</p>"):
    return {
        "id": gid,
        "volumeInfo": {
            "title": title,
            "authors": [author],
            "publishedDate": published,
            "description": desc,
            "imageLinks": {"thumbnail": f"http://books.google.com/{gid}"},
        },
    }


def book(db, sub, gid, title, author, rating, year=2026, genre="Fantasy"):
    db.put_item(
        Item={
            "PK": f"USER#{sub}",
            "SK": f"BOOK#{gid}",
            "title": title,
            "author": author,
            "status": "gelesen",
            "rating": rating,
            "year": year,
            "genre": genre,
        }
    )


class Bedrock:
    def __init__(self, answers):
        self.answers, self.prompts = list(answers), []

    def converse(self, **kw):
        self.prompts.append(kw["messages"][0]["content"][0]["text"])
        text = self.answers.pop(0)
        return {
            "output": {"message": {"content": [{"text": text}]}},
            "usage": {"inputTokens": 1000, "outputTokens": 100},
        }


@pytest.fixture
def welt(db, profile, monkeypatch):
    """david liest Fantasy, Freundin judith mag „Drachen“ (3 Herzen) und bewertet gemeinsame Bücher gleich."""
    call("GET", "/api/me", sub="u2", name="judith")
    for a, b in (("u1", "u2"), ("u2", "u1")):
        db.put_item(Item={"PK": f"USER#{a}", "SK": f"FRIEND#{b}", "name": "x"})
    book(db, "u1", "g1", "Gemeinsam", "Anna Autor", 3)
    book(db, "u1", "g2", "Alt", "Otto Alt", 1, year=2015)
    book(db, "u2", "j1", "Gemeinsam", "Anna Autor", 3)
    book(db, "u2", "j2", "Drachen", "Zoe Drache", 3)
    book(db, "u2", "j3", "Langweilig", "Max Müde", 1)
    db.put_item(Item={"PK": "USER#u1", "SK": "REC_NO#n1", "title": "Nie wieder", "author": "Nina Nein"})

    def google(q, **kw):
        if q.startswith("intitle:"):
            pool = {
                "Drachen": vol("d1", "Drachen", "Zoe Drache"),
                "Idee": vol("i1", "Idee", "Ida Idee"),
                "Nie wieder": vol("n1", "Nie wieder", "Nina Nein"),
                "Gemeinsam": vol("g9", "Gemeinsam", "Anna Autor"),
            }
            return [v for t, v in pool.items() if f'"{t}"' in q]
        if q.startswith("subject:") or q.startswith("inauthor:"):
            return [vol("neu1", "Ganz neu", "Nora Neu", "2026-11-02"), vol("alt1", "Uralt", "Ulf Alt", "1999-01-01")]
        return []

    monkeypatch.setattr(buecher, "google", google)
    ideas = json.dumps(
        [
            {"title": t, "author": a}
            for t, a in (("Idee", "Ida Idee"), ("Nie wieder", "Nina Nein"), ("Gemeinsam", "Anna Autor"))
        ]
    )
    bedrock = Bedrock([f"Hier: {ideas}", "[1, 0, 2, 99]"])
    monkeypatch.setattr(buecher, "bedrock", bedrock)
    return bedrock


def test_liste_aus_freunden_ideen_und_neuheiten(welt, db):
    assert empfehlungen.build("u1", TODAY) == 3
    _, recs = call("GET", "/api/recs")
    # Neuheit rutscht nach oben; Gelesenes, Abgelehntes und Altes fehlen
    assert [r["title"] for r in recs] == ["Ganz neu", "Idee", "Drachen"]
    assert recs[0] | {"blurb": ""} == {
        "id": "neu1",
        "title": "Ganz neu",
        "author": "Nora Neu",
        "cover": "https://books.google.com/neu1",
        "published": "2026-11-02",
        "genre": "Fantasy",
        "blurb": "",
        "reason": "Neu erschienen",
        "new": True,
    }
    assert recs[2]["reason"] == "Bei deinen Freunden beliebt" and recs[2]["blurb"] == "Klappentext"
    assert "Gemeinsam – Anna Autor [Fantasy] ♥♥♥" in welt.prompts[0]
    assert "(vor über 2 Jahren)" in welt.prompts[0]
    assert float(db.get_item(Key={"PK": "COST", "SK": "2026-12"})["Item"]["usd"]) == pytest.approx(0.003)


def test_wischen_merken_und_nie_wieder(welt, db):
    empfehlungen.build("u1", TODAY)
    status, b = call("POST", "/api/recs/d1/merk")
    assert status == 200 and b["status"] == "merk" and b["title"] == "Drachen"
    assert call("POST", "/api/recs/i1/nein") == (204, None)
    assert [r["id"] for r in call("GET", "/api/recs")[1]] == ["neu1"]
    assert call("POST", "/api/recs/i1/nein")[0] == 404
    assert call("POST", "/api/recs/i1/merk")[0] == 404
    # Nächste Berechnung: Gemerktes und Abgelehntes kommen nicht wieder
    welt.answers = ["[]", "[]"]
    empfehlungen.build("u1", TODAY)
    assert [r["id"] for r in call("GET", "/api/recs")[1]] == ["neu1"]


def test_kostendeckel_ohne_claude(welt, db):
    db.put_item(Item={"PK": "COST", "SK": "2026-12", "usd": 1})
    empfehlungen.build("u1", TODAY)
    assert welt.prompts == []
    assert [r["title"] for r in call("GET", "/api/recs")[1]] == ["Ganz neu", "Drachen"]


def test_nachts_nur_faellige(welt, db, monkeypatch):
    built = []
    monkeypatch.setattr(empfehlungen, "build", lambda sub, today: built.append(sub) or 0)
    assert empfehlungen.nightly({}, None) == {"done": 2}
    assert sorted(built) == ["u1", "u2"]
    today = date.today().isoformat()
    db.put_item(Item={"PK": "USER#u1", "SK": "REC_META", "at": today})
    with db.batch_writer() as batch:
        for n in range(10):
            batch.put_item(Item={"PK": "USER#u1", "SK": f"REC#x{n}", "rank": n, "title": "x"})
    db.put_item(Item={"PK": "USER#u2", "SK": "REC_META", "at": "2026-01-01"})
    built.clear()
    empfehlungen.nightly({}, None)
    assert built == ["u2"]


def test_einmal_ausloeser_nur_importierte(welt, db, monkeypatch):
    built = []
    monkeypatch.setattr(empfehlungen, "build", lambda sub, today: built.append(sub))
    db.put_item(Item={"PK": "USER#u1", "SK": "IMPORT#quarto"})
    db.put_item(Item={"PK": "USER#u1", "SK": "REC_META", "at": date.today().isoformat()})
    assert empfehlungen.nightly({"sk": "IMPORT#quarto"}, None) == {"done": 1}
    assert built == ["u1"]


def test_google_fehler_bei_kandidat_stoppt_nicht():
    def boom(c):
        raise RuntimeError("429")

    assert buecher.look([{"title": "X", "author": "Y"}], boom, "Empfehlung", whole=True) == []


def test_fehler_einer_person_stoppt_nicht(welt, monkeypatch):
    monkeypatch.setattr(empfehlungen, "build", lambda sub, today: 1 / 0)
    assert empfehlungen.nightly({}, None) == {"done": 0}


def test_hilfen():
    assert empfehlungen.released("2026") is None
    assert empfehlungen.released("2026-11") == date(2026, 11, 1)
    assert empfehlungen.released("kaputt-xx") is None
    assert empfehlungen.json_part("kein json [1,", int) == []
    assert empfehlungen.json_part('{"a": [1]}', int) == [1]
