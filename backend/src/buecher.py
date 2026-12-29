"""Bücher: Lese ich gerade, Merkliste, Gelesen mit 1 bis 5 Sternen (0 = abgebrochen).

Titel, Autor, Cover und Erscheinungsdatum kommen von der DNB und Open Library (suche.py). Google Books ist nur
Reserve: das Tageslimit ist klein. Den Schlüssel GOOGLE_BOOKS_KEY setzt der Deploy aus dem GitHub-Secret.
"""

import base64
import html
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import boto3
from botocore.config import Config

from db import query_all, table

API = "https://www.googleapis.com/books/v1/volumes"
OPENLIBRARY = "https://openlibrary.org/search.json"
DNB = "https://services.dnb.de/sru/dnb"
STATUS = ("merk", "lese", "gelesen")
COVER_V = 3  # Version der Cover-Suche, ältere importierte Cover werden neu geprüft
GENRE_V = 4  # Version der Genre-Einordnung, ältere automatische laufen neu
PAGES_V = 2  # Version der Seiten-Suche, ältere automatische Seitenzahlen laufen neu
AUTHOR_V = 1  # Version der Autor:innen-Daten (Geschlecht, Land, Reihe) für die Lesetypen
WORK_V = 1  # Version der Werk-Suche bei Open Library (ol_key), gleiche Werke über Sprachen hinweg
GND = "https://services.dnb.de/sru/authorities"
# Feste Genre-Liste: jedes Buch hat genau eins (Dropdown im Buch-Menü, Lesetypen im Rückblick)
GENRE_LIST = (
    "Fantasy",
    "Romantasy",
    "Science-Fiction",
    "Dystopie",
    "Liebesroman",
    "Krimi & Thriller",
    "Horror",
    "Klassiker",
    "Gegenwartsroman",
    "Historischer Roman",
    "Western",
    "Graphic Novel",
    "Kinderbuch",
    "Jugendbuch",
    "Biografie & Memoir",
    "Sachbuch & Ratgeber",
)
# Rangfolge: Nische schlägt Mitte, Sammel-Genres nur als Backup (Davids Regel)
GENRE_MIDDLE = ("Klassiker", "Kinderbuch")
GENRE_FALLBACK = ("Gegenwartsroman", "Jugendbuch")
# Claude Haiku über Bedrock (EU), ältere Version als Ausweichmodell
MODELS = ("eu.anthropic.claude-haiku-5-5", "eu.anthropic.claude-haiku-4-5-20251001-v1:0")
# $ je Million Tokens rein/raus (EU-Profil), geprüft 27.12.
HAIKU_USD = {MODELS[0]: (0.11, 0.55), MODELS[1]: (1.1, 5.5)}
# Leseberater (Sonnet, ~70 Bücher) braucht länger als die 60 s Standard; nur ein Wiederholversuch, sonst Kosten doppelt
bedrock = boto3.client(
    "bedrock-runtime",
    region_name=os.environ.get("AWS_REGION", "eu-central-1"),
    config=Config(read_timeout=300, retries={"mode": "standard", "max_attempts": 2}),
)


def today():
    return datetime.now(ZoneInfo("Europe/Berlin")).date().isoformat()


def now():
    """Ortszeit minutengenau wie ein datetime-local-Feld, z. B. 2026-12-16T08:45 (für die Lesedauer)."""
    return datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%dT%H:%M")


def count_cost(usd):
    """Bedrock-Kosten zum Monat addieren (COST / JJJJ-MM), für Kostendeckel und Monitoring.
    Über den Client statt die Resource: Genres laufen gleichzeitig, nur er ist threadsicher."""
    if usd:
        table.meta.client.update_item(
            TableName=table.name,
            Key={"PK": "COST", "SK": today()[:7]},
            UpdateExpression="ADD usd :u",
            ExpressionAttributeValues={":u": Decimal(str(round(usd, 6)))},
        )


def haiku_cost(model, out):
    usage = out.get("usage") or {}
    usd_in, usd_out = HAIKU_USD[model]
    count_cost((usage.get("inputTokens", 0) * usd_in + usage.get("outputTokens", 0) * usd_out) / 1e6)


def moment(value):
    """Selbst eingetragener Zeitpunkt oder None, wenn er keiner ist."""
    try:
        return datetime.fromisoformat(value).strftime("%Y-%m-%dT%H:%M") if isinstance(value, str) else None
    except ValueError:
        return None


def google(**params):
    """Google-Books-Treffer, nur als Reserve. Fehler (meist Tageslimit, 429) gehen an den Aufrufer."""
    key = os.environ.get("GOOGLE_BOOKS_KEY", "").strip()
    query = urllib.parse.urlencode({"printType": "books", **params, **({"key": key} if key else {})})
    with urllib.request.urlopen(f"{API}?{query}", timeout=6) as response:  # noqa: S310 - feste https-URL
        return json.loads(response.read()).get("items") or []


OL_FIELDS = "key,title,author_name,cover_i,first_publish_year,number_of_pages_median,language,ratings_count"
OL_LANG = {"ger": "de", "eng": "en"}


def openlibrary_volumes(q, maxResults=10, startIndex=0):
    """Open-Library-Suche in Google-Form. Titel und Cover der deutschen Ausgabe, wenn es eine gibt.
    q: Freitext oder isbn:… , id = Open-Library-Werk (OL…W)."""
    isbn = re.fullmatch(r"isbn:(\S+)", q)
    params = {
        **({"isbn": isbn[1]} if isbn else {"q": q}),
        "lang": "de",
        "limit": maxResults,
        "offset": startIndex,
        "fields": f"{OL_FIELDS},editions,editions.title,editions.cover_i,editions.language",
    }
    url = f"{OPENLIBRARY}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": "Purl (privat)"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=6) as response:  # noqa: S310 - feste https-URL
        return [ol_volume(d) for d in json.loads(response.read()).get("docs") or []]


def ol_volume(d):
    ed = ((d.get("editions") or {}).get("docs") or [{}])[0]
    langs = ed.get("language") or d.get("language") or []
    cover_i = ed.get("cover_i") or d.get("cover_i")
    cover = f"https://covers.openlibrary.org/b/id/{int(cover_i)}-M.jpg" if cover_i else None
    info = {
        "title": re.sub(r"(\.\s*Roman)?\.?\s*$", "", ed.get("title") or d.get("title") or ""),  # „Shining. Roman.“
        "authors": d.get("author_name") or [],
        "publishedDate": str(d["first_publish_year"]) if d.get("first_publish_year") else None,
        "imageLinks": {"thumbnail": cover} if cover else {},
        "pageCount": d.get("number_of_pages_median"),
        "language": next((OL_LANG[x] for x in langs if x in OL_LANG), "en" if not langs else None),
        "ratingsCount": d.get("ratings_count") or 0,
    }
    return {"id": d["key"].rsplit("/", 1)[-1], "volumeInfo": info}


def shown(url):
    """Cover-Adresse für den Browser: DNB-Cover über die eigene Domain (CloudFront /opac/mvb/cover), denn die DNB
    zeigt Browsern eine Bot-Prüfung statt des Bildes (22.12.)."""
    return url.replace("https://portal.dnb.de/", "/", 1) if url else url


def dnb_cover_url(isbn):
    return f"https://portal.dnb.de/opac/mvb/cover?isbn={isbn}&size=l"


def dnb_cover(isbn):
    """Adresse des Verlagscovers bei der DNB (410 × 600 px), None wenn es keins gibt."""
    url = dnb_cover_url(isbn)
    with urllib.request.urlopen(url, timeout=6) as response:  # noqa: S310 - feste https-URL
        return url if response.headers.get_content_type() == "image/jpeg" else None


def norm(title):
    """Gleiche Bücher in verschiedenen Ausgaben erkennen: nur Buchstaben und Ziffern, ohne Untertitel."""
    # DNB schreibt mal „&“, mal „und“, Umlaute teils zerlegt
    title = unicodedata.normalize("NFC", title or "").replace("&", " und ")
    return re.sub(r"\W+", "", re.split(r"[:(\u2013]", title)[0].lower())


# Googles Kategorien (meist englisch) auf deutsche Genres, alles andere bleibt wie geliefert
GENRES = {
    "fiction": "Roman",
    "literary": "Roman",
    "general": None,
    "science fiction": "Science-Fiction",
    "fantasy": "Fantasy",
    "thrillers": "Thriller",
    "suspense": "Thriller",
    "mystery & detective": "Krimi",
    "crime": "Krimi",
    "romance": "Liebesroman",
    "contemporary": "Gegenwartsroman",
    "dystopian": "Dystopie",
    "horror": "Horror",
    "humor": "Humor",
    "biography & autobiography": "Biografie",
    "juvenile fiction": "Jugendbuch",
    "young adult fiction": "Jugendbuch",
    "family life": "Familie",
    "history": "Geschichte",
    "historical": "Historischer Roman",
    "psychology": "Psychologie",
    "self-help": "Ratgeber",
    "social science": "Sachbuch",
    "political science": "Politik",
}


def genre_of(categories):
    """Genaueste Stufe der ersten Kategorie, z. B. „Fiction / Science Fiction / General“ → Science-Fiction."""
    for c in categories or []:
        parts = [x.strip() for x in str(c).split("/") if x.strip()]
        for part in reversed(parts):
            name = GENRES.get(part.lower(), part)
            if name:
                return name[:40]
    return None


def blurb_of(text, limit=400):
    """Klappentext ohne HTML, auf Satzende oder limit Zeichen gekürzt."""
    plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()
    if len(plain) <= limit:
        return plain or None
    return plain[:limit].rsplit(" ", 1)[0] + " …"


def volume(v):
    info = v.get("volumeInfo") or {}
    links = info.get("imageLinks") or {}
    cover = links.get("thumbnail") or links.get("smallThumbnail")
    return {
        "googleId": v.get("id"),
        "title": info.get("title") or "?",
        "author": ", ".join(info.get("authors") or []),
        "published": info.get("publishedDate"),
        "cover": shown(cover.replace("http://", "https://").replace("&edge=curl", "")) if cover else None,
        "genre": genre_of(info.get("categories")),
        "pages": info.get("pageCount") or None,
        "blurb": blurb_of(info.get("description")),
        "votes": info.get("ratingsCount") or 0,
    }


def fold(text):
    """Ohne Akzente und Häkchen: „Saša Stanišić“ wird „Sasa Stanisic“."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


# Keine eigenen Werke: Sekundärliteratur, Hörbücher, Sammelboxen
JUNK = re.compile(
    r"interpretation|lektüreschlüssel|erläuterung|analyse|studien|forschung|unterricht|lesetagebuch"
    r"|hörbuch|audio|\bcd\b|mp3|band 1\s*[-–]|schuber|box ?set|sammelband|study guide"
    r"|inoffiziell|unofficial|\bsummary\b|kopiervorlage|sonderband|collection set",
    re.I,
)


def clean_title(title):
    """„Kammer des Schreckens (Schmuckausgabe) (Harry Potter 2)“ wird „Kammer des Schreckens“."""
    return re.sub(r"\s*\([^)]*\)", "", title).strip() or title


def matches(hit, title, author):
    """Gleiches Buch: Googles Titel beginnt mit unserem (Untertitel egal), Nachname des Autors kommt vor."""
    want, got = norm(title), norm(hit["title"])
    surname = norm((author or "").split(",")[0].split()[-1] if author else "")
    same_title = bool(want) and got.startswith(want)
    return same_title and surname in norm(hit["author"])


def lookup(title, author):
    """Cover einer passenden Ausgabe, sonst None (dann lieber Platzhalter als ein falsches Bild).
    Verlagscover der DNB, sonst Open Library, zuletzt Google."""
    import werke  # werke baut auf diesem Modul auf

    cover = werke.publisher_cover(title, author) or openlibrary(title, author)
    if cover:
        return {"cover": cover, "published": None}
    hits = [volume(v) for v in google(q=f'intitle:"{title}" inauthor:"{author}"', maxResults=20)]
    return next((h for h in hits if h["cover"] and matches(h, title, author)), None)


def openlibrary_docs(title, author, field):
    """Passende Open-Library-Treffer (ohne Schlüssel), die das Feld haben."""
    main = re.split(r"[:(\u2013]", title)[0].strip()
    query = urllib.parse.urlencode(
        {"title": main, "author": author, "limit": 10, "fields": f"title,author_name,{field}"}
    )
    request = urllib.request.Request(f"{OPENLIBRARY}?{query}", headers={"User-Agent": "Purl (privat)"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=6) as response:  # noqa: S310 - feste https-URL
        docs = json.loads(response.read()).get("docs") or []
    hit = lambda d: {"title": d.get("title") or "", "author": ", ".join(d.get("author_name") or [])}  # noqa: E731
    return [d for d in docs if d.get(field) and matches(hit(d), title, author)]


def openlibrary(title, author):
    """Ersatzquelle, wenn die DNB kein passendes Bild hat. Cover über covers.openlibrary.org."""
    docs = openlibrary_docs(title, author, "cover_i")
    return f"https://covers.openlibrary.org/b/id/{int(docs[0]['cover_i'])}-M.jpg" if docs else None


def dnb_records(title, author):
    """MARC-Datensätze der DNB zum Buch (alle Ausgaben), nur mit passendem Titel.

    Artikel stehen dort zwischen &#152; und &#156; (nicht sortieren), die fallen vor dem Vergleich weg.
    """
    words = re.findall(r"\w+", re.split(r"[:(\u2013]", title)[0])[:4]
    surname = (author or "").split(",")[0].split()[-1:] if author else []
    query = " and ".join([f"tit={w}" for w in words] + [f"per={n}" for n in surname])
    params = urllib.parse.urlencode(
        {
            "version": "1.1",
            "operation": "searchRetrieve",
            "recordSchema": "MARC21-xml",
            "maximumRecords": 20,
            "query": query,
        }
    )
    with urllib.request.urlopen(f"{DNB}?{params}", timeout=6) as response:  # noqa: S310 - feste https-URL
        xml = response.read().decode()
    out = []
    for record in re.findall(r"<record xmlns.*?</record>", xml, re.S):
        got = re.search(r'tag="245".*?code="a">([^<]*)', record, re.S)
        if got and norm(html.unescape(re.sub(r"&#15[26];", "", got.group(1)))).startswith(norm(title)):
            out.append(record)  # die Suche liefert auch fremde Titel
    return out


def dnb_hints(title, author):
    """Gattungen (MARC 655, Quelle gatbeg, etwa „Fantasy“) und Sachgruppen (082 sdnb, B = Belletristik) der DNB."""
    found = set()
    for record in dnb_records(title, author):
        for tag, mark in (("655", "gatbeg"), ("082", "sdnb")):
            for field in re.findall(rf'<datafield tag="{tag}"[^>]*>(.*?)</datafield>', record, re.S):
                if mark in field:
                    found.update(html.unescape(x) for x in re.findall(r'code="a">([^<]*)', field))
    return sorted(found)


def marc(record, tag, code):
    """Alle Unterfelder code eines MARC-Felds tag."""
    return [
        html.unescape(v)
        for field in re.findall(rf'<datafield tag="{tag}"[^>]*>(.*?)</datafield>', record, re.S)
        for v in re.findall(rf'code="{code}">([^<]*)', field)
    ]


def gnd_person(gnd_id):
    """Geschlecht (w/m) und Land (ISO, etwa US) aus dem GND-Personeneintrag der DNB."""
    params = urllib.parse.urlencode(
        {"version": "1.1", "operation": "searchRetrieve", "recordSchema": "MARC21-xml", "query": f"nid={gnd_id}"}
    )
    with urllib.request.urlopen(f"{GND}?{params}", timeout=6) as response:  # noqa: S310 - feste https-URL
        xml = response.read().decode()
    sex = {"1": "m", "2": "w"}.get(next(iter(marc(xml, "375", "a")), ""))
    country = next((c.split("-")[-1] for c in marc(xml, "043", "c") if re.fullmatch(r"X[A-D]-[A-Z]{2}", c)), None)
    return sex, country


def author_info(item):
    """Geschlecht und Land der (ersten) Autor:in aus der GND, Buchreihe per Claude mit den DNB-Reihen als Hinweis.

    Fehlt Geschlecht oder Land in der GND, schätzt Claude auch das.
    """
    records = dnb_records(item["title"], item.get("author") or "")
    gnd_id = next((v.split(")")[-1] for r in records for v in marc(r, "100", "0") if v.startswith("(DE-588)")), None)
    sex, country = gnd_person(gnd_id) if gnd_id else (None, None)
    series_hints = sorted({v for r in records for tag in ("490", "830") for v in marc(r, tag, "a")})
    prompt = (
        f"Buch: {item['title']} von {item.get('author') or 'unbekannt'}\n"
        f"Reihen laut Katalog (können auch Verlagsreihen wie „dtv“ sein): {'; '.join(series_hints) or 'keine'}\n\n"
        "Gehört das Buch zu einer erzählerischen Buchreihe (Fortsetzungen mit gleicher Welt oder Figuren)? "
        "Verlagsreihen zählen nicht. "
        'Antworte nur mit JSON: {"series": "Name der Reihe" oder null, "gender": "w", "m" oder null, '
        '"country": ISO-Ländercode der Autor:in wie "DE" oder null}'
    )
    answer = {}
    for model in MODELS:
        try:
            out = bedrock.converse(
                modelId=model,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig={"maxTokens": 300},
            )
            haiku_cost(model, out)
            text = "".join(c.get("text", "") for c in out["output"]["message"]["content"])
            found = re.search(r"\{.*\}", text, re.S)
            answer = json.loads(found.group(0)) if found else {}
            break
        except Exception as e:
            print(f"Bedrock {model}: {e}")
    if not isinstance(answer, dict):
        answer = {}
    pick = lambda v, ok: v if isinstance(v, str) and ok(v) else None  # noqa: E731
    return {
        "author_gender": sex or pick(answer.get("gender"), lambda v: v in ("w", "m")),
        "author_country": country or pick(answer.get("country"), lambda v: re.fullmatch(r"[A-Z]{2}", v)),
        "series": pick(answer.get("series"), lambda v: 0 < len(v) <= 120),
    }


def classify(title, author, hints):
    """Die drei passendsten Genres aus GENRE_LIST, Nische vor Mitte vor Sammel-Genre. Leer, wenn nichts passt."""
    prompt = (
        f"Buch: {title} von {author or 'unbekannt'}\nHinweise aus Katalogen: {'; '.join(hints) or 'keine'}\n\n"
        f"Nenne die drei passendsten Genres für das Buch aus dieser Liste: {', '.join(GENRE_LIST)}.\n"
        "Katalog-Hinweise können zu einem anderen Buch gehören, dein Wissen über das Buch geht vor. "
        "Dystopie: Geschichten über eine unterdrückende oder zerfallene künftige Gesellschaft "
        "(z. B. Der Report der Magd, Die Tribute von Panem); sie geht vor Science-Fiction und Jugendbuch. "
        "Graphic Novel: jedes Buch in Comic-Form, egal welches Thema (z. B. Maus). "
        "Kinderbuch: für Kinder bis etwa 12 Jahre. "
        "Wähle zuerst das spezifischste passende Genre. Jugendbuch und Gegenwartsroman sind Sammel-Genres "
        "und kommen nach allen spezifischeren, die passen. "
        "Antworte nur mit den drei Genres, eins pro Zeile, wahrscheinlichstes zuerst, "
        "genau wie in der Liste geschrieben."
    )
    for model in MODELS[:-1]:
        try:
            return ask(model, prompt)
        except Exception as e:
            print(f"Bedrock {model}: {e}")
    return ask(MODELS[-1], prompt)


def ask(model, prompt):
    out = bedrock.converse(
        modelId=model,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": 2000},
    )
    haiku_cost(model, out)
    text = "".join(c.get("text", "") for c in out["output"]["message"]["content"])
    named = sorted((text.find(g), g) for g in GENRE_LIST if g in text)  # Reihenfolge wie in der Antwort
    rank = lambda g: 2 if g in GENRE_FALLBACK else 1 if g in GENRE_MIDDLE else 0  # noqa: E731
    return sorted((g for _, g in named), key=rank)[:3]  # sorted ist stabil: innerhalb einer Stufe KI-Reihenfolge


def genre_for(item):
    """Top-3-Genres eines Buchs: Hinweise von DNB, früherem Google-Genre und alter Roman/Sachbuch-Wahl, dann Claude."""
    hints = dnb_hints(item["title"], item.get("author") or "")
    google_genre = item.get("genre") if item.get("genre_v") == 1 else None  # vor GENRE_V roh von Google
    if google_genre:
        hints.append(f"Google: {google_genre}")
    if item.get("kind_manual") or item["SK"].startswith("BOOK#judith-"):
        hints.append("Leserin/Leser hat es als " + ("Sachbuch" if item.get("sachbuch") else "Roman") + " markiert")
    return classify(item["title"], item.get("author") or "", hints)


def dnb_pages(title, author):
    """Seitenzahl laut DNB (MARC 300, „382 Seiten“): mittlere der gedruckten Ausgaben, sonst None.
    E-Books, Hörbücher und „circa“-Angaben zählen nicht; der Median übergeht Ausreißer wie Lektürehilfen.
    Bei gerader Anzahl die größere Mitte: zwei Ausgaben mit 50 und 207 Seiten sind meist Heft und Buch."""
    pages = []
    for record in dnb_records(title, author):
        field = re.search(r'<datafield tag="300"[^>]*>.*?code="a">([^<]*)', record, re.S)
        found = field and re.fullmatch(r"(?:[IVXLC]+, )?(\d+) (?:Seiten|S\.)", html.unescape(field.group(1)).strip())
        if found:
            pages.append(int(found.group(1)))
    return sorted(pages)[len(pages) // 2] if pages else None


def page_count(title, author):
    """Seitenzahl: DNB (deutsche Ausgaben, am verlässlichsten), sonst Open Library (oft englisch), sonst Google."""
    pages = dnb_pages(title, author)
    if pages:
        return pages
    docs = openlibrary_docs(title, author, "number_of_pages_median")
    if docs:
        return int(docs[0]["number_of_pages_median"])
    hits = map(volume, google(q=f'intitle:"{title}" inauthor:"{author}"', maxResults=10))
    return next((h["pages"] for h in hits if h["pages"] and matches(h, title, author)), None)


def first_year(title, author):
    """Jahr der Erstausgabe. Google kennt nur die Ausgabe (1984 als Neuauflage von 2021), Open Library das Werk."""
    years = [int(d["first_publish_year"]) for d in openlibrary_docs(title, author, "first_publish_year")]
    return min(years) if years else None


def work_key(title, author):
    """Open-Library-Werk (bündelt alle Ausgaben und Übersetzungen). Freie Suche, weil nur sie übersetzte Titel kennt:
    „Der Report der Magd Atwood“ findet „The Handmaid's Tale“."""
    main = re.split(r"[:(\u2013]", title)[0].strip()
    query = urllib.parse.urlencode({"q": f"{main} {author}", "limit": 5, "fields": "key,author_name"})
    request = urllib.request.Request(f"{OPENLIBRARY}?{query}", headers={"User-Agent": "Purl (privat)"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=6) as response:  # noqa: S310 - feste https-URL
        docs = json.loads(response.read()).get("docs") or []
    surname = norm(fold((author or "").split(",")[0].split()[-1] if (author or "").strip() else ""))
    return next(
        (d["key"] for d in docs if surname and surname in norm(fold(", ".join(d.get("author_name") or [])))), None
    )


# ---------- Speichern ----------


def key(user_id, book_id):
    return {"PK": f"USER#{user_id}", "SK": f"BOOK#{book_id}"}


def stars(item):
    """1 bis 5 Sterne, 0 = abgebrochen, None = nicht oder noch nicht neu bewertet.

    rating sind die alten 1 bis 3 Herzen (bis 28.12.2026): nur Anzeige „bisher“ beim Neu-Bewerten, außer 0.
    """
    if item.get("stars") is not None:
        return int(item["stars"])
    return 0 if item.get("rating") == 0 else None


def unrated(books):
    """Warten noch alte Bücher aufs Neu-Bewerten? So lange ruhen Rückblick und Empfehlungen (David, 29.12.2026)."""
    return any(b["status"] == "gelesen" and stars(b) is None for b in books)


def to_dto(item):
    return {
        "id": item["SK"].removeprefix("BOOK#"),
        "title": item["title"],
        "author": item.get("author") or "",
        "cover": shown(item.get("cover")),
        "published": item.get("published"),
        "status": item["status"],
        "rating": stars(item),
        "ratedAt": item.get("rated_at"),
        "oldHearts": int(item["rating"]) if stars(item) is None and item.get("rating") else None,
        "year": int(item["year"]) if item.get("year") is not None else None,
        "started": item.get("started"),
        "finished": item.get("finished"),
        "days": int(item["days"]) if item.get("days") else None,
        "added": item.get("added"),
        "out": bool(item.get("out")),  # gerade erschienen, Blase noch nicht angetippt
        "genre": item.get("genre") if item.get("genre") in GENRE_LIST else None,
        "genres": [g for g in item.get("genres", []) if g in GENRE_LIST],  # Top 3 laut KI, für die Genre-Knöpfe
        "firstYear": int(item["first_year"]) if item.get("first_year") else None,
        "crown": bool(item.get("crown")),
        "recIgnore": bool(item.get("rec_ignore")),
        "pages": int(item["pages"]) if item.get("pages") else None,
        "authorGender": item.get("author_gender"),
        "authorCountry": item.get("author_country"),
        "series": item.get("series"),
        # Frühere Lesungen, älteste zuerst, ohne eigene Bewertung (eine je Buch); die aktuelle steht oben
        "reads": [
            {
                "year": int(r["year"]) if r.get("year") is not None else None,
                "started": r.get("started"),
                "finished": r.get("finished"),
                "days": int(r["days"]) if r.get("days") else None,
                "crown": bool(r.get("crown")),
            }
            for r in item.get("reads", [])
        ],
    }


READ_FIELDS = ("year", "started", "finished", "days", "crown")


def again(item):
    """Noch mal lesen: die aktuelle Lesung wandert zu den früheren, eine neue beginnt jetzt.

    Die Bewertung bleibt am Buch (eine je Buch) und wird beim Abschluss korrigiert.
    """
    if item["status"] != "gelesen":
        raise ValueError("Nur gelesene Bücher kann man noch mal lesen")
    item.setdefault("reads", []).append({k: item[k] for k in READ_FIELDS if item.get(k) is not None})
    for k in (*READ_FIELDS, "rated_at", "year_unknown"):
        item.pop(k, None)
    item["status"] = "lese"
    item["started"] = now()


def stored_cover(url):
    """Cover-Adresse vom Gerät prüfen. DNB-Cover kommen über die eigene Domain und werden mit der echten Adresse
    gespeichert, None wenn es das Bild nicht gibt (dann sucht fill_covers ein anderes)."""
    found = re.fullmatch(r"/opac/mvb/cover\?isbn=(\w+)&size=l", url) if isinstance(url, str) else None
    if found:
        try:
            return dnb_cover(found[1])
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"DNB-Cover {found[1]}: {e}")
            return None
    return url if isinstance(url, str) and url.startswith("https://") else None


def add(user_id, body):
    book_id = str(body.get("googleId") or "")
    if not re.fullmatch(r"[\w-]{1,40}", book_id) or body.get("status") not in ("merk", "lese"):
        return None
    old = table.get_item(Key=key(user_id, book_id)).get("Item")
    if old and (old["status"] == "gelesen" or old.get("reads")):
        # Schon gelesen: nie überschreiben, sonst wären Sterne und Lesejahr weg
        if body["status"] == "lese":
            return update(user_id, book_id, {"again": True} if old["status"] == "gelesen" else {"status": "lese"})
        return to_dto(old)
    cover = stored_cover(body.get("cover"))
    item = {
        **key(user_id, book_id),
        "title": str(body.get("title") or "?")[:200],
        "author": str(body.get("author") or "")[:200],
        "published": str(body.get("published") or "")[:10] or None,
        "cover": cover,
        "genre": str(body["genre"])[:40] if body.get("genre") else None,
        "genre_v": 1,
        "status": body["status"],
        "started": now() if body["status"] == "lese" else None,
        "added": today(),
    }
    save(item)
    fill_releases([item])  # Countdown sofort, nicht erst beim nächsten Öffnen
    return to_dto(item)


def update(user_id, book_id, body):
    """Status wechseln (Merkliste, Lese ich gerade, Gelesen), bewerten, Cover oder Seitenzahl ändern."""
    item = table.get_item(Key=key(user_id, book_id)).get("Item")
    if item is None:
        return None
    if body.get("again"):
        again(item)
        table.put_item(Item=item)
        return to_dto(item)
    status = body.get("status", item["status"])
    rating = body.get("rating", stars(item))
    was = (item["status"], stars(item))
    # Alte Bücher ohne Sterne bleiben änderbar (Cover, Seiten …), auch bevor sie neu bewertet sind
    waiting = was == ("gelesen", None) and "rating" not in body
    if status not in STATUS or (status == "gelesen" and rating not in range(6) and not waiting):
        raise ValueError("status merk, lese oder gelesen, gelesen braucht rating 0 bis 5")
    item["status"] = status
    if cover := stored_cover(body.get("cover")):
        item["cover"] = cover
        item["cover_manual"] = True  # selbst gewählt, nie automatisch ersetzen
    elif "cover" in body and body["cover"] is None:
        item.pop("cover", None)
        item["cover_manual"] = True  # bewusst ohne Cover, nie automatisch ergänzen
    for field in ("started", "finished"):
        if moment(body.get(field)):
            item[field] = moment(body[field])
    if "pages" in body:
        pages = body["pages"]
        if not (isinstance(pages, int) and not isinstance(pages, bool) and 0 < pages < 10000):
            raise ValueError("pages: ganze Zahl von 1 bis 9999")
        item["pages"] = pages
        item["pages_manual"] = True  # selbst eingetragen, nie automatisch ersetzen
    if "genre" in body:
        if body["genre"] not in GENRE_LIST:
            raise ValueError("genre: eins aus der Genre-Liste")
        item["genre"] = body["genre"]
        item["genre_v"] = GENRE_V
        item["genre_manual"] = True  # selbst gewählt, nie automatisch ändern
    if "days" in body:
        # Nachtrag ohne Start/Ende: Lesedauer in ganzen Tagen, None löscht sie
        days = body["days"]
        if days is not None and not (isinstance(days, int) and not isinstance(days, bool) and 0 < days < 3650):
            raise ValueError("days: ganze Zahl von 1 bis 3649")
        if days is None:
            item.pop("days", None)
        else:
            item["days"] = days
    if "recIgnore" in body:  # zählt nicht zum Geschmack für Empfehlungen
        if body["recIgnore"]:
            item["rec_ignore"] = True
        else:
            item.pop("rec_ignore", None)
    if body.get("out") is False:  # Blase „erschienen“ angetippt; False statt weg, sonst käme sie morgen wieder
        item["out"] = False
    if "crown" in body:
        crown(user_id, item, bool(body["crown"]), body.get("year"))
    if status == "gelesen":
        if rating is not None:
            item["stars"] = rating
        # Neu bewertet (auch Abbruch oder geändert): die anderen sehen es am Chip
        if was != ("gelesen", rating):
            item["rated_at"] = now()
        if not item.get("finished") and item.get("started"):
            item["finished"] = now()
        # Lesejahr selbst gewählt (Nachtrag oder nachträglich geändert), 0 = unbekannt („früher“).
        # Sonst folgt es dem Ende; ein schon gelesenes Buch behält sein Jahr, bis sich das Ende ändert.
        late = body.get("year") if "crown" not in body else None
        if late == 0 and not isinstance(late, bool):
            item.pop("year", None)
            item["year_unknown"] = True
        elif isinstance(late, int) and not isinstance(late, bool) and 1900 < late <= int(today()[:4]):
            item["year"] = late
            item.pop("year_unknown", None)
        elif "finished" in body or was[0] != "gelesen" or not (item.get("year") or item.get("year_unknown")):
            item.pop("year_unknown", None)
            fallback = item.get("year") or int(today()[:4])
            item["year"] = int(item["finished"][:4]) if item.get("finished") else fallback
    else:
        if not item.get("reads"):  # noch mal lesen: die eine Bewertung bleibt bis zum Korrigieren
            item.pop("rating", None)
            item.pop("stars", None)
        item.pop("year", None)
        item.pop("year_unknown", None)
        item.pop("finished", None)
        item.pop("days", None)
        item.pop("crown", None)
        item.pop("rated_at", None)
    if status == "lese" and not item.get("started"):
        item["started"] = now()
    table.put_item(Item=item)
    return to_dto(item)


def lesungen(item):
    """Alle Lesungen eines Buchs: frühere, dann die aktuelle, falls gelesen."""
    return [*item.get("reads", []), *([item] if item.get("status") == "gelesen" else [])]


def crown(user_id, item, on, year=None):
    """Buch des Jahres: höchstens eins je Lesejahr, die Krone wandert vom alten zum neuen.

    year: Lesejahr, falls eine frühere Lesung die Krone bekommt (Rückblick eines alten Jahrs).
    """
    if not on:
        item.pop("crown", None)
        return
    year = int(year) if isinstance(year, int) else item.get("year")
    target = next((r for r in reversed(lesungen(item)) if r.get("year") == year), None)
    if year is None or target is None:
        raise ValueError("Nur gelesene Bücher bekommen die Krone")
    for other in query_all(f"USER#{user_id}"):
        if not other["SK"].startswith("BOOK#"):
            continue
        mine = other["SK"] == item["SK"]
        crowned = [r for r in lesungen(item if mine else other) if r.get("crown") and r.get("year") == year]
        for r in crowned:
            r.pop("crown")
        if crowned and not mine:
            table.put_item(Item=other)
    target["crown"] = True


def look(items, find, label, whole=False):
    """Für alle Bücher gleichzeitig nachschlagen (Titel, Autor). Fehler (etwa Google-Limit) fallen weg,
    die Bücher kommen beim nächsten Aufruf wieder dran. Geschrieben wird danach nacheinander,
    die DynamoDB-Resource ist nicht threadsicher. whole: find bekommt den ganzen Eintrag."""

    def one(i):
        try:
            return i, find(i) if whole else find(i["title"], i.get("author") or "")
        except Exception as e:
            print(f"{label} {i.get('SK') or i['title']}: {e}")  # Empfehlungs-Kandidaten haben kein SK
            return i, ERROR

    with ThreadPoolExecutor(max_workers=8) as pool:
        return [(i, hit) for i, hit in pool.map(one, items) if hit is not ERROR]


ERROR = object()


def save(item):
    table.put_item(Item={k: v for k, v in item.items() if v is not None})


def fill_genres(items):
    """Top-3-Genres einmal je Buch einordnen (neu mit GENRE_V); ein selbst gewähltes Genre bleibt stehen."""
    todo = [i for i in items if i.get("genre_v") != GENRE_V]
    # shortcut: höchstens 24 je Aufruf, damit die 29 s reichen; der Rest kommt beim nächsten Öffnen dran
    for i, genres in look(todo[:24], genre_for, "Genre", whole=True):
        i["genre_v"] = GENRE_V
        if genres:
            i["genres"] = genres
            if not i.get("genre_manual"):
                i["genre"] = genres[0]
        save(i)


def fill_first_years(items):
    """Erstausgabe-Jahr einmal je Buch bei Open Library nachschlagen (Zeitreise, Anzeige)."""
    for i, year in look([i for i in items if not i.get("first_v")], first_year, "Erstausgabe"):
        i["first_v"] = 1
        if year:
            i["first_year"] = year
        save(i)


def release_date(item):
    """Erscheinungstermin: Monat aus der DNB (JJJJ-MM). Den Tag kennt sie nicht, der kommt von Google."""
    import werke  # werke baut auf diesem Modul auf

    title, author = item["title"], item.get("author") or ""
    first = lambda r, tag, code: next(iter(marc(r, tag, code)), "")  # noqa: E731
    editions = [(first(r, "263", "a"), first(r, "264", "c")) for r in dnb_records(title, author)]
    # Ohne geplanten Monat ist eine Ausgabe schon da: dann zählt das Taschenbuch vom nächsten Jahr nicht
    out = [y[0] for plan, y in ((p, re.search(r"\d{4}", c)) for p, c in editions) if not plan and y]
    out = [y for y in out if y <= today()[:4]]
    month = min(out or filter(None, (werke.release_of(*e) for e in editions)), default=None)
    try:
        hits = [volume(v) for v in google(q=f'intitle:"{title}" inauthor:"{author}"', maxResults=20)]
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"Erscheinungstag {title}: {e}")  # Tageslimit: der Monat reicht, morgen neuer Versuch
        hits = []
    days = [h["published"] for h in hits if len(h["published"] or "") == 10 and matches(h, title, author)]
    return min((d for d in days if d.startswith(month or item.get("published") or "")), default=month)


def fill_releases(items):
    """Genauer Termin für noch nicht erschienene Bücher der Merkliste, je Buch einmal am Tag (Termine verschieben sich).
    Ganz ohne Datum nur ein einziges Mal."""
    now = today()

    def due(i):
        p, seen = i.get("published"), i.get("release_lookup")
        return i["status"] == "merk" and (p >= now[: len(p)] and seen != now if p else not seen)

    todo = [i for i in items if due(i)]
    for i, date in look(todo, release_date, "Erscheinungstermin", whole=True):
        i["release_lookup"] = now
        if date and not (i.get("published") or "").startswith(date):  # den Tag nicht gegen den Monat tauschen
            i["published"] = date
        save(i)


def fill_works(items, limit=24):
    """Open-Library-Werk einmal je Buch (neu mit WORK_V), damit Übersetzungen als gleiches Buch zählen.
    Höchstens limit je Aufruf, damit die 29 s der API reichen; der Nachtlauf holt den Rest (limit None)."""
    todo = [i for i in items if i.get("work_v") != WORK_V]
    for i, work in look(todo[:limit], work_key, "Werk"):
        i["work_v"] = WORK_V
        if work:
            i["ol_key"] = work
        save(i)


def fill_pages(items):
    """Seitenzahl für den Rückblick je gelesenem Buch nachschlagen (neu mit PAGES_V); selbst eingetragene bleiben."""
    for i, pages in look(
        [
            i
            for i in items
            if i.get("status") == "gelesen" and i.get("pages_v") != PAGES_V and not i.get("pages_manual")
        ],
        page_count,
        "Seiten",
    ):
        i["pages_v"] = PAGES_V
        if pages:
            i["pages"] = pages
        save(i)


def fill_authors(items):
    """Geschlecht, Land der Autor:in und Reihe einmal je gelesenem Buch (neu mit AUTHOR_V)."""
    todo = [i for i in items if i.get("status") == "gelesen" and i.get("author_v") != AUTHOR_V]
    # shortcut: höchstens 16 je Aufruf, damit die 29 s reichen; der Rest kommt beim nächsten Öffnen dran
    for i, info in look(todo[:16], author_info, "Autor:in", whole=True):
        i["author_v"] = AUTHOR_V
        i.update({k: v for k, v in info.items() if v})
        save(i)


def fill_covers(user_id, items):
    """Fehlende Cover (etwa nach dem Import) bei Google oder Open Library nachschlagen, je Buch einmal am Tag."""
    now = today()
    for i in items:
        # Importierte Cover aus älteren Suchen einmal neu prüfen, selbst gewählte bleiben
        if i["SK"].startswith("BOOK#sheet-") and i.get("cover_v") != COVER_V and not i.get("cover_manual"):
            i.pop("cover", None)
            i.pop("cover_lookup", None)
    missing = [i for i in items if not i.get("cover") and not i.get("cover_manual") and i.get("cover_lookup") != now]
    for i, hit in look(missing, lookup, "Cover"):
        i["cover_lookup"] = now
        i["cover_v"] = COVER_V
        if hit:
            i["cover"] = hit["cover"]
            i["published"] = i.get("published") or hit["published"]
        save(i)


def books_of(user_id):
    return [i for i in query_all(f"USER#{user_id}") if i["SK"].startswith("BOOK#")]


def list_books(user_id):
    books = books_of(user_id)
    fill_covers(user_id, books)
    fill_genres(books)
    fill_first_years(books)
    fill_releases(books)
    fill_works(books)
    fill_pages(books)
    fill_authors(books)
    return [to_dto(i) for i in books]


# ---------- Notizen und Zitate ----------
# Eigene Einträge statt Feld am Buch: so überschreibt kein Speichern des Buchs eine Notiz. Nur für die eigene Person.


# Kein JSON: Anführungszeichen im Buchtext würden es zerbrechen
QUOTE_PROMPT = (
    "Das Bild zeigt eine Buchseite oder einen Screenshot, daraus soll ein persönliches Zitat werden. "
    "Schreibe den Text wortgetreu ab, in der Sprache des Bilds. "
    "Ist eine Stelle markiert, unterstrichen oder ausgewählt, dann nur diese Stelle. "
    "Zeilenumbrüche und Trennstriche am Zeilenende auflösen, eine Leerzeile nur zwischen Absätzen. "
    "Kopfzeile, Seitenzahl, Uhrzeit und Bedienelemente gehören nicht zum Text. "
    "Antworte in der ersten Zeile nur mit SEITE: und der gedruckten Seitenzahl, oder SEITE: - wenn keine zu sehen ist. "
    "Ab der zweiten Zeile nur der Text, ohne Kommentar. Ohne lesbaren Text bleibt es bei der ersten Zeile."
)


def read_quote(answer):
    """Antwort auf QUOTE_PROMPT zerlegen. Ohne SEITE-Zeile ist es kein abgeschriebener Text."""
    m = re.match(r"\s*SEITE:[ \t]*(\S*)[^\n]*(.*)", answer, re.S)
    if not m:
        return {"text": "", "page": None}
    page = int(m[1]) if re.fullmatch(r"[1-9][0-9]{0,3}", m[1]) else None
    return {"text": m[2].strip(), "page": page}


def note_dto(item):
    book_id, note_id = item["SK"].removeprefix("NOTE#").split("#")
    page = item.get("page")
    return {
        "id": note_id,
        "bookId": book_id,
        "quote": bool(item.get("quote")),
        "text": item["text"],
        "page": int(page) if page else None,
        "added": item["added"],
    }


def notes(user_id, book_id=None):
    prefix = f"NOTE#{book_id}#" if book_id else "NOTE#"
    return [note_dto(i) for i in query_all(f"USER#{user_id}", prefix)]


def save_note(user_id, book_id, note_id, body):
    """Anlegen oder ändern (Id vom Gerät, so ist doppeltes Senden harmlos)."""
    text = str(body.get("text") or "").strip()
    page = body.get("page")
    if not text or len(text) > 4000:
        raise ValueError("text: 1 bis 4000 Zeichen")
    if page is not None and not (isinstance(page, int) and not isinstance(page, bool) and 0 < page < 10000):
        raise ValueError("page: ganze Zahl von 1 bis 9999")
    if "Item" not in table.get_item(Key=key(user_id, book_id)):
        return None
    note_key = {"PK": f"USER#{user_id}", "SK": f"NOTE#{book_id}#{note_id}"}
    old = table.get_item(Key=note_key).get("Item") or {}
    item = {
        **note_key,
        "quote": bool(body.get("quote")),
        "text": text,
        "page": page,
        "added": old.get("added") or today(),
    }
    save(item)
    return note_dto(item)


def delete_note(user_id, book_id, note_id):
    table.delete_item(Key={"PK": f"USER#{user_id}", "SK": f"NOTE#{book_id}#{note_id}"})


def delete_book(user_id, book_id):
    for note in notes(user_id, book_id):
        delete_note(user_id, book_id, note["id"])
    table.delete_item(Key=key(user_id, book_id))


# ---------- Jahresrückblick und Erscheinungstag ----------

COVER_HOSTS = ("https://books.google.com/", "https://covers.openlibrary.org/", "https://portal.dnb.de/")


def cover_data(url):
    """Cover als data-URL fürs Teilen-Bild. Google schickt keine CORS-Header, ohne Umweg bleibt das Bild leer."""
    if isinstance(url, str) and url.startswith("/opac/mvb/cover?"):  # DNB-Cover über die eigene Domain
        url = "https://portal.dnb.de" + url
    if not isinstance(url, str) or not url.startswith(COVER_HOSTS):
        return None
    with urllib.request.urlopen(url, timeout=6) as response:  # noqa: S310 - nur die beiden Cover-Hosts
        kind = response.headers.get_content_type()
        data = response.read(2_000_000)
    if not kind.startswith("image/"):
        return None
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"
