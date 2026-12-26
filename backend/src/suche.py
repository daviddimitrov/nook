"""Büchersuche: Deutsche Nationalbibliothek (deutsche Ausgaben) und Open Library (Beliebtheit, englische Bücher).

Google Books ist nur Reserve, wenn beide nichts liefern (26.12.: das Tageslimit war dauernd leer).
"""

import re
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import buecher
import werke

PER_PAGE = 40  # Open Library
EXACT_BONUS = 200  # Titel genau wie gesucht schlägt mittelbekannte Bücher, nicht aber Bestseller
SPLIT = re.compile(r"\s+[-\u2013\u2014|]\s+|[:(\u2013\u2014]")


def main(title):
    """Vergleichsform des Haupttitels: „Der Astronaut — Project Hail Mary“ = „Der Astronaut“."""
    return werke.key(SPLIT.split(buecher.clean_title(title))[0]) or werke.key(title)


# Vorschläge beim Tippen und die Ergebnisseite fragen dasselbe kurz hintereinander; Fehler merkt sich lru_cache nicht
@lru_cache(maxsize=256)
def openlibrary(text, page):
    return buecher.openlibrary_volumes(q=text, maxResults=PER_PAGE, startIndex=page * PER_PAGE)


@lru_cache(maxsize=256)
def dnb(cql, page):
    # Nicht auf eine gebremste DNB warten (der Nachtlauf tut das), sonst hängt die Suche
    return werke.dnb(cql, 100, start=page * 100 + 1, waits=(None,), merch=True)


def queries(words, by_author):
    """CQL: alle Wörter in Titel oder Autor:in (letztes Wort darf unfertig sein), dazu der genaue Titel."""
    base = "mat=books and (spr=ger or spr=eng)"
    if by_author:
        return [" and ".join(f"atr={w}" for w in words) + f" and {base}"]
    last = f"{words[-1]}*" if len(words[-1]) >= 4 else words[-1]
    free = " and ".join(f"(tit={w} or atr={w})" for w in [*words[:-1], last])
    return [f"{free} and {base}", f'tst="{" ".join(words)}" and {base}']


def search(q, editions=False, page=0):
    """Ein Treffer je Werk (Titel ohne Zusatz + Autor-Nachname), nur Deutsch und Englisch.

    Gezeigt wird die beste deutsche Ausgabe mit dem frühesten Jahr aller Ausgaben. Zuerst Bücher, die genau so heißen
    oder von einer Person mit dem Namen, dann Werke mit allen Suchwörtern, je nach Beliebtheit
    (Bewertungen, Zahl der Ausgaben).
    q: Freitext oder inauthor:"Name" (nur Werke dieser Person).
    editions=True: Ausgaben mit Cover einzeln (Cover tauschen im Buch-Menü).
    page: Blättern (leer = Ende).
    """
    by = re.fullmatch(r'inauthor:"(.+)"', q)
    text = by[1] if by else q
    words = re.findall(r"\w+", text)
    if not words:
        return []
    asks = [(openlibrary, text, page), *((dnb, cql, page) for cql in queries(words, by))]

    def ask(job):
        try:
            return job[0](*job[1:])
        except Exception as e:  # eine Quelle weg: mit den anderen weiter
            print(f"Suche {job[0].__name__} {job[1]}: {e}")
            return e

    with ThreadPoolExecutor(max_workers=len(asks)) as pool:
        volumes, *lists = pool.map(ask, asks)
    eds = list({e["isbn"]: e for found in lists if isinstance(found, list) for e in found}.values())
    volumes = volumes if isinstance(volumes, list) else []
    if not eds and not volumes and not page:
        volumes = buecher.google(q=q, maxResults=PER_PAGE)  # Reserve; ihr Fehler geht an den Aufrufer

    if editions:
        shown = [hit_of(e) for e in eds if e["blurb_url"]] + [
            v for v in map(buecher.volume, volumes) if v["cover"] and v["title"] != "?"
        ]
        return [public(h) for h in shown[:20]]
    return rank(group(eds, volumes), [werke.key(w) for w in words], bool(by))


def group(eds, volumes):
    """Ausgaben (DNB) und Treffer (Open Library, Google) desselben Werks zusammenlegen."""
    works, originals = {}, {}
    for e in eds:
        surname = werke.surname(e["author"])
        work = works.setdefault((main(e["title"]), surname), {"eds": [], "vols": []})
        work["eds"].append(e)
        if e["orig_title"]:
            originals.setdefault((main(e["orig_title"]), surname), work)
    for v in volumes:
        info = v.get("volumeInfo") or {}
        hit = {**buecher.volume(v), "lang": info.get("language")}
        full = f"{hit['title']} {info.get('subtitle') or ''}"
        if hit["title"] == "?" or not hit["author"] or hit["lang"] not in ("de", "en") or buecher.JUNK.search(full):
            continue
        k = (main(hit["title"]), werke.surname(hit["author"]))
        work = works.get(k) or originals.get(k) or works.setdefault(k, {"eds": [], "vols": []})
        work["vols"].append(hit)
    return list(works.values())


def rank(works, words, by_author):
    whole = "".join(words)
    names = {werke.key(x["author"]) for w in works for x in (*w["eds"], *w["vols"])}
    out = []
    for w in works:
        eds, vols = w["eds"], w["vols"]
        # Beste Ausgabe: mit Verlagsdaten (dann gibt es auch ein Cover), gedruckt, ohne Zusätze im Titel, neueste
        # Deutlich dünner als die anderen (Hörbuch-Beiheft, Comic, Schulheft): nicht das eigentliche Buch
        pages = sorted(e["pages"] for e in eds if e["pages"])
        thick = pages[len(pages) // 2] * 0.7 if pages else 0
        ed = min(
            eds,
            key=lambda e: (
                not e["blurb_url"],
                (e["pages"] or 0) < thick or not e["pages"],
                len(e["title"]),
                -(e["year"] or 0),
            ),
            default=None,
        )
        hit = hit_of(ed) if ed else vols[0]
        if ed and vols:  # was der DNB fehlt, kommt von Open Library
            hit = {**hit, **{k: vols[0][k] for k in ("cover", "pages") if not hit[k]}}
        years = [y[:4] for x in (*vols, *map(hit_of, eds)) if (y := x["published"]) and y[:4].isdigit()]
        author = werke.key(hit["author"])
        hay = author + "".join(
            werke.key(f"{SPLIT.sub('', e['title'])}{SPLIT.sub('', e['orig_title'] or '')}") for e in eds
        )
        hay += "".join(werke.key(SPLIT.sub("", v["title"])) for v in vols)
        surname = werke.surname(hit["author"])
        person = surname in words and all(x in author for x in words)
        if by_author and not person:
            continue
        titles = {main(x["title"]) for x in (*eds, *vols)}
        # „J. K. Rowling“ meint die Person, nicht die Biografie mit diesem Titel
        exact = (whole in titles and whole not in names) or any(
            whole in (t + author, author + t, t + surname, surname + t) for t in titles
        )
        score = sum(v["votes"] for v in vols) + 5 * len(eds) + EXACT_BONUS * exact
        merch = werke.MERCH.search(hit["title"]) or not (vols or hit["pages"])  # Socken, Kalender, Sammelbände
        named = (person or exact) and not merch
        order = (not named, not all(x in hay for x in words), bool(merch), -score)
        title = buecher.clean_title(hit["title"])
        out.append((order, {**public(hit), "title": title, "published": min(years) if years else None}))
    return [hit for _, hit in sorted(out, key=lambda x: x[0])]


def hit_of(ed):
    """DNB-Ausgabe als Suchtreffer. Verlagsdaten und Verlagscover kommen aus derselben Lieferung an die DNB:
    ohne Klappentext-Link gibt es fast nie ein Cover."""
    return {
        "googleId": ed["isbn"],
        "title": ed["title"],
        "author": ed["author"],
        "published": str(ed["year"]) if ed["year"] else None,
        "cover": buecher.shown(buecher.dnb_cover_url(ed["isbn"])) if ed["blurb_url"] else None,
        "genre": None,
        "pages": ed["pages"],
        "blurb": None,
        "votes": 0,
    }


def public(hit):
    return {k: v for k, v in hit.items() if k not in ("votes", "lang")}


def by_isbn(code):
    """Strichcode-Scan: ein Treffer über die ISBN, sonst []."""
    isbn = re.sub(r"[\s-]", "", code or "")
    if not re.fullmatch(r"\d{9}[\dXx]|\d{13}", isbn):
        return []
    for source in (
        lambda: [hit_of(e) for e in dnb(f"num={isbn}", 0)],
        lambda: [buecher.volume(v) for v in buecher.openlibrary_volumes(q=f"isbn:{isbn}", maxResults=1)],
    ):
        try:
            hits = source()
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"ISBN {isbn}: {e}")
            continue
        if hits:
            return [public(hits[0])]
    return [public(buecher.volume(v)) for v in buecher.google(q=f"isbn:{isbn}", maxResults=5)[:1]]
