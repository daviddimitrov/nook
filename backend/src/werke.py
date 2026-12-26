"""Werk-Pool für Empfehlungen: Bücher aus DNB, Google Books und Open Library, je Werk einmal von Claude analysiert.

Datenmodell (gleiche Tabelle):
- PK WORK, SK <Werk-ID>: title, author, isbn, orig_title, year, pages, publisher, hints (DNB-Gattungen),
  cover, googleId, blurb, pop, first_year, ol_key, enriched (= ENRICH_V, wenn Google/Open Library abgefragt),
  analysis oder analysis_failed, keys
- PK WKEY, SK <Schlüssel>: work. Schlüssel: isbn:<ISBN-13> und t:<Titel>|<Nachname> (deutscher und Originaltitel)

Werk-ID = ISBN-13 der ersten gefundenen deutschen Ausgabe. Weitere Ausgaben und Übersetzungen landen über
die Titel-Schlüssel beim selben Werk. Bücher ohne ISBN kommen nicht in den Pool.

Quellen je Feld (erste mit Wert gewinnt; Claude entscheidet nie über Metadaten):
- ISBN, Titel, Autor:in, Originaltitel, Jahr, Seiten, Verlag, Gattung: DNB
- Cover, Klappentext: DNB (alle Ausgaben), Cover sonst Open Library, beides zuletzt Google Books
- Beliebtheit, Jahr der Erstausgabe: Open Library („will lesen“ + Bewertungen), dazu Herzen in Purl
"""

import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal

import buecher
from db import query_all, table

ENRICH_V = 6  # Version der Anreicherung; 2: große Cover, Open-Library-Werk (ol_key); 3: Erscheinungstag, DNB-Cover;
# 4: Klappentext vom Verlag (DNB); 5: Cover geprüft (lädt, kein Platzhalter), ganzer Klappentext von Google
# 6: Klappentext und Cover aus allen DNB-Ausgaben, Google nur Reserve
BLURB_V = 2  # Version der gemerkten Klappentexte; 2: ohne Hörbuch-, Schmuckausgaben- und Werbetexte
MIN_COVER_PX = 150  # schmaler ist ein Platzhalter (Google „kein Bild“: 128 px) oder unbrauchbar
MAX_WORKS = 10_000  # shortcut: Richtwert aus dem Konzept, bei ~3 KB je Werk ~30 MB; nach echten Größen anpassen

# Keine eigenen Werke: Merch, Hefte, Spiele (dazu buecher.JUNK: Sekundärliteratur, Hörbücher, Boxen)
MERCH = re.compile(
    r"malbuch|mal- und|sticker|tarot|häkel|strick|kalender|notizbuch|journal|puzzle|trivia|quiz|spiel\b"
    r"|postkarte|kochbuch|fanbuch|art of|leseprobe|e-book|ebook|die graphic novel|^\d+\.\s*auflage",
    re.I,
)

# ---------- Genre-Taxonomie (Oberbegriffe = buecher.GENRE_LIST), nur von Hand erweitern ----------

TAXONOMY = {
    "Fantasy": ("High Fantasy", "Epic Fantasy", "Dark Fantasy", "Urban Fantasy", "Cozy Fantasy", "Märchenadaption"),
    "Romantasy": ("Fae", "Drachen", "Enemies to Lovers"),
    "Science-Fiction": ("Space Opera", "Hard SF", "Cyberpunk", "Zeitreise", "Erstkontakt"),
    "Dystopie": ("Postapokalypse", "Überwachungsstaat"),
    "Liebesroman": ("Romantic Comedy", "New Adult", "Sports Romance", "Historische Romance", "Dark Romance"),
    "Krimi & Thriller": ("Cosy Crime", "Psychothriller", "Polizeikrimi", "Regionalkrimi", "Spionage", "True Crime"),
    "Horror": ("Übernatürlicher Horror", "Psychohorror", "Gothic"),
    "Klassiker": (),
    "Gegenwartsroman": ("Familienroman", "Gesellschaftsroman", "Coming of Age", "Feel-Good"),
    "Historischer Roman": ("Antike", "Mittelalter", "Frühe Neuzeit", "19. Jahrhundert", "20. Jahrhundert"),
    "Western": (),
    "Graphic Novel": (),
    "Kinderbuch": (),
    "Jugendbuch": (),
    "Biografie & Memoir": (),
    "Sachbuch & Ratgeber": (
        "Psychologie",
        "Geschichte",
        "Naturwissenschaft",
        "Gesellschaft & Politik",
        "Wirtschaft",
        "Selbsthilfe",
    ),
}
GENRE_PATHS = tuple(g for top, subs in TAXONOMY.items() for g in (top, *(f"{top}/{s}" for s in subs)))

# DNB-Gattungen (MARC 655, Index fsw) für die Neuheiten-Suche je Genre
DNB_GENRES = {
    "Fantasy": "Fantasy",
    "Romantasy": "New Adult/Romantasy und Romantic Fantasy",
    "Science-Fiction": "Science Fiction",
    "Dystopie": "Science Fiction",
    "Liebesroman": "Unterhaltung/Liebesgeschichten",
    "Krimi & Thriller": "Thriller",
    "Horror": "Horror",
    "Gegenwartsroman": "Gegenwartsliteratur",
    "Historischer Roman": "Historische",
    "Graphic Novel": "Comic",
    "Kinderbuch": "Kinderbuch",
    "Jugendbuch": "Jugendbuch",
    "Biografie & Memoir": "Biografien",
}

# ---------- Analyse-Schema: feste Werte, alles andere wird abgelehnt ----------

FEATURES = {
    "tempo": ("langsam", "ausgewogen", "rasant"),
    "laenge": ("kurz", "mittel", "lang"),
    "ton": ("leicht", "humorvoll", "bewegend", "duester"),
    "welt": ("realistisch", "leicht_fantastisch", "fantastisch", "futuristisch"),
    "komplexitaet": ("linear", "mehrere_straenge", "verschachtelt"),
    "spannung": ("niedrig", "mittel", "hoch"),
}
THEMES = (
    "Freundschaft",
    "Familie",
    "Liebe",
    "Identität",
    "Macht",
    "Verlust",
    "Erwachsenwerden",
    "Gesellschaft",
    "Krieg",
    "Rache",
    "Überleben",
    "Gerechtigkeit",
    "Natur",
    "Glaube",
    "Psyche",
    "Abenteuer",
)

EXAMPLES = """Beispiel 1 – Flammengeküsst (Fourth Wing) von Rebecca Yarros:
{"genres": ["Romantasy/Drachen", "Fantasy/Epic Fantasy"], "tempo": "rasant", "laenge": "lang", "ton": "duester",
 "welt": "fantastisch", "komplexitaet": "linear", "spannung": "hoch", "themen": ["Liebe", "Überleben", "Macht"],
 "reihe": {"name": "The Empyrean", "band": 1}, "konfidenz": 0.9}

Beispiel 2 – Der Astronaut (Project Hail Mary) von Andy Weir:
{"genres": ["Science-Fiction/Hard SF", "Science-Fiction/Erstkontakt"], "tempo": "rasant", "laenge": "lang",
 "ton": "humorvoll", "welt": "futuristisch", "komplexitaet": "verschachtelt", "spannung": "hoch",
 "themen": ["Freundschaft", "Überleben", "Abenteuer"], "reihe": null, "konfidenz": 0.95}

Beispiel 3 – Kim Jiyoung, geboren 1982 von Cho Nam-joo:
{"genres": ["Gegenwartsroman/Gesellschaftsroman"], "tempo": "ausgewogen", "laenge": "kurz", "ton": "bewegend",
 "welt": "realistisch", "komplexitaet": "linear", "spannung": "niedrig",
 "themen": ["Gesellschaft", "Identität", "Familie"], "reihe": null, "konfidenz": 0.8}"""


def validate(data):
    """Claudes Analyse prüfen und bereinigen. ValueError mit allen Fehlern, wenn sie nicht zum Schema passt."""
    if not isinstance(data, dict):
        raise ValueError("kein JSON-Objekt")
    errors, out = [], {}
    genres = data.get("genres")
    if not isinstance(genres, list) or not all(g in GENRE_PATHS for g in genres) or len(genres) > 3:
        errors.append("genres: Liste mit 0 bis 3 Werten aus der Genre-Liste")
    else:
        out["genres"] = list(dict.fromkeys(genres))
    for name, values in FEATURES.items():
        if data.get(name) not in values:
            errors.append(f"{name}: einer von {', '.join(values)}")
        else:
            out[name] = data[name]
    themes = data.get("themen")
    if not isinstance(themes, list) or not 1 <= len(themes) <= 3 or not all(t in THEMES for t in themes):
        errors.append("themen: Liste mit 1 bis 3 Werten aus der Themen-Liste")
    else:
        out["themen"] = list(dict.fromkeys(themes))
    series = data.get("reihe")
    if series is not None:
        band = series.get("band") if isinstance(series, dict) else None
        name = series.get("name") if isinstance(series, dict) else None
        if not (isinstance(name, str) and 0 < len(name) <= 120 and isinstance(band, int) and 0 < band < 100):
            errors.append('reihe: null oder {"name": Text, "band": Zahl}')
        else:
            out["reihe"] = {"name": name, "band": band}
    conf = data.get("konfidenz")
    if isinstance(conf, bool) or not isinstance(conf, int | float) or not 0 <= conf <= 1:
        errors.append("konfidenz: Zahl von 0 bis 1")
    else:
        out["konfidenz"] = Decimal(str(round(float(conf), 2)))  # DynamoDB kennt keine float
    if errors:
        raise ValueError("; ".join(errors))
    return out


def parse_json(text):
    found = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(found.group(0)) if found else None
    except ValueError:
        return None


def analysis_prompt(work):
    return (
        "Analysiere dieses Buch für ein Empfehlungssystem.\n"
        f"Titel: {work['title']}\nAutor:in: {work.get('author') or 'unbekannt'}\n"
        f"Originaltitel: {work.get('orig_title') or '-'}\nErscheinungsjahr: {work.get('year') or '-'}\n"
        f"Seiten: {work.get('pages') or 'unbekannt'}\n"
        f"Gattung laut Katalog: {'; '.join(work.get('hints') or []) or '-'}\n"
        f"Klappentext: {work.get('blurb') or '-'}\n\n"
        f"Erlaubte genres (0 bis 3, Oberbegriff oder Oberbegriff/Untergenre): {', '.join(GENRE_PATHS)}\n"
        + "".join(f"{k}: {' | '.join(v)}\n" for k, v in FEATURES.items())
        + f"themen (1 bis 3): {', '.join(THEMES)}\n"
        "laenge: kurz unter 250 Seiten, mittel bis 450, lang darüber. "
        "reihe: erzählerische Buchreihe mit Name und Band, sonst null. "
        "konfidenz: wie sicher du das Buch kennst (0 bis 1)."
        " Erfinde keine neuen Werte.\n\n"
        f"{EXAMPLES}\n\nAntworte nur mit dem JSON-Objekt."
    )


def length_of(pages):
    """Länge aus der Seitenzahl der DNB (Metadaten gehen vor Claudes Schätzung)."""
    return None if not pages else "kurz" if pages < 250 else "mittel" if pages <= 450 else "lang"


def analyze(work, ask):
    """Analyse eines Werks über ask(prompt) -> Text oder None (Kostendeckel, Bedrock weg): dann None.

    Ungültige Antwort: ein Korrekturversuch, danach ValueError.
    """
    prompt = analysis_prompt(work)
    text = ask(prompt)
    if text is None:
        return None
    try:
        result = validate(parse_json(text))
    except ValueError as e:
        print(f"Analyse {work['SK']} ungültig, Korrekturversuch: {e}")
        text = ask(f"{prompt}\n\nDeine letzte Antwort war ungültig: {e}\nAntworte nur mit gültigem JSON.")
        if text is None:
            return None
        result = validate(parse_json(text))  # zweiter Fehler geht an den Aufrufer
    result["laenge"] = length_of(work.get("pages")) or result["laenge"]
    return result


# ---------- Quellen ----------


def isbn13(code):
    """ISBN-13 aus einer 10- oder 13-stelligen ISBN, sonst None."""
    digits = re.sub(r"[^\dXx]", "", code or "")
    if re.fullmatch(r"97[89]\d{10}", digits):
        return digits
    if re.fullmatch(r"\d{9}[\dXx]", digits):
        core = "978" + digits[:9]
        check = (10 - sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(core)) % 10) % 10
        return core + str(check)
    return None


def person(name):
    """DNB schreibt „Maas, Sarah J.“, Purl „Sarah J. Maas“."""
    last, _, first = (name or "").partition(", ")
    return f"{first} {last}".strip()


def text(value):
    # DNB markiert Artikel zum Überspringen beim Sortieren mit &#152; … &#156;
    # (buecher.marc hat sie schon zu ˜ und œ entschlüsselt)
    return re.sub(r"[˜\x98]([^œ\x9c]*)[œ\x9c]", r"\1", html.unescape(value)).strip(" /:;,")


MONTHS = (
    "januar",
    "februar",
    "märz",
    "april",
    "mai",
    "juni",
    "juli",
    "august",
    "september",
    "oktober",
    "november",
    "dezember",
)


def release_of(projected, published):
    """Erscheinungsmonat JJJJ-MM: geplant (MARC 263 „202703“) oder aus „August 2026“ (264 $c), sonst None."""
    if re.fullmatch(r"\d{6}", projected or ""):
        return f"{projected[:4]}-{projected[4:]}"
    m = re.search(r"([a-zä]+)\s+(\d{4})", (published or "").lower())
    return f"{m.group(2)}-{MONTHS.index(m.group(1)) + 1:02d}" if m and m.group(1) in MONTHS else None


def edition(record, merch=False):
    """Eine Ausgabe aus einem DNB-Datensatz, None ohne ISBN, Titel, Autor:in oder bei Merch/Sekundärliteratur.
    merch=True lässt Merch durch (Suche: auch Kochbücher und Kalender sind Bücher)."""
    first = lambda tag, code: next(iter(buecher.marc(record, tag, code)), "")  # noqa: E731
    isbn = next((i for i in map(isbn13, buecher.marc(record, "020", "a")) if i), None)
    title = text(first("245", "a"))
    author = person(text(first("100", "a")))
    if not (isbn and title and author) or buecher.JUNK.search(title) or (not merch and MERCH.search(title)):
        return None
    year = re.search(r"\d{4}", first("264", "c") or first("260", "c"))
    pages = re.search(r"(\d+) Seiten", first("300", "a"))
    return {
        "isbn": isbn,
        "title": buecher.clean_title(title),
        "author": author,
        "orig_title": text(first("240", "a")) or None,
        "orig_lang": first("041", "h") or None,
        "year": int(year.group(0)) if year else None,
        "pages": int(pages.group(1)) if pages else None,
        "publisher": text(first("264", "b")) or None,
        "release": release_of(first("263", "a"), first("264", "c")),
        "blurb_url": next((u for u in buecher.marc(record, "856", "u") if "services.dnb.de/plus/" in u), None),
        "hints": sorted({html.unescape(v) for v in buecher.marc(record, "655", "a")}),
    }


DNB_WAITS = (5, 20, 60, None)  # Sekunden zwischen Versuchen bei 429, None = aufgeben


def dnb(cql, n=50, start=1, waits=None, merch=False):
    """Ausgaben zu einer CQL-Suche bei der DNB. waits: Pausen bei 429, sonst DNB_WAITS."""
    params = urllib.parse.urlencode(
        {
            "version": "1.1",
            "operation": "searchRetrieve",
            "recordSchema": "MARC21-xml",
            "maximumRecords": n,
            "startRecord": start,
            "query": cql,
        }
    )
    xml = ""
    for wait in waits or DNB_WAITS:  # 429: alle Nachtläufe starten gleichzeitig, die DNB bremst dann kurz (22.12.)
        try:
            with urllib.request.urlopen(f"{buecher.DNB}?{params}", timeout=10) as response:  # noqa: S310 - feste https-URL
                xml = response.read().decode()
            break
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None:
                raise
            time.sleep(wait)
    return [e for r in re.findall(r"<record xmlns.*?</record>", xml, re.S) if (e := edition(r, merch))]


def google_isbn(volume_id):
    """ISBN-13 eines Google-Books-Bands (Purl speichert Bücher unter Googles ID), sonst None."""
    key = os.environ.get("GOOGLE_BOOKS_KEY", "").strip()
    url = f"{buecher.API}/{urllib.parse.quote(volume_id)}" + (f"?key={urllib.parse.quote(key)}" if key else "")
    with urllib.request.urlopen(url, timeout=6) as response:  # noqa: S310 - feste https-URL
        ids = (json.loads(response.read()).get("volumeInfo") or {}).get("industryIdentifiers") or []
    return next((isbn13(i.get("identifier")) for i in ids if isbn13(i.get("identifier"))), None)


def openlibrary_pop(title, author):
    """Beliebtheit, Cover und Jahr der Erstausgabe laut Open Library (Original- oder deutscher Titel).

    Dazu der Werk-Schlüssel (alle Ausgaben und Übersetzungen).
    (0, None, None, None), wenn Open Library es nicht kennt."""
    query = urllib.parse.urlencode(
        {
            "title": re.split(r"[:(\u2013]", title)[0].strip(),
            "author": author,
            "limit": 5,
            "fields": "key,title,author_name,want_to_read_count,ratings_count,cover_i,first_publish_year",
        }
    )
    request = urllib.request.Request(f"{buecher.OPENLIBRARY}?{query}", headers={"User-Agent": "Purl (privat)"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=6) as response:  # noqa: S310 - feste https-URL
        docs = json.loads(response.read()).get("docs") or []
    hit = lambda d: {"title": d.get("title") or "", "author": ", ".join(d.get("author_name") or [])}  # noqa: E731
    doc = next((d for d in docs if buecher.matches(hit(d), title, author)), None)
    if not doc:
        return 0, None, None, None
    cover = f"https://covers.openlibrary.org/b/id/{int(doc['cover_i'])}-L.jpg" if doc.get("cover_i") else None
    pop = int(doc.get("want_to_read_count") or 0) + int(doc.get("ratings_count") or 0)
    return pop, cover, doc.get("first_publish_year"), doc.get("key")


# ---------- Pool ----------


def key(text):
    """Vergleichsform: ohne Akzente, ß = ss („Keßler“ = „Kessler“, wie Google und DNB es mal so, mal so schreiben)."""
    return buecher.norm(buecher.fold(text or "").replace("ß", "ss"))


def surname(author):
    return key((author or "").split(",")[0].split()[-1]) if (author or "").strip() else ""


def keys_of(title, author, orig_title=None):
    return sorted({f"t:{key(t)}|{surname(author)}" for t in (title, orig_title) if t and key(t)})


def find(keys):
    """Werk zu einem der Schlüssel, sonst None."""
    for k in keys:
        ref = table.get_item(Key={"PK": "WKEY", "SK": k}).get("Item")
        if ref:
            work = table.get_item(Key={"PK": "WORK", "SK": ref["work"]}).get("Item")
            if work:
                return work
    return None


def save(work):
    table.put_item(Item={k: v for k, v in work.items() if v is not None})
    for k in work["keys"]:
        table.put_item(Item={"PK": "WKEY", "SK": k, "work": work["SK"]})


def from_edition(ed, alias=()):
    """Werk zu einer DNB-Ausgabe: vorhandenes aus dem Pool oder neu (noch ohne Google/Open Library).

    alias: weitere Schlüssel, unter denen Purl das Buch kennt (etwa „Flammengeküsst“ für „Fourth Wing – …“)."""
    keys = list(dict.fromkeys([f"isbn:{ed['isbn']}", *keys_of(ed["title"], ed["author"], ed["orig_title"]), *alias]))
    work = find(keys)
    if work:
        missing = [k for k in keys if k not in work["keys"]]
        if missing:  # neue Ausgabe oder Übersetzung desselben Werks
            work["keys"] = [*work["keys"], *missing]
        dated = bool(ed.get("release")) and not work.get("release") and work["SK"] == ed["isbn"]
        if dated:  # Werk aus der Zeit vor diesem Feld
            work["release"] = ed["release"]
        linked = bool(ed.get("blurb_url")) and not work.get("blurb_url") and work["SK"] == ed["isbn"]
        if linked:
            work["blurb_url"] = ed["blurb_url"]
        if missing or dated or linked:
            save(work)
        return work
    work = {"PK": "WORK", "SK": ed["isbn"], **{k: v for k, v in ed.items() if k != "orig_lang"}, "keys": keys}
    save(work)
    return work


def extras(work):
    """Nur Netz (läuft parallel): Cover, Klappentext (DNB, Reserve Google), Beliebtheit und Erstausgabe
    (Open Library). Gibt die neuen Felder zurück, speichern muss der Aufrufer."""
    out, failed = {}, []

    def attempt(label, fn):
        try:
            return fn()
        except Exception as e:
            print(f"{label} {work['SK']}: {e}")
            failed.append(label)
            return None

    pop = attempt("Open Library", lambda: openlibrary_pop(work.get("orig_title") or work["title"], work["author"]))
    ol_cover = None
    if pop:
        out["pop"], ol_cover, out["first_year"], out["ol_key"] = pop
    eds = attempt("DNB", lambda: editions(work["title"], work["author"])) or []
    if not any(e["isbn"] == work["isbn"] for e in eds):
        eds = [{**work, "year": work.get("year"), "pages": work.get("pages"), "blurb_url": work.get("blurb_url")}, *eds]
    out["blurb"] = attempt("DNB-Klappentext", lambda: best_blurb(eds))
    out["cover"] = attempt("DNB-Cover", lambda: best_cover(eds, work["isbn"]))
    if not out["cover"] and ol_cover:
        out["cover"] = attempt(
            "Open-Library-Cover", lambda: ol_cover if cover_width(ol_cover) >= MIN_COVER_PX else None
        )
    # Google nur für Lücken und den genauen Erscheinungstag bald erscheinender Bücher (Countdown)
    soon = (work.get("release") or "")[:7] >= buecher.today()[:7]
    if not out["cover"] or not out["blurb"] or soon:
        hits = attempt("Google", lambda: buecher.google(q=f"isbn:{work['isbn']}", maxResults=1))
        if hits:
            v = buecher.volume(hits[0])
            out["blurb"] = out["blurb"] or clean_blurb((hits[0].get("volumeInfo") or {}).get("description"))
            if not out["cover"] and v["cover"]:
                # fife=w600: Google liefert das Cover 600 px breit statt 128 (groß in der Empfehlungskarte)
                url = f"{v['cover']}&fife=w600"
                out["cover"] = attempt("Google-Cover", lambda: url if cover_width(url) >= MIN_COVER_PX else None)
            day = v["published"] or ""
            # Genauer Tag von Google, wenn er zum DNB-Monat passt
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) and day[:7] == (work.get("release") or day[:7]):
                out["release"] = day
    # Lücke wegen einer gestörten Quelle: nächstes Mal noch einmal versuchen, nicht für immer leer lassen
    if not failed or (out["cover"] and out["blurb"]):
        out["enriched"] = ENRICH_V
    return out


def cover_width(url):
    """Breite eines Bildes in Pixeln aus den ersten Bytes (JPEG, PNG, GIF), 0 wenn unbekannt."""
    with urllib.request.urlopen(url, timeout=6) as response:  # noqa: S310 - Adresse von Google, Open Library, DNB
        return image_width(response.read(65536))


def image_width(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big")
    if data[:4] == b"GIF8":
        return int.from_bytes(data[6:8], "little")
    i = 2  # JPEG: Segmente bis zum Bildkopf (SOF0–SOF15 außer DHT/JPG/DAC)
    while data[:2] == b"\xff\xd8" and i + 9 < len(data):
        if data[i] != 0xFF:
            return 0
        marker, size = data[i + 1], int.from_bytes(data[i + 2 : i + 4], "big")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[i + 7 : i + 9], "big")
        i += 2 + size
    return 0


def dnb_blurb(url):
    """Klappentext von der DNB-Seite (HTML von buchhandel.de) als Text mit Absätzen, None wenn leer."""
    with urllib.request.urlopen(url, timeout=6) as response:  # noqa: S310 - Adresse aus dem DNB-Datensatz
        page = response.read().decode()
    return blurb_text(page)


def blurb_text(page):
    body = re.split(r"Quelle/Source", page)[0]
    body = re.sub(r"<br\s*/?>|</p>", "\n", body)
    lines = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", line))).strip() for line in body.split("\n")]
    return "\n".join(line for line in lines if line)[:2000] or None


# Sätze über die Ausgabe statt über die Geschichte
EDITION_AD = re.compile(
    r"hörbuch|hörspiel|lesung\b|gelesen von|gelesen vom|interpretiert von|gesprochen von|\bsprecher|\bmp3|\bcds?\b"
    r"|download|audio|luxus|schmuckausgabe|sonderausgabe|jubiläums|geschenkbuch|farbschnitt|limitiert|prägung"
    r"|lesebändchen|schuber|ausstattung|\w*ausgabe\b|lizenz|unterricht|graphic novel|workbook|taschenbuch"
    r"|edition\b|€|motive f\w+ |ausmalen|farbillustrationen|zusatzmaterial"
    r"|zum verschenken|leinen\b|vorsatz|farbtafeln|großformat|\be-?books?\b|laufzeit",
    re.I,
)
# Werbezeilen, nur in kurzen Zeilen gelöscht: im Fließtext kann „Bestseller“ zur Handlung gehören
SLOGAN = re.compile(
    r"bestseller|best-seller|megaseller|millionenseller|weltbestseller|blockbuster|netflix|kinofilm|zum film|verfilm"
    r"|kino\b|leinwand|tv-serie|serienevent|booktok|sensation|erfolgsreihe|erfolgsroman|der neue (?:große )?roman"
    r"|platz 1|auftakt|teil der|band der|preisgekrönt|ausgezeichnet mit|buch des jahres|ereignis des jahres"
    r"|der (?:große |neue )*(?:\w+)?roman (?:von|vom|zu|zum)\b|für (?:alle )?(?:fans|leser)",
    re.I,
)
QUOTE_OPEN, QUOTE_CLOSE = '»„“"›«‚', '«“”"‹»‘'
# Pressestimme mit Quelle in der nächsten Zeile
QUOTE_BLOCK = re.compile(r"^\s*[»„\"][^«“”\"]{3,300}[«“”\"]\s*\n[^\n.!?]{2,50}$", re.M)
MIN_BLURB = 120  # kürzer ist nur noch ein Rest


def is_quote(line):
    """Pressestimme: »Unverschämt unterhaltsam!« DEUTSCHLANDFUNK KULTUR. Kein Zitat: „Was denkst du?“ Diese Frage …"""
    if line[:1] not in QUOTE_OPEN:
        return False
    end = max(line.rfind(c) for c in QUOTE_CLOSE)
    source = line[end + 1 :].strip(" .,-–—()")
    return end > 0 and bool(source) and len(source) <= 70 and not re.search(r"[.!?]\s", source)


def clean_blurb(text):
    """Nur die Handlung: ohne Pressestimmen, Werbezeilen und Sätze über die Ausgabe. None, wenn zu wenig bleibt."""
    text = html.unescape(re.sub(r"<br\s*/?>|</p>", "\n", text or ""))
    text = QUOTE_BLOCK.sub("", re.sub(r"<[^>]+>", " ", text))
    out = []
    for raw in text.split("\n"):
        line = re.sub(r"\s+", " ", raw).strip()
        if not line or is_quote(line) or (len(line) <= 160 and SLOGAN.search(line)):
            continue
        if EDITION_AD.search(line):
            # Satzende: nicht nach „J.“ oder „Dr.“
            parts = re.split(r"(?<=[^\W\d_]{3}[.!?])\s+(?=[»„\"A-ZÄÖÜ])", line)
            line = " ".join(p for p in parts if not EDITION_AD.search(p))
        if line:
            out.append(line)
    text = "\n".join(out)
    if len(text) > 2000:
        text = text[:2000].rsplit(" ", 1)[0] + " …"
    return text if len(text) >= MIN_BLURB else None


def full(title):
    """Ganzer Titel zum Vergleich: norm() kappt Untertitel, sonst teilten sich Bände einer Reihe einen Text."""
    return re.sub(r"\W+", "", buecher.fold(buecher.clean_title(title)).replace("ß", "ss").lower())


def editions(title, author):
    """Deutsche Ausgaben eines Buchs bei der DNB, passendste zuerst: gleicher Titel, dann mit Zusatz.
    Gedruckte vor Hörbüchern (die nur, wenn es sonst nichts gibt)."""
    words = re.findall(r"\w+", re.split(r"[:(\u2013]", title)[0])[:4]
    if not words:
        return []
    last = [f"per={(author or '').split(',')[0].split()[-1]}"] if (author or "").strip() else []
    cql = " and ".join([*(f"tit={w}" for w in words), *last, "spr=ger"])
    want = full(title)
    for books in (" and mat=books", ""):
        found = []
        for e in dnb(cql + books, waits=(3, None)):
            got = full(e["title"])
            fit = 0 if got == want else 1 if got.startswith(want) else 2 if want.startswith(got) else None
            if fit is not None and (not last or surname(e["author"]) == surname(author)):
                found.append((fit, e))
        if any(e["blurb_url"] for _, e in found):
            break
    # Gleicher Titel: neueste zuerst. Mit Zusatz (oft Bände einer Reihe): ältester, also erster Band zuerst
    found.sort(key=lambda x: (x[0], not x[1]["pages"], (x[1]["year"] or 0) * (-1 if x[0] == 0 else 1)))
    return [e for _, e in found]


def best_blurb(eds):
    """Klappentext der Ausgabe, deren Text am wenigsten von der Ausgabe selbst handelt. Tote Links überspringen."""
    best, broken = None, None
    for e in [e for e in eds if e.get("blurb_url")][:6]:
        try:
            raw = dnb_blurb(e["blurb_url"])
        except Exception as err:
            broken = err
            continue
        text = clean_blurb(raw)
        ads = len(EDITION_AD.findall(raw or ""))
        if text and (best is None or ads < best[0]):
            best = (ads, text)
        if best and best[0] == 0:
            break
    if best is None and broken:
        raise broken
    return best[1] if best else None


def best_cover(eds, isbn=None):
    """Erstes Verlagscover der DNB, das wirklich lädt, eigene Ausgabe zuerst."""
    order = sorted((e for e in eds if e.get("blurb_url") or e["isbn"] == isbn), key=lambda e: e["isbn"] != isbn)
    broken = None
    for e in order[:4]:
        try:
            url = buecher.dnb_cover(e["isbn"])
            if url and cover_width(url) >= MIN_COVER_PX:
                return url
        except urllib.error.HTTPError as err:
            if err.code != 404:  # 404: zu dieser Ausgabe gibt es keins
                broken = err
    if broken:
        raise broken
    return None


def publisher_blurb(title, author):
    return best_blurb(editions(title, author))


def publisher_cover(title, author):
    return best_cover(editions(title, author))


def google_blurb(book_id, title, author):
    """Text von Google Books: die eigene Ausgabe, sonst eine deutsche desselben Buchs."""
    surname = (author or "").split(",")[0]
    hits = []
    for v in buecher.google(q=f'intitle:"{title}" inauthor:"{surname}"', maxResults=20):
        info = v.get("volumeInfo") or {}
        text = clean_blurb(info.get("description"))
        if text and (v.get("id") == book_id or buecher.matches(buecher.volume(v), title, author)):
            hits.append((v.get("id") != book_id, info.get("language") != "de", len(hits), text))
    return min(hits)[3] if hits else None


def blurb_for(book_id, title, author):
    """Klappentext zu einem Buch: Verlag (DNB), sonst Google. Gefundenes merkt sich die Tabelle für alle."""
    # Voller Titel im Schlüssel: norm() kappt Untertitel, sonst teilten sich Bände einer Reihe einen Text
    key = {"PK": "BLURB", "SK": re.sub(r"\W+", "", f"{title}{author}".lower())[:500]}
    hit = table.get_item(Key=key).get("Item")
    if hit and hit.get("v") == BLURB_V:
        return hit["text"]
    text = None
    for source in (lambda: publisher_blurb(title, author), lambda: google_blurb(book_id, title, author)):
        try:
            text = source()
        except Exception as e:  # DNB oder Google weg: nächste Quelle, sonst eben kein Text
            print(f"Klappentext {title}: {e}")
        if text:
            table.put_item(Item={**key, "text": text, "v": BLURB_V})
            break
    return text


def pool():
    return query_all("WORK")


def prune(works, used):
    """Über MAX_WORKS: Werke mit der kleinsten Beliebtheit (zuletzt am längsten unbenutzt) samt Schlüsseln löschen."""
    extra = len(works) - MAX_WORKS
    if extra <= 0:
        return 0
    worst = sorted(works, key=lambda w: (w["SK"] in used, int(w.get("pop") or 0), w.get("used") or ""))[:extra]
    with table.batch_writer() as batch:
        for w in worst:
            batch.delete_item(Key={"PK": "WORK", "SK": w["SK"]})
            for k in w.get("keys", []):
                batch.delete_item(Key={"PK": "WKEY", "SK": k})
    return extra
