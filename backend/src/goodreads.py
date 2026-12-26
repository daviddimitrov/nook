"""Goodreads-Import aus der CSV (goodreads_library_export.csv). Das Handy liest die Datei und schickt Pakete.

Gelesene Bücher ohne Sterne kommen als „bewerten“ mit Treffer zurück und werden erst mit Herzen gespeichert
(in Purl gibt es nichts Gelesenes ohne Bewertung). Je Buch: deutsche Ausgabe über Open Library (lang=de)
und Google per ISBN, sonst die Ausgabe aus der Datei, sonst die normale Suche.
Was schon in der Liste steht, wird übersprungen und nie überschrieben.
"""

import json
import re
import urllib.parse
import urllib.request

import buecher
import regal
import suche

MAX = 8  # Bücher je Aufruf, damit das API-Gateway (29 s) reicht
SHELF = {"read": "gelesen", "currently-reading": "lese", "to-read": "merk"}


def hearts(stars):
    """5 Sterne = 3 Herzen, 4 = 2, 1 bis 3 = 1."""
    return {5: 3, 4: 2}.get(stars, 1)


def german(title, author):
    """Deutsche Ausgabe laut Open Library: (Titel, ISBNs) oder None."""
    query = urllib.parse.urlencode(
        {
            "q": f"{title} {author}",
            "lang": "de",
            "limit": 5,
            "fields": "key,title,author_name,editions,editions.title,editions.language,editions.isbn",
        }
    )
    request = urllib.request.Request(f"{buecher.OPENLIBRARY}?{query}", headers={"User-Agent": "Purl (privat)"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=6) as response:  # noqa: S310 - feste https-URL
        docs = json.loads(response.read()).get("docs") or []
    for d in docs:
        if not buecher.matches(
            {"title": d.get("title") or "", "author": ", ".join(d.get("author_name") or [])}, title, author
        ):
            continue
        ed = ((d.get("editions") or {}).get("docs") or [{}])[0]
        if "ger" in (ed.get("language") or []) and ed.get("title"):
            return ed["title"], ed.get("isbn") or []
    return None


def find(row):
    """Bester Treffer (BookHit) oder None."""
    title, author = buecher.clean_title(row["title"]), row["author"]
    de = german(title, author)
    if de:
        for isbn in de[1][:2]:
            hit = next(iter(suche.by_isbn(isbn)), None)
            if hit:
                return hit
        hit = next((h for h in suche.search(f"{de[0]} {author}") if buecher.matches(h, de[0], author)), None)
        if hit:
            return hit
    for isbn in (row.get("isbn13"), row.get("isbn")):
        hit = next(iter(suche.by_isbn(isbn)), None)
        if hit:
            return hit
    return next((h for h in suche.search(f"{title} {author}") if buecher.matches(h, title, author)), None)


def year_of(date):
    """„2025/03/14“ wird 2025, leer oder unsinnig 0 (= Früher)."""
    y = int(date[:4]) if re.match(r"\d{4}", date or "") else 0
    return y if 1900 < y <= int(buecher.today()[:4]) else 0


def clean(raw):
    if not isinstance(raw, dict) or str(raw.get("shelf")) not in SHELF or not str(raw.get("title") or "").strip():
        return None
    stars = raw.get("stars") if isinstance(raw.get("stars"), int) and 0 <= raw["stars"] <= 5 else 0
    rating = raw.get("rating")
    if not (isinstance(rating, int) and not isinstance(rating, bool) and 0 <= rating <= 3):
        rating = hearts(stars) if stars else None  # None: erst bewerten lassen
    hit = raw.get("hit") if isinstance(raw.get("hit"), dict) and raw["hit"].get("googleId") else None
    return {
        "title": str(raw["title"]).strip()[:200],
        "author": str(raw.get("author") or "").strip()[:200],
        "isbn": str(raw.get("isbn") or "")[:13],
        "isbn13": str(raw.get("isbn13") or "")[:13],
        "status": SHELF[raw["shelf"]],
        "rating": rating,
        "year": year_of(str(raw.get("read") or "")),
        "hit": regal.hit_of(hit) if hit else None,  # „Suchen“ im Ergebnis: selbst gewählter Treffer
    }


def run(user_id, rows):
    """Ein Paket übernehmen. Je Buch result neu | da | fehlt | bewerten (mit hit), in derselben Reihenfolge."""
    rows = [r for r in map(clean, (rows if isinstance(rows, list) else [])[:MAX]) if r]
    own = buecher.books_of(user_id)
    for r in rows:
        r["have"] = not r["hit"] and any(buecher.matches(b, buecher.clean_title(r["title"]), r["author"]) for b in own)
    todo = [r for r in rows if not r["hit"] and not r["have"]]
    found = {id(r): h for r, h in buecher.look(todo, find, "Goodreads", whole=True)}
    out = []
    for r in rows:
        hit = r["hit"] or found.get(id(r))
        if r["have"] or (hit and regal.has(own, hit)):
            result = "da"
        elif not hit:
            result = "fehlt"
        elif r["status"] == "gelesen" and r["rating"] is None:
            out.append(
                {"title": r["title"], "author": r["author"], "status": r["status"], "result": "bewerten", "hit": hit}
            )
            continue
        else:
            book = buecher.add(user_id, {**hit, "status": "lese" if r["status"] == "lese" else "merk"})
            if book and r["status"] == "gelesen":
                buecher.update(
                    user_id, hit["googleId"], {"status": "gelesen", "rating": r["rating"], "year": r["year"]}
                )
            own.append({"SK": f"BOOK#{hit['googleId']}", "title": hit["title"], "author": hit["author"]})
            result = "neu"
        out.append({"title": r["title"], "author": r["author"], "status": r["status"], "result": result})
    return out
