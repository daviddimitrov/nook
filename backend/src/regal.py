"""Regal-Import: ein Foto je Regalbrett, Haiku liest die Rücken, der Stapel liegt im Konto bis Fertig oder Verwerfen.

Datenmodell (PK USER#<sub>): REGAL#<id> mit crop (kleines JPEG als data-URL), title, author, hit (BookHit oder fehlt),
have (steht schon in der Liste), status (gelesen|lese|merk|nein, fehlt = noch offen), rating, year (0 = unbekannt).
"""

import re
import time

import buecher
import empfehlungen
from db import query_all, table

MAX_SPINES = 25
MAX_NEW = 30  # je Aufruf, ein Foto hat höchstens so viele Rücken
CROP_MAX = 30_000  # Zeichen der data-URL, damit der Eintrag klein bleibt
STATUS = ("gelesen", "lese", "merk", "nein")
PROMPT = (
    "Das Foto zeigt ein Regalbrett mit Buchrücken. Lies jeden Rücken von links nach rechts. "
    'Antworte nur mit einem JSON-Array: [{"title": "...", "author": "...", "x0": 0, "x1": 8}]. '
    "x0 und x1 sind linker und rechter Rand des Rückens in Prozent der Bildbreite (0 bis 100). "
    "author null, wenn nicht lesbar. Rücken ohne lesbaren Titel weglassen."
)


def key(user_id, item_id):
    return {"PK": f"USER#{user_id}", "SK": f"REGAL#{item_id}"}


def first_hit(entry):
    hits = buecher.search(f"{entry['title']} {entry.get('author') or ''}".strip())
    return hits[0] if hits else None


def read_photo(image):
    """Rücken lesen und bei Google Books nachschlagen. None, wenn der Monatsdeckel erreicht ist."""
    text = empfehlungen.claude(PROMPT, buecher.today()[:7], image, max_tokens=2000)
    if text is None:
        return None
    spines = []
    for d in empfehlungen.json_part(text, dict)[:MAX_SPINES]:
        title = str(d.get("title") or "").strip()
        x0, x1 = d.get("x0"), d.get("x1")
        if title and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (x0, x1)) and x0 < x1:
            spines.append({"title": title[:200], "author": str(d.get("author") or "")[:200], "x0": x0, "x1": x1})
    looked = buecher.look(spines, lambda t, a: first_hit({"title": t, "author": a}), "Regal")
    found = {id(e): h for e, h in looked}
    return [{**s, "hit": found.get(id(s))} for s in spines]


def list_items(user_id):
    return [dto(i) for i in sorted(query_all(f"USER#{user_id}", "REGAL#"), key=lambda i: i["SK"])]


def dto(item):
    return {k: v for k, v in item.items() if k not in ("PK", "SK")} | {"id": item["SK"][6:]}


def add(user_id, items):
    """Neue Rücken in den Stapel. Was schon im Regal steht, bekommt have=True und wird beim Import übersprungen."""
    own = buecher.books_of(user_id)
    out = []
    stamp = int(time.time() * 1000)
    for n, raw in enumerate((items if isinstance(items, list) else [])[:MAX_NEW]):
        if not isinstance(raw, dict) or not str(raw.get("title") or "").strip():
            continue
        hit = raw.get("hit") if isinstance(raw.get("hit"), dict) and raw["hit"].get("googleId") else None
        crop = raw.get("crop")
        item = {
            **key(user_id, f"{stamp:013d}-{n:03d}"),
            "title": str(raw["title"])[:200],
            "author": str(raw.get("author") or "")[:200],
            "have": bool(hit) and has(own, hit),
        }
        if isinstance(crop, str) and crop.startswith("data:image/") and len(crop) <= CROP_MAX:
            item["crop"] = crop
        if hit:
            item["hit"] = hit_of(hit)
        table.put_item(Item=item)
        out.append(dto(item))
    return out


def hit_of(hit):
    keep = ("googleId", "title", "author", "published", "cover", "genre", "pages", "blurb")
    return {k: v for k, v in hit.items() if k in keep and v is not None}


def has(own, hit):
    return any(b["SK"] == f"BOOK#{hit['googleId']}" or buecher.matches(b, hit["title"], hit["author"]) for b in own)


def update(user_id, item_id, body):
    if not re.fullmatch(r"[\w-]{1,40}", item_id):
        return None
    item = table.get_item(Key=key(user_id, item_id)).get("Item")
    if item is None:
        return None
    if "status" in body:
        if body["status"] not in (*STATUS, None):
            raise ValueError("status gelesen, lese, merk oder nein")
        item.pop("status", None)
        item.pop("rating", None)
        item.pop("year", None)
        if body["status"]:
            item["status"] = body["status"]
        if body["status"] == "gelesen":
            rating, year = body.get("rating"), body.get("year", 0)
            if rating not in (0, 1, 2, 3) or isinstance(rating, bool):
                raise ValueError("gelesen braucht rating 0 bis 3")
            if year != 0 and not (isinstance(year, int) and 1900 < year <= int(buecher.today()[:4])):
                raise ValueError("year: 0 (unbekannt) oder ein Jahr")
            item["rating"], item["year"] = rating, year
    if isinstance(body.get("hit"), dict) and body["hit"].get("googleId"):
        # „Per Titel suchen“: richtiges Buch statt Fehltreffer
        hit = hit_of(body["hit"])
        item["hit"] = hit
        item["have"] = has(buecher.books_of(user_id), hit)
    table.put_item(Item=item)
    return dto(item)


def drop(user_id):
    for i in query_all(f"USER#{user_id}", "REGAL#"):
        table.delete_item(Key={"PK": i["PK"], "SK": i["SK"]})


def finish(user_id):
    """Entschiedene Bücher in die Liste, danach ist der Stapel leer. Gibt die Zahl der neuen Bücher zurück."""
    done = 0
    for i in query_all(f"USER#{user_id}", "REGAL#"):
        hit, status = i.get("hit"), i.get("status")
        if not hit or status not in ("gelesen", "lese", "merk") or i.get("have"):
            continue
        if buecher.add(user_id, {**hit, "status": "lese" if status == "lese" else "merk"}):
            if status == "gelesen":
                read = {"status": "gelesen", "rating": int(i["rating"]), "year": int(i["year"])}
                buecher.update(user_id, hit["googleId"], read)
            done += 1
    drop(user_id)
    return done
