"""Regal-Import: ein Foto je Regalbrett, Haiku liest die Rücken, der Stapel liegt im Konto bis Fertig oder Verwerfen.

Datenmodell (PK USER#<sub>): REGAL#<id> mit crop (gedrehter Ausschnitt als data-URL), title, author,
hit (BookHit oder fehlt), have (steht schon in der Liste),
status (gelesen|lese|merk|nein, fehlt = noch offen), rating, year (0 = unbekannt).
"""

import re
import time

import buecher
import empfehlungen
from db import query_all, table

MAX_BOOKS = 30  # Rechtecke je Foto
MAX_NEW = 30  # je Aufruf
CROP_MAX = 60_000  # Zeichen der data-URL, damit der Eintrag klein bleibt
STATUS = ("gelesen", "lese", "merk", "nein")
FIND = (
    "Das Foto zeigt ein Regalbrett. Bücher stehen, liegen gestapelt oder lehnen schräg. "
    "Finde jedes einzelne Buch, dessen Rücken mit Schrift sichtbar ist (nicht die Seitenschnitte, nicht Dekoration). "
    'Antworte nur mit einem JSON-Array: [{"x0": 0, "y0": 0, "x1": 10, "y1": 30, "turn": 270}]. '
    "x0, y0 ist die obere linke, x1, y1 die untere rechte Ecke eines Rechtecks um genau diesen Rücken, "
    "in Prozent der Bildbreite und Bildhöhe (0 bis 100). "
    "turn: Um wie viel Grad (0, 90, 180 oder 270) muss man das Rechteck im Uhrzeigersinn drehen, "
    "damit die Schrift waagerecht und aufrecht steht? "
    "Läuft die Schrift von oben nach unten, ist es 270. Von unten nach oben 90. Auf dem Kopf 180. Normal 0."
)
READ = (
    "Jedes der {n} Bilder zeigt den Rücken eines Buchs, schon gedreht. Lies Titel und Autor. "
    "Antworte nur mit einem JSON-Array mit genau {n} Einträgen in der Reihenfolge der Bilder: "
    '[{{"title": "...", "author": "...", "upright": true}}]. '
    "title ist der Buchtitel, auch wenn er ein langer Satz ist, ohne Verlag und Reihe. "
    "title null, wenn nicht sicher lesbar. "
    "author null, wenn nicht lesbar. "
    "upright false, wenn die Schrift auf dem Kopf steht."
)


def key(user_id, item_id):
    return {"PK": f"USER#{user_id}", "SK": f"REGAL#{item_id}"}


def first_hit(entry):
    """Erster Treffer, dessen Titel zum gelesenen passt. Sonst None: lieber „nicht erkannt“ als ein falsches Buch."""
    hits = buecher.search(f"{entry['title']} {entry.get('author') or ''}".strip())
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


def num(v, low, high):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high else None


def find_books(image):
    """Rechtecke (Prozent) mit Drehung je Buchrücken. None, wenn der Monatsdeckel erreicht ist."""
    text = empfehlungen.claude(FIND, buecher.today()[:7], image, max_tokens=2500)
    if text is None:
        return None
    boxes = []
    for d in empfehlungen.json_part(text, dict)[:MAX_BOOKS]:
        x0, y0, x1, y1 = (num(d.get(k), 0, 100) for k in ("x0", "y0", "x1", "y1"))
        if None in (x0, y0, x1, y1) or x1 - x0 < 1 or y1 - y0 < 1:
            continue
        turn = d.get("turn")
        boxes.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "turn": turn if turn in (90, 180, 270) else 0})
    return boxes


def read_crops(images):
    """Gedrehte Ausschnitte lesen (ein Aufruf, bis 10 Bilder) und bei Google Books nachschlagen. None bei Deckel."""
    text = empfehlungen.claude(
        READ.format(n=len(images)), buecher.today()[:7], images[:10], max_tokens=150 * len(images) + 100
    )
    if text is None:
        return None
    reads = empfehlungen.json_part(text, dict)
    out = []
    for i in range(len(images[:10])):
        d = reads[i] if i < len(reads) else {}
        out.append(
            {
                "title": str(d.get("title") or "").strip()[:200],
                "author": str(d.get("author") or "").strip()[:200],
                "upright": d.get("upright") is not False,
            }
        )
    looked = buecher.look([o for o in out if o["title"]], lambda t, a: first_hit({"title": t, "author": a}), "Regal")
    found = {id(e): h for e, h in looked}
    return [{**o, "hit": found.get(id(o))} for o in out]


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
        if not isinstance(raw, dict):
            continue
        hit = raw.get("hit") if isinstance(raw.get("hit"), dict) and raw["hit"].get("googleId") else None
        item = {
            **key(user_id, f"{stamp:013d}-{n:03d}"),
            "title": str(raw.get("title") or "")[:200],
            "author": str(raw.get("author") or "")[:200],
            "have": bool(hit) and has(own, hit),
        }
        crop = raw.get("crop")
        if isinstance(crop, str) and crop.startswith("data:image/jpeg;base64,") and len(crop) <= CROP_MAX:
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
