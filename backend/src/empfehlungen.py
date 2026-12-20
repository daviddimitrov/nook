"""Empfehlungen: je Person bis zu 50 Bücher, einmal im Monat neu (nachts, siehe nightly).

Ablauf: Kandidaten aus echten Quellen sammeln (Freunde mit 2–3 Herzen, Google-Neuheiten der letzten
6 Monate, Ideen von Claude), jeden über Google Books auf eine deutsche Ausgabe mit Cover auflösen,
dann sortiert Claude Haiku nach dem Geschmack. Neuheiten rutschen danach nach oben.

Datenmodell (PK USER#<sub>):
- REC#<googleId>: rank, title, author, cover, published, genre, blurb, source (freunde|neu|ki), new
- REC_META: at (Tag der letzten Berechnung)
- REC_NO#<googleId>: title, author (nach links gewischt, kommt nie wieder)
- PK COST / SK <JJJJ-MM>: usd (Bedrock-Kosten aller Empfehlungen im Monat, Deckel MAX_USD)
"""

import json
import re
from datetime import date, timedelta
from decimal import Decimal

import buecher
import freunde
from db import query_all, table

SIZE = 50
REFILL_BELOW = 10
EVERY_DAYS = 30
RECENT_DAYS = 730  # Bewertungen der letzten 24 Monate zählen voll
NEW_DAYS = 183  # Neuheiten: erschienen in den letzten 6 Monaten
NEW_BONUS = 15  # Plätze, um die eine Neuheit nach oben rutscht
MAX_USD = 1.0
# shortcut: Preise von Haiku 4.5 (1 $ / 5 $ je Million Tokens), bei Preisänderung anpassen
USD_IN, USD_OUT = 1 / 1e6, 5 / 1e6
REASONS = {"freunde": "Bei deinen Freunden beliebt", "neu": "Neu erschienen", "ki": "Passt zu deinem Geschmack"}
# Unsere Genres als Google-Books-Suchbegriff (subject:) für Neuheiten
SUBJECTS = {
    "Fantasy": "fantasy",
    "Romantasy": "fantasy",
    "Science-Fiction": "science fiction",
    "Dystopie": "dystopian",
    "Liebesroman": "romance",
    "Krimi & Thriller": "thriller",
    "Horror": "horror",
    "Klassiker": "classics",
    "Gegenwartsroman": "literary",
    "Historischer Roman": "historical",
    "Western": "westerns",
    "Graphic Novel": "graphic novels",
    "Kinderbuch": "juvenile fiction",
    "Jugendbuch": "young adult",
    "Biografie & Memoir": "biography",
    "Sachbuch & Ratgeber": "nonfiction",
}


def day(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def released(published):
    """Erscheinungstag aus Googles publishedDate (JJJJ, JJJJ-MM oder JJJJ-MM-TT); nur Jahr zählt nicht."""
    p = str(published or "")
    return day(p + "-01" if len(p) == 7 else p) if len(p) >= 7 else None


def is_new(published, today):
    d = released(published)
    return d is not None and today - timedelta(days=NEW_DAYS) <= d <= today


def weight(item, today):
    """Bewertungen der letzten 24 Monate zählen voll, ältere wenig."""
    when = day(item.get("finished") or "") or (date(int(item["year"]), 12, 31) if item.get("year") else None)
    return 1.0 if when and (today - when).days <= RECENT_DAYS else 0.3


def rated(items):
    return [i for i in items if i["SK"].startswith("BOOK#") and i.get("rating") is not None]


def agreement(mine, theirs):
    """0 bis 1: wie ähnlich ein Freund gemeinsame Bücher bewertet (ohne gemeinsame: 0,5)."""
    pairs = freunde.common(mine, theirs)
    if not pairs:
        return 0.5
    return sum(1 - abs(int(m["rating"]) - int(t["rating"])) / 3 for m, t in pairs) / len(pairs)


def known(book, own):
    return any(freunde.same_book(book, o) for o in own)


def from_friends(sub, mine, today):
    """Bücher, die Freunde mit 2–3 Herzen bewertet haben, gewichtet nach Ähnlichkeit und Aktualität."""
    scores = {}
    for other, _ in freunde.friend_ids(sub):
        theirs = query_all(f"USER#{other}", "BOOK#")
        agree = agreement(mine, theirs)
        for t in rated(theirs):
            if int(t["rating"]) >= 2:
                k = buecher.norm(t["title"])
                old = scores.get(k, (0, t))
                scores[k] = (old[0] + (int(t["rating"]) - 1) * agree * weight(t, today), old[1])
    best = sorted(scores.values(), key=lambda s: -s[0])[:60]
    return [
        {"title": t["title"], "author": t.get("author") or "", "genre": t.get("genre"), "source": "freunde"}
        for _, t in best
    ]


def taste(mine, today):
    """Lieblingsgenres und -autor:innen der letzten 24 Monate (2–3 Herzen)."""
    liked = [i for i in rated(mine) if int(i["rating"]) >= 2 and weight(i, today) == 1.0]
    count = lambda values: [v for v, _ in sorted(((v, values.count(v)) for v in set(values)), key=lambda x: -x[1])]  # noqa: E731
    genres = count([i["genre"] for i in liked if i.get("genre") in SUBJECTS])[:3]
    authors = count([i["author"].split(",")[0].strip() for i in liked if int(i["rating"]) == 3 and i.get("author")])[:5]
    return genres, authors


def new_releases(mine, today):
    genres, authors = taste(mine, today)
    queries = [(f'subject:"{SUBJECTS[g]}"', g) for g in genres] + [(f'inauthor:"{a}"', None) for a in authors]
    out = []
    for q, genre in queries:
        try:
            hits = buecher.google(q=q, orderBy="newest", langRestrict="de", maxResults=20)
        except Exception as e:  # Google-Limit: dann eben weniger Neuheiten
            print(f"Neuheiten {q}: {e}")
            continue
        for v in hits:
            hit = edition(v)
            if hit["cover"] and is_new(hit["published"], today):
                out.append({**hit, "genre": genre, "source": "neu"})
    return out


def edition(v):
    """Google-Treffer mit Klappentext (ohne HTML)."""
    blurb = re.sub(r"<[^>]+>", " ", (v.get("volumeInfo") or {}).get("description") or "")
    return {**buecher.volume(v), "blurb": re.sub(r"\s+", " ", blurb).strip()[:3000]}


def resolve(c):
    """Deutsche Ausgabe mit Cover zu Titel und Autor, sonst None (lieber weglassen als falsches Buch)."""
    hits = buecher.google(q=f'intitle:"{c["title"]}" inauthor:"{c["author"]}"', langRestrict="de", maxResults=10)
    hit = next((edition(v) for v in hits if buecher.matches(buecher.volume(v), c["title"], c["author"])), None)
    if not hit or not hit["cover"]:
        return None
    return {**hit, "genre": c.get("genre") if c.get("genre") in SUBJECTS else None, "source": c["source"]}


def profile_text(mine, today):
    lines = []
    for i in sorted(rated(mine), key=lambda i: -weight(i, today))[:80]:
        hearts = "abgebrochen" if int(i["rating"]) == 0 else "♥" * int(i["rating"])
        old = "" if weight(i, today) == 1.0 else " (vor über 2 Jahren)"
        lines.append(f"- {i['title']} – {i.get('author') or '?'} [{i.get('genre') or '?'}] {hearts}{old}")
    return "\n".join(lines)


def spent(month):
    return float((table.get_item(Key={"PK": "COST", "SK": month}).get("Item") or {}).get("usd", 0))


def claude(prompt, month, image=None, max_tokens=150):
    """Haiku über Bedrock, Kosten mitzählen. image: ein JPEG oder eine Liste davon.

    None, wenn der Monatsdeckel erreicht ist oder alles scheitert.
    """
    if spent(month) >= MAX_USD:
        return None
    for model in buecher.MODELS:
        try:
            out = buecher.bedrock.converse(
                modelId=model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"image": {"format": "jpeg", "source": {"bytes": img}}}
                            for img in ([image] if isinstance(image, bytes) else image or [])
                        ]
                        + [{"text": prompt}],
                    }
                ],
                inferenceConfig={"maxTokens": max_tokens if image else 3000},
            )
        except Exception as e:
            print(f"Bedrock {model}: {e}")
            continue
        usage = out.get("usage") or {}
        usd = usage.get("inputTokens", 0) * USD_IN + usage.get("outputTokens", 0) * USD_OUT
        table.update_item(
            Key={"PK": "COST", "SK": month},
            UpdateExpression="ADD usd :u",
            ExpressionAttributeValues={":u": Decimal(str(round(usd, 6)))},
        )
        return "".join(c.get("text", "") for c in out["output"]["message"]["content"])
    return None


def json_part(text, opener):
    """Erstes JSON-Array aus Claudes Antwort, sonst []."""
    m = re.search(r"\[.*\]", text or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else []
    except ValueError:
        return []
    return [d for d in data if isinstance(d, opener)] if isinstance(data, list) else []


def ideas(profile, month):
    text = claude(
        f"Das hat jemand gelesen und bewertet (♥ bis ♥♥♥):\n{profile}\n\n"
        "Schlage 30 Bücher vor, die dieser Person gefallen könnten und die sie noch nicht kennt. "
        "Nur Bücher, die es auf Deutsch gibt, nur echte Titel. "
        'Antworte nur mit JSON: [{"title": "deutscher Titel", "author": "Name"}, …]',
        month,
    )
    return [
        {"title": str(d["title"]), "author": str(d["author"]), "source": "ki"}
        for d in json_part(text, dict)
        if d.get("title") and d.get("author")
    ]


def rank(profile, cands, month):
    """Reihenfolge der Kandidaten (Indizes), beste zuerst. Ohne Claude: Freunde, Neuheiten, Ideen wie gesammelt."""
    listing = "\n".join(
        f"{n}. {c['title']} – {c['author']} [{c.get('genre') or '?'}] {REASONS[c['source']]}"
        for n, c in enumerate(cands)
    )
    text = claude(
        f"Leseprofil (♥ bis ♥♥♥, abgebrochen = mochte es nicht):\n{profile}\n\nKandidaten:\n{listing}\n\n"
        f"Wähle die {SIZE} Kandidaten, die am besten zum Profil passen, beste zuerst. "
        "Neuere Bewertungen wiegen mehr als alte. Antworte nur mit einem JSON-Array der Nummern.",
        month,
    )
    order = list(dict.fromkeys(n for n in json_part(text, int) if 0 <= n < len(cands)))
    return order or list(range(len(cands)))


def build(sub, today=None):
    """Neue Liste für eine Person. Gibt die Anzahl zurück."""
    today = today or date.today()
    month = today.isoformat()[:7]
    items = query_all(f"USER#{sub}")
    mine = [i for i in items if i["SK"].startswith("BOOK#")]
    nope = [i for i in items if i["SK"].startswith("REC_NO#")]
    profile = profile_text(mine, today)
    raw = from_friends(sub, mine, today) + (ideas(profile, month) if profile else [])
    resolved = [hit for _, hit in buecher.look(raw, resolve, "Empfehlung", whole=True) if hit]
    cands = []
    for c in resolved + new_releases(mine, today):
        book = {"SK": f"BOOK#{c['googleId']}", "title": c["title"], "author": c["author"]}
        if not known(book, mine) and not known(book, nope) and not known(book, cands):
            cands.append({**c, "SK": book["SK"]})
    order = rank(profile, cands, month) if profile and cands else list(range(len(cands)))
    best = sorted(
        enumerate(order[:SIZE]),
        key=lambda p: p[0] - (NEW_BONUS if is_new(cands[p[1]]["published"], today) else 0),
    )
    # overwrite_by_pkeys: alte und neue Empfehlung mit gleicher ID nicht doppelt in einem Batch
    with table.batch_writer(overwrite_by_pkeys=["PK", "SK"]) as batch:
        for old in items:
            if old["SK"].startswith("REC#"):
                batch.delete_item(Key={"PK": old["PK"], "SK": old["SK"]})
        for place, (_, n) in enumerate(best):
            c = cands[n]
            rec = {
                "PK": f"USER#{sub}",
                "SK": f"REC#{c['googleId']}",
                "rank": place,
                "new": is_new(c["published"], today),
                **{k: c.get(k) for k in ("title", "author", "cover", "published", "genre", "blurb", "source")},
            }
            batch.put_item(Item={k: v for k, v in rec.items() if v not in (None, "")})
        batch.put_item(Item={"PK": f"USER#{sub}", "SK": "REC_META", "at": today.isoformat()})
    return len(best)


def due(sub, today):
    """Neu rechnen, wenn es noch keine Liste gibt, sie 30 Tage alt ist oder fast leer gewischt."""
    items = query_all(f"USER#{sub}", "REC")
    meta = next((i for i in items if i["SK"] == "REC_META"), None)
    left = sum(1 for i in items if i["SK"].startswith("REC#"))
    return meta is None or (today - date.fromisoformat(meta["at"])).days >= EVERY_DAYS or left < REFILL_BELOW


def nightly(event, context):
    """EventBridge, jede Nacht: alle fälligen Personen.
    Einmal-Auslöser {"sk": "IMPORT#quarto"}: nur Personen mit diesem Eintrag, sofort (auch wenn nicht fällig)."""
    today = date.today()
    only = (event or {}).get("sk")
    # shortcut: Scan über die ganze Tabelle, reicht für wenige hundert Personen; danach eigene Liste der Profile
    kwargs = {
        "FilterExpression": "SK = :p",
        "ExpressionAttributeValues": {":p": only or "PROFILE"},
        "ProjectionExpression": "PK",
    }
    subs = []
    while True:
        resp = table.scan(**kwargs)
        subs += [i["PK"].removeprefix("USER#") for i in resp["Items"]]
        if "LastEvaluatedKey" not in resp:
            break
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
    done = 0
    for sub in subs:
        if only or due(sub, today):
            try:
                build(sub, today)
                done += 1
            except Exception as e:  # eine Person darf die anderen nicht aufhalten
                print(f"Empfehlungen {sub}: {e}")
    print(f"Empfehlungen: {done} von {len(subs)} neu berechnet")
    return {"done": done}


# ---------- API ----------


def to_dto(i):
    return {
        "id": i["SK"].removeprefix("REC#"),
        "title": i["title"],
        "author": i.get("author") or "",
        "cover": i.get("cover"),
        "published": i.get("published"),
        "genre": i.get("genre"),
        "blurb": i.get("blurb") or "",
        "reason": REASONS.get(i.get("source"), ""),
        "new": bool(i.get("new")),
    }


def recs(sub):
    items = query_all(f"USER#{sub}", "REC#")
    return [to_dto(i) for i in sorted(items, key=lambda i: int(i["rank"]))]


def take(sub, rec_id):
    """Rechts gewischt: auf die Merkliste, aus den Empfehlungen raus."""
    key = {"PK": f"USER#{sub}", "SK": f"REC#{rec_id}"}
    rec = table.get_item(Key=key).get("Item")
    if not rec:
        return None
    book = buecher.add(
        sub,
        {
            "googleId": rec_id,
            "status": "merk",
            **{k: rec.get(k) for k in ("title", "author", "cover", "published", "genre")},
        },
    )
    table.delete_item(Key=key)
    return book


def reject(sub, rec_id):
    """Links gewischt: weg und nie wieder vorschlagen."""
    key = {"PK": f"USER#{sub}", "SK": f"REC#{rec_id}"}
    rec = table.get_item(Key=key).get("Item")
    if not rec:
        return False
    table.put_item(
        Item={"PK": f"USER#{sub}", "SK": f"REC_NO#{rec_id}", "title": rec["title"], "author": rec.get("author") or ""}
    )
    table.delete_item(Key=key)
    return True
