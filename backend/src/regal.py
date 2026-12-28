"""Regal-Import: ein Foto je Regalbrett, Haiku liest Titel und Autoren, der Stapel liegt im Konto.

Er bleibt bis Fertig oder Verwerfen.

Datenmodell (PK USER#<sub>): REGAL#<id> mit title, author (vom Rücken gelesen),
hit (BookHit oder fehlt), have (steht schon in der Liste),
status (gelesen|lese|merk|nein, fehlt = noch offen), stars, year (0 = unbekannt).
"""

import re
import time

import buecher
import empfehlungen
import suche
from db import query_all, table

MAX_BOOKS = 30  # Bücher je Foto
MAX_NEW = 30  # je Aufruf
STATUS = ("gelesen", "lese", "merk", "nein")
PROMPT = (
    "Das Foto zeigt ein Regalbrett mit Büchern. Sie stehen, liegen gestapelt oder lehnen schräg, "
    "die Schrift kann gedreht sein oder auf dem Kopf stehen. "
    "Lies jeden Buchrücken, dessen Titel du sicher lesen kannst. "
    'Antworte nur mit einem JSON-Array: [{"title": "...", "author": "..."}]. '
    "title ist der Buchtitel, auch wenn er ein langer Satz ist, ohne Verlag und Reihe. "
    "author null, wenn nicht lesbar. Bücher ohne sicher lesbaren Titel weglassen."
)


def key(user_id, item_id):
    return {"PK": f"USER#{user_id}", "SK": f"REGAL#{item_id}"}


def first_hit(entry):
    """Erster Treffer, dessen Titel zum gelesenen passt. Sonst None: lieber „nicht erkannt“ als ein falsches Buch."""
    hits = suche.search(f"{entry['title']} {entry.get('author') or ''}".strip())
    title, author = entry["title"], entry.get("author")
    surname = buecher.norm((author or "").split(",")[0].split()[-1]) if author else ""

    def same(h):
        # Der Titel auf dem Rücken ist oft gekürzt, selten länger als bei Google
        want, got = buecher.norm(title), buecher.norm(h["title"])
        return (
            bool(want)
            and bool(got)
            and (got.startswith(want) or want.startswith(got))
            and surname in buecher.norm(h["author"])
        )

    return next((h for h in hits if same(h)), None)


def read_photo(image):
    """Titel und Autoren vom Foto lesen und bei Google Books nachschlagen. None, wenn der Monatsdeckel erreicht ist."""
    text = empfehlungen.claude(PROMPT, buecher.today()[:7], image, max_tokens=2500)
    if text is None:
        return None
    books = []
    for d in empfehlungen.json_part(text, dict)[:MAX_BOOKS]:
        title = str(d.get("title") or "").strip()
        if title:
            books.append({"title": title[:200], "author": str(d.get("author") or "")[:200]})
    looked = buecher.look(books, lambda t, a: first_hit({"title": t, "author": a}), "Regal")
    found = {id(e): h for e, h in looked}
    return [{**b, "hit": found.get(id(b))} for b in books]


def list_items(user_id):
    return [dto(i) for i in sorted(query_all(f"USER#{user_id}", "REGAL#"), key=lambda i: i["SK"])]


def dto(item):
    out = {k: v for k, v in item.items() if k not in ("PK", "SK", "stars", "rating")} | {"id": item["SK"][6:]}
    if "stars" in item:
        out["rating"] = item["stars"]
    elif item.get("status") == "gelesen":
        del out["status"]  # noch mit den alten Herzen entschieden: noch mal fragen
    return out


def add(user_id, items):
    """Neue Rücken in den Stapel. Was schon im Regal steht, bekommt have=True und wird beim Import übersprungen."""
    own = buecher.books_of(user_id)
    out = []
    stamp = int(time.time() * 1000)
    for n, raw in enumerate((items if isinstance(items, list) else [])[:MAX_NEW]):
        if not isinstance(raw, dict):
            continue
        hit = raw.get("hit") if isinstance(raw.get("hit"), dict) and raw["hit"].get("googleId") else None
        item = {
            **key(user_id, f"{stamp:013d}-{n:03d}"),
            "title": str(raw.get("title") or "")[:200],
            "author": str(raw.get("author") or "")[:200],
            "have": bool(hit) and has(own, hit),
        }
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
        item.pop("stars", None)
        item.pop("year", None)
        if body["status"]:
            item["status"] = body["status"]
        if body["status"] == "gelesen":
            rating, year = body.get("rating"), body.get("year", 0)
            if rating not in range(6) or isinstance(rating, bool):
                raise ValueError("gelesen braucht rating 0 bis 5")
            if year != 0 and not (isinstance(year, int) and 1900 < year <= int(buecher.today()[:4])):
                raise ValueError("year: 0 (unbekannt) oder ein Jahr")
            item["stars"], item["year"] = rating, year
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
        if status == "gelesen" and "stars" not in i:
            continue
        if buecher.add(user_id, {**hit, "status": "lese" if status == "lese" else "merk"}):
            if status == "gelesen":
                read = {"status": "gelesen", "rating": int(i["stars"]), "year": int(i["year"])}
                buecher.update(user_id, hit["googleId"], read)
            done += 1
    drop(user_id)
    return done
