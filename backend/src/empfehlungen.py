"""Empfehlungen: je Person bis zu 50 Bücher (Konzept „Empfehlungssystem“, 21.12.).

Ablauf je Person (nachts, siehe nightly), alles oder nichts („KI als Leseberater“, Davids Entscheidung 21.12.):
1. Eigene Bücher den Werken im Pool zuordnen (werke.py): schließt andere Ausgaben und Übersetzungen aus.
2. Freundes-Lieblinge (4 und 5 Sterne) und DNB-Neuheiten der Lieblingsgenres (mit Verlags-Klappentext) sammeln.
3. Ein Aufruf an Sonnet: alle Bewertungen (auch abgebrochen), Merkliste, Abgelehntes, Freundes-Lieblinge,
   Neuheiten -> PICKS Bücher mit persönlichem Grund und Passung 1–5.
4. Purl prüft jeden Vorschlag: DNB-Ausgabe mit ISBN, Cover, Klappentext, nicht schon bekannt, nicht später als
   3 Monate. Beste SIZE in EINEM Eintrag schreiben (atomar). Externe Abfragen gegen ein Budget je Lauf.

Datenmodell (PK USER#<sub>):
- REC_LIST: items (Liste der Empfehlungen, beste zuerst), at
- REC_META: done_at (letzte erfolgreiche Berechnung), v (Verfahren, REC_V),
  stats (letzter Lauf), error
- REC_NO#<id>: title, author (nach links gewischt, kommt nie wieder)
- PK COST / SK <JJJJ-MM>: usd (Bedrock-Kosten im Monat, Deckel MAX_USD)
"""

import contextlib
import json
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal

import boto3

import buecher
import freunde
import werke
from db import query_all, table

SIZE = 50
MIN_RESULTS = 30  # Davids Wunsch: mindestens 30 auswählbare Bücher, sonst zweite Runde beim Leseberater
ROUNDS = 2
PICKS = 100  # so viele schlägt der Leseberater vor; nach den Prüfungen bleiben bis zu SIZE
NEWS_MAX = 150  # so viele Neuheiten bekommt der Leseberater zur Auswahl
EVERY_DAYS = 30
REC_V = 3  # Verfahren der Liste; ältere rechnet der nächste Nachtlauf neu (3: alle in der Nacht 22.12.)
RECENT_DAYS = 730  # Bewertungen der letzten 24 Monate zählen voll
# Externe Abfragen (DNB, Google, Open Library) je Lauf. Früher je Monat: nach mehreren Läufen war es leer und die
# Liste hatte nur noch 2 bis 3 Bücher (26.12.)
API_BUDGET = 2500
TESTERS = {"moonboy"}  # Davids Testkonto: kommt nachts zuerst dran
ATTEMPTS = 2
MAX_USD = 10.0  # je Monat (David, 26.12.; vorher 5 $, im Dezember durch Einmal-Läufe verbraucht)
# Leseberater (Davids Entscheidung 21.12.): Bedrock-ID, $ je Million Tokens rein/raus; das erste erreichbare gewinnt.
# Sonnet 5.5 war am 21.12. für Davids Konto gesperrt (403), daher Ausweich bis Haiku 5.5.
# shortcut: Preise außer Sonnet 5.5 = Anthropic-Preis + 10 % (wie dort im Bedrock-Katalog Frankfurt), nachprüfen
ADVISORS = (
    ("eu.anthropic.claude-sonnet-5-5", 2.2, 11.0),  # Preis laut Bedrock-Katalog Frankfurt, 21.12.
    ("eu.anthropic.claude-sonnet-5", 2.2, 11.0),
    ("eu.anthropic.claude-sonnet-4-6", 3.3, 16.5),
    ("eu.anthropic.claude-sonnet-4-5-20250929-v1:0", 3.3, 16.5),
    ("eu.anthropic.claude-haiku-5-5", 0.11, 0.55),
)
REASONS = {
    "reihe": "Die Reihe geht weiter",
    "freunde": "Bei deinen Freunden beliebt",
    "neu": "Neu erschienen",
    "ki": "Passt zu deinem Geschmack",
    "beliebt": "Gerade beliebt",
}
# Große Verlage: Neuheiten ohne Selbstverlag-Flut (Übersetzungen kommen über spo immer rein)
PUBLISHERS = (
    "Heyne", "dtv", "Piper", "Fischer", "Droemer", "Knaur", "Klett-Cotta", "Lyx", "Penhaligon", "Blanvalet",
    "Goldmann", "Rowohlt", "Kiepenheuer", "Hanser", "Diogenes", "Ullstein", "Suhrkamp", "Kampa", "Carlsen",
    "Loewe", "Arena", "Ravensburger", "Oetinger", "Bastei", "Aufbau", "btb", "Insel", "DuMont", "Luchterhand",
    "Penguin", "cbj", "cbt", "Thienemann", "Dragonfly", "Forever", "Moon Notes", "Kein & Aber", "Eichborn",
)  # fmt: skip

stats = {}
lambda_client = boto3.client("lambda")


class OutOfBudget(Exception):
    """Budget für externe Abfragen erreicht: mit dem weiterrechnen, was schon da ist."""


def day(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def weight(item, today):
    """Bewertungen der letzten 24 Monate zählen voll, ältere wenig."""
    when = day(item.get("finished") or "") or (date(int(item["year"]), 12, 31) if item.get("year") else None)
    return 1.0 if when and (today - when).days <= RECENT_DAYS else 0.3


def rated(items):
    return [i for i in items if i["SK"].startswith("BOOK#") and buecher.stars(i) is not None]


def taste(items):
    """Bewertete Bücher, die zum Geschmack zählen (ohne „Für Empfehlungen ignorieren“, Davids Wunsch 21.12.)."""
    return [b for b in rated(items) if not b.get("rec_ignore")]


def agreement(mine, theirs):
    """0 bis 1: wie ähnlich ein Freund gemeinsame Bücher bewertet (ohne gemeinsame: 0,5)."""
    pairs = freunde.common(mine, theirs)
    if not pairs:
        return 0.5
    return sum(1 - abs(buecher.stars(m) - buecher.stars(t)) / 5 for m, t in pairs) / len(pairs)


surname = werke.surname


def is_new(year, today):
    """Neuheit: dieses Jahr erschienen, im ersten Halbjahr auch letztes Jahr (die DNB kennt meist nur das Jahr)."""
    return bool(year) and today.year - (1 if today.month <= 6 else 0) <= int(year) <= today.year


def fresh(work, today):
    """Neu erschienen und kein Nachdruck: die Erstausgabe (Open Library) ist höchstens ein Jahr älter."""
    first = work.get("first_year")
    return is_new(work.get("year"), today) and (not first or int(first) >= today.year - 1)


def weeks(today, back=13, series="A"):
    """CQL für die Wochenlisten der Deutschen Nationalbibliografie der letzten 3 Monate.
    Reihe A: erschienen, Reihe N: angekündigt (erscheint bald)."""
    out = []
    for k in range(back):
        year, week, _ = (today - timedelta(weeks=k)).isocalendar()
        out.append(f"wvn={year % 100:02d},{series}{week:02d}")
    return " or ".join(out)


SOON_DAYS = 92  # „bald“: erscheint in den nächsten 3 Monaten; später Erscheinendes wird nicht empfohlen
NEW_DAYS = 28  # „brandneu“: höchstens 4 Wochen alt, danach bis 3 Monate „neu“


def release_day(release):
    """Erscheinungstag aus „2027-01-15“ oder „2027-01“ (dann der Monatserste), sonst None."""
    try:
        return date.fromisoformat(release if len(release) == 10 else f"{release}-01")
    except (TypeError, ValueError):
        return None


def status(release, today):
    """„bald“, „brandneu“, „neu“ oder None, dazu die Tage bis zum Erscheinen (negativ: seit)."""
    d = release_day(release)
    if not d:
        return None, None
    days = (d - today).days
    if 0 < days <= SOON_DAYS:
        return "bald", days
    if -NEW_DAYS <= days <= 0:
        return "brandneu", days
    if -SOON_DAYS <= days < 0:
        return "neu", days
    return None, days


# ---------- Claude ----------


def spent(month):
    return float((table.get_item(Key={"PK": "COST", "SK": month}).get("Item") or {}).get("usd", 0))


def converse(prompt, image=None, max_tokens=150):
    """Haiku über Bedrock (läuft auch parallel), Kosten mitzählen. None bei Fehler."""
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
        buecher.haiku_cost(model, out)
        return "".join(c.get("text", "") for c in out["output"]["message"]["content"])
    return None


def book_cost(tokens_in, tokens_out, usd_in, usd_out):
    usd = round(tokens_in * usd_in + tokens_out * usd_out, 6)
    stats["tokens_in"] = stats.get("tokens_in", 0) + tokens_in
    stats["tokens_out"] = stats.get("tokens_out", 0) + tokens_out
    stats["usd"] = round(stats.get("usd", 0) + usd, 6)
    buecher.count_cost(usd)


def claude(prompt, month, image=None, max_tokens=150):
    """Haiku über Bedrock, Kosten mitzählen. image: ein JPEG oder eine Liste davon.

    None, wenn der Monatsdeckel erreicht ist oder alles scheitert.
    """
    if spent(month) >= MAX_USD:
        return None
    return converse(prompt, image, max_tokens)


def parallel(fn, items, workers=8):
    """Netz-Arbeit gleichzeitig; geschrieben wird danach nacheinander (die DynamoDB-Resource ist nicht threadsicher)."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(fn, items))


def json_part(text, opener):
    """Erstes JSON-Array aus Claudes Antwort, sonst []."""
    m = re.search(r"\[.*\]", text or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else []
    except ValueError:
        return []
    return [d for d in data if isinstance(d, opener)] if isinstance(data, list) else []


# ---------- Externe Abfragen mit Budget ----------


def fetch(fn, *args):
    """Eine externe Abfrage, gezählt gegen das Budget des Laufs."""
    if stats["api"] >= stats["budget"]:
        raise OutOfBudget
    stats["api"] += 1
    return fn(*args)


def resolve(title, author, book_id=None):
    """Werk zu einem Buch aus Purl: aus dem Pool, sonst über Titel und Autor:in oder die ISBN des Google-Bands
    bei der DNB. None, wenn die DNB keine passende Ausgabe mit ISBN hat. Der Purl-Titel wird Schlüssel des Werks,
    damit das nächste Mal der Pool reicht."""
    keys = werke.keys_of(title, author)
    work = werke.find(keys)
    if work:
        return work
    want, words = buecher.norm(title), re.findall(r"\w+", title)[:4]
    if want and words and surname(author):
        eds = fetch(werke.dnb, f"tit={' and tit='.join(words)} and per={author.split(',')[0].split()[-1]}", 20)
        fits = [e for e in eds if buecher.norm(e["title"]).startswith(want) and surname(e["author"]) == surname(author)]
        if fits:  # gedruckte Ausgabe mit Verlagsdaten vor E-Book und Hörbuch
            return werke.from_edition(min(fits, key=lambda e: (not e["blurb_url"], not e["pages"])), keys)
    isbn = fetch(werke.google_isbn, book_id) if book_id and re.fullmatch(r"[\w-]{12}", book_id) else None
    ed = next(iter(fetch(werke.dnb, f"num={isbn}", 1)), None) if isbn else None
    return werke.from_edition(ed, keys) if ed else None


def enrich_all(works):
    """Cover, Klappentext, Beliebtheit für noch nicht angereicherte Werke, so weit das Budget reicht."""
    todo = [w for w in works if w.get("enriched") != werke.ENRICH_V][: max(stats["budget"] - stats["api"], 0) // 3]
    stats["api"] += 3 * len(todo)  # Google, Open Library, DNB
    # 3 gleichzeitig: Open Library trennt bei mehr die Verbindung
    for work, extra in zip(todo, parallel(werke.extras, todo, 3), strict=True):
        work.update(extra)
        werke.save(work)


# ---------- Berechnung ----------


def friend_books(sub, mine, today):
    """(Titel, Autor:in, Google-ID, Punkte, [(Name, Sterne)]) der Bücher, die Freunde mit 4 oder 5 Sternen
    bewertet haben, beste 60."""
    scores, who = {}, defaultdict(list)
    for other, name in freunde.friend_ids(sub):
        avatar = freunde.avatar_of(other)
        theirs = query_all(f"USER#{other}", "BOOK#")
        agree = agreement(mine, theirs)
        for t in rated(theirs):
            if buecher.stars(t) >= freunde.LOVED:
                k = (buecher.norm(t["title"]), surname(t.get("author")))
                old = scores.get(k, (0, t))
                scores[k] = (old[0] + (buecher.stars(t) - 1) * agree * weight(t, today), old[1])
                who[k].append((name, buecher.stars(t), avatar))
    best = sorted(scores.items(), key=lambda s: -s[1][0])[:60]
    return [(t["title"], t.get("author") or "", t["SK"].removeprefix("BOOK#"), p, who[k]) for k, (p, t) in best]


def main_title(title):
    """Titel ohne Untertitel, Band und Zusätze: „Der Herr der Ringe. Bd. 1 - Die Gefährten“ = „Der Herr der Ringe“."""
    return werke.key(re.split(r"[:(\u2013]| - |\.\s*(?:Bd|Band)\b", title or "")[0])


def excluded(work, own, nope_ids):
    """Schon bekannt: gleiches Werk im Pool, gleiches Open-Library-Werk oder gleicher Haupttitel derselben Person."""
    keys = {*werke.keys_of(work["title"], work["author"], work.get("orig_title")), *work.get("keys", [])}
    titles = {(main_title(t), surname(work["author"])) for t in (work["title"], work.get("orig_title")) if t}
    return (
        bool(keys & own["keys"])
        or bool(titles & own["titles"])
        or work["SK"] in nope_ids
        or work.get("googleId") in nope_ids
        or (bool(work.get("ol_key")) and work["ol_key"] in own["ol"])
    )


def news(genres, today):
    """DNB-Neuheiten der letzten 3 Monate und bald Erscheinendes (≤ 3 Monate) der Lieblingsgenres, höchstens
    NEWS_MAX. Gibt (Ausgaben, ISBN -> Verlags-Klappentext) zurück."""
    vlg = " or ".join(f'vlg="{p}"' for p in PUBLISHERS)
    found = {}
    for g in genres:
        if g not in werke.DNB_GENRES:
            continue
        q = f'fsw="{werke.DNB_GENRES[g]}" and ({{}}) and mat=books and spr=ger and (spo=eng or {vlg})'
        for ed in fetch(werke.dnb, q.format(weeks(today)), 100):
            found.setdefault(ed["isbn"], ed)
        for ed in fetch(werke.dnb, q.format(weeks(today, 12, "N")), 100):
            if status(ed["release"], today)[0] == "bald":
                found.setdefault(ed["isbn"], ed)
    eds = list(found.values())[:NEWS_MAX]
    linked = [e for e in eds if e.get("blurb_url")][: max(stats["budget"] - stats["api"], 0)]
    stats["api"] += len(linked)

    def blurb(ed):
        try:
            return werke.dnb_blurb(ed["blurb_url"])
        except Exception as e:  # ohne Klappentext entscheidet der Berater nach Titel und Verlag
            print(f"DNB-Klappentext {ed['isbn']}: {e}")
            return None

    return eds, dict(zip((e["isbn"] for e in linked), parallel(blurb, linked), strict=True))


def line(title, author):
    return f"- {title} – {author or '?'}"


def dna(mine):
    """Lese-DNA in Worten (wie im Profil, aus gelesenen Büchern mit Bewertung), Zeilen für den Leseberater."""
    done = [b for b in taste(mine) if buecher.stars(b) > 0]
    share = lambda xs: f"{round(100 * sum(xs) / len(xs))} %" if xs else None  # noqa: E731
    mean = lambda xs: round(sum(xs) / len(xs)) if xs else None  # noqa: E731
    genres = defaultdict(int)
    for b in done:
        if b.get("genre"):
            genres[b["genre"]] += 1
    facts = {
        "Lieblingsgenres": ", ".join(f"{g} ({n})" for g, n in sorted(genres.items(), key=lambda g: -g[1])[:5]),
        "Seiten im Schnitt": mean([int(b["pages"]) for b in done if b.get("pages")]),
        "Erstausgabe im Schnitt": mean([int(b["first_year"]) for b in done if b.get("first_year")]),
        "Anteil Autorinnen": share([b["author_gender"] == "w" for b in done if b.get("author_gender")]),
        "Anteil nicht aus Deutschland": share([b["author_country"] != "DE" for b in done if b.get("author_country")]),
        "Anteil Reihen": share([bool(b.get("series")) for b in done]),
        "Sterne im Schnitt (1 bis 5)": round(sum(buecher.stars(b) for b in done) / len(done), 1) if done else None,
    }
    return [f"- {k}: {v}" for k, v in facts.items() if v]


def advise(mine, nope, friends, eds, blurbs, today, tried=(), prefs=None):
    """Ein Aufruf an den Leseberater (Sonnet). Liste von {titel, autor, grund, passt, neu}, beste zuerst.
    RuntimeError mit Grund (Kostendeckel, kein Modell erreichbar), steht dann im Monitoring."""
    month = today.isoformat()[:7]
    if spent(month) >= MAX_USD:
        raise RuntimeError(f"Kostendeckel {MAX_USD} $ im Monat erreicht ({spent(month):.2f} $)")
    ratings = [
        f"{line(b['title'], b.get('author'))}: {'★' * buecher.stars(b) or 'abgebrochen'}"
        for b in sorted(taste(mine), key=lambda b: b.get("finished") or "", reverse=True)
    ]
    ignored = [line(b["title"], b.get("author")) for b in rated(mine) if b.get("rec_ignore")]
    prefs = prefs or {}
    love = [g for g, v in prefs.items() if v == "love"]
    never = [g for g, v in prefs.items() if v == "no"]
    shelf = [line(b["title"], b.get("author")) for b in mine if buecher.stars(b) is None]
    loved = [f"{line(t, a)} ({', '.join(f'{gross(n)} {"★" * s}' for n, s, _ in who)})" for t, a, _, _, who in friends]
    fresh_ = [
        f"[N{n}] {e['title']} – {e['author']} ({e.get('publisher') or '?'}, "
        f"{'erscheint ' if status(e.get('release'), today)[0] == 'bald' else ''}"
        f"{e.get('release') or e.get('year') or '?'})"
        f": {(blurbs.get(e['isbn']) or '').replace(chr(10), ' ')[:300]}"
        for n, e in enumerate(eds)
    ]
    again = "\nSchon vorgeschlagen, aber nicht lieferbar oder schon bekannt (nicht wiederholen):\n" if tried else ""
    again += "".join(f"{t}\n" for t in tried)
    prompt = f"""Du bist eine ehrliche, sehr belesene Buchhändlerin. Empfiehl dieser Person {PICKS} Bücher, \
die sie mit hoher Wahrscheinlichkeit lieben wird. Qualität vor Genre: \
Nicht jedes Buch aus einem Genre, das sie mag, passt. \
Suche Bücher mit der Qualität, dem Ton und der Art ihrer Lieblinge (★★★★★). \
Achte genauso auf das, was sie abgebrochen \
oder nur mit ★ bewertet hat, und meide Ähnliches.
Bewertungen: ★ = ging so, war nicht meins, ★★ = okay, ★★★ = gut, ★★★★ = sehr gut, \
★★★★★ = Lieblingsbuch, abgebrochen = nicht zu Ende gelesen.

Ihre Lese-DNA:
{chr(10).join(dna(mine)) or "- noch keine Daten"}

Selbst gewählte Lieblingsgenres (bevorzugen): {", ".join(love) or "keine"}
Diese Genres nie empfehlen: {", ".join(never) or "keine"}

Gelesen und bewertet (neueste zuerst):
{chr(10).join(ratings) or "- noch nichts"}

Gelesen, zählt aber nicht zu ihrem Geschmack (nicht empfehlen, nicht als Vorliebe werten, \
nichts deswegen empfehlen):
{chr(10).join(ignored) or "- nichts"}

Schon auf der Merkliste, gerade am Lesen oder gelesen und noch nicht bewertet (nicht empfehlen):
{chr(10).join(shelf) or "- nichts"}

Abgelehnte Vorschläge (nicht empfehlen, auch nichts sehr Ähnliches):
{chr(10).join(line(n["title"], n.get("author")) for n in nope) or "- nichts"}

Lieblingsbücher ihrer Freund:innen (4 und 5 Sterne; das Herz von Purl: nimm jedes, das nicht klar gegen \
ihren Geschmack oder ihre Nie-Genres geht, und setze sie nach vorne):
{chr(10).join(loved) or "- keine"}

Neuerscheinungen und bald erscheinende Bücher auf Deutsch (nimm nur die, die wirklich zu ihr passen):
{chr(10).join(fresh_) or "- keine"}
{again}
Regeln:
- Nur echte Bücher, die es auf Deutsch gibt. Deutscher Titel und Autor:in wie im deutschen Buchhandel.
- Nichts, was sie schon gelesen hat, auch keine andere Ausgabe oder Übersetzung davon.
- Reihen: nur den nächsten Band nach dem zuletzt gelesenen oder Band 1 einer neuen Reihe.
- Zuerst die Freundes-Lieblinge, danach Neuerscheinungen und ältere Perlen gemischt.
- grund: ein Satz auf Deutsch in du-Form, höchstens 70 Zeichen, persönlich und konkret, keine Zahlen. \
Beispiel: „Weil du „Der Name des Windes“ geliebt hast: gleiche poetische Sprache“.
- passt: 5 = Volltreffer bis 1 = Wagnis.
- neu: die Kennung aus der Neuheiten-Liste (z. B. "N12"), sonst null.
- genre: genau eins aus dieser Liste: {", ".join(buecher.GENRE_LIST)}.

Antworte nur mit JSON, beste zuerst:
[{{"titel": "...", "autor": "...", "grund": "...", "passt": 5, "neu": null, "genre": "..."}}]"""
    errors = []
    for model, usd_in, usd_out in ADVISORS:
        try:
            out = buecher.bedrock.converse(
                modelId=model,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig={"maxTokens": 16000},
            )
        except Exception as e:
            print(f"Bedrock {model}: {e}")
            errors.append(f"{model.split('.')[-1]}: {str(e).split(': ', 1)[-1][:80]}")  # ohne botocore-Vorspann
            continue
        usage = out.get("usage") or {}
        book_cost(usage.get("inputTokens", 0), usage.get("outputTokens", 0), usd_in / 1e6, usd_out / 1e6)
        stats["model"] = model
        text = "".join(c.get("text", "") for c in out["output"]["message"]["content"])
        picks = [p for p in json_part(text, dict) if p.get("titel") and p.get("autor")]
        stats["picks"] = stats.get("picks", 0) + len(picks)
        return picks
    raise RuntimeError(" | ".join(errors))


def build(sub, today=None):
    """Neue Liste für eine Person, erst am Ende geschrieben (ein Eintrag). Gibt die Anzahl zurück."""
    today = today or date.today()
    items = query_all(f"USER#{sub}")
    stats.clear()
    stats.update(api=0, budget=API_BUDGET)
    mine = [i for i in items if i["SK"].startswith("BOOK#")]
    own_keys = {k for b in mine for k in werke.keys_of(b["title"], b.get("author"))}
    nope = [i for i in items if i["SK"].startswith("REC_NO#")]
    own_keys |= {k for n in nope for k in werke.keys_of(n["title"], n.get("author"))}
    nope_ids = {n["SK"].removeprefix("REC_NO#") for n in nope}

    # Alle eigenen Bücher (auch Merkliste, Lese ich) ihren Werken zuordnen: schließt andere Ausgaben aus
    same = {}
    for b in sorted(mine, key=lambda b: b.get("finished") or "", reverse=True):
        try:
            work = resolve(b["title"], b.get("author") or "", b["SK"].removeprefix("BOOK#"))
        except OutOfBudget:
            break
        except Exception as e:
            print(f"Eigenes Buch {b['SK']}: {e}")
            continue
        if work:
            same.setdefault(work["SK"], work)
    # Nur das Open-Library-Werk zum Abgleich, dafür reicht auch ein älterer Stand
    enrich_all([w for w in same.values() if not w.get("enriched")])
    own_keys |= {k for w in same.values() for k in w.get("keys", [])}
    nope_ids |= set(same)
    own = {
        "keys": own_keys,
        "titles": {
            (main_title(t), surname(a))
            for t, a in [
                *((b["title"], b.get("author")) for b in [*mine, *nope]),
                *((w["title"], w["author"]) for w in same.values()),
                *((w["orig_title"], w["author"]) for w in same.values() if w.get("orig_title")),
            ]
        },
        "ol": {w["ol_key"] for w in same.values() if w.get("ol_key")},
    }

    prefs = next((i.get("rec_genres") for i in items if i["SK"] == "PROFILE"), None) or {}
    counts = defaultdict(int)
    for b in taste(mine):
        if buecher.stars(b) >= 3 and b.get("genre"):
            counts[b["genre"]] += 1
    for g, v in prefs.items():  # selbst gewählte Lieblinge zuerst, „nie“ gar nicht
        counts[g] = 1000 if v == "love" else -1
    friends = friend_books(sub, mine, today)
    try:
        eds, blurbs = news([g for g in sorted(counts, key=lambda g: -counts[g]) if counts[g] > 0][:3], today)
    except Exception as e:  # Budget aus oder DNB gestört: Berater wählt ohne Neuheiten
        print(f"Neuheiten: {e!r}")
        eds, blurbs = [], {}
    by_id = {f"N{n}": e for n, e in enumerate(eds)}
    friend_of = {k: (gid, who) for t, a, gid, _, who in friends for k in werke.keys_of(t, a)}
    soon = today + timedelta(days=SOON_DAYS)
    chosen = {}  # Werk-ID -> (Werk, Vorschlag, Freund:innen)
    tried = []  # schon vorgeschlagen: in der nächsten Runde nicht wiederholen
    usable = lambda w: w.get("cover") and w.get("blurb") and not excluded(w, own, nope_ids)  # noqa: E731
    for round_ in range(ROUNDS):
        try:
            picks = advise(mine, nope, friends, eds, blurbs, today, tried, prefs)
        except RuntimeError:
            if not round_:
                raise
            break  # zweite Runde gescheitert: mit der ersten weiter
        new = []
        for p in picks:
            title, author = str(p["titel"]), str(p["autor"])
            tried.append(line(title, author))
            friend = next((friend_of[k] for k in werke.keys_of(title, author) if k in friend_of), None)
            try:
                ed = by_id.get(str(p.get("neu")))
                work = werke.from_edition(ed) if ed else resolve(title, author, friend and friend[0])
            except OutOfBudget:
                break
            except Exception as e:  # ein Vorschlag darf die anderen nicht aufhalten
                print(f"Vorschlag {title}: {e}")
                continue
            # Vorbestellungen in mehr als 3 Monaten noch nicht empfehlen
            why_not = (
                "not_found" if not work
                else "known" if excluded(work, own, nope_ids) or work["SK"] in chosen
                else "later" if (release_day(work.get("release")) or soon) > soon
                else None
            )  # fmt: skip
            if why_not:
                stats[why_not] = stats.get(why_not, 0) + 1
                continue
            friend = friend or next((friend_of[k] for k in work.get("keys", []) if k in friend_of), None)
            chosen[work["SK"]] = (work, p, friend[1] if friend else [])
            new.append(work)
        enrich_all(new)
        # Ohne Cover oder Klappentext keine Empfehlung; erst jetzt ist das Open-Library-Werk bekannt: noch mal prüfen
        for w in new:  # wo die Vorschläge verloren gehen (Admin-Seite)
            lost = (
                "known" if excluded(w, own, nope_ids)
                else "no_cover" if not w.get("cover")
                else "no_blurb" if not w.get("blurb")
                else None
            )  # fmt: skip
            if lost:
                stats[lost] = stats.get(lost, 0) + 1
        if sum(1 for w, _, _ in chosen.values() if usable(w)) >= MIN_RESULTS:
            break
    works = [w for w, _, _ in chosen.values()]
    best = [c for c in chosen.values() if c[0].get("enriched") and usable(c[0])]
    best = mix(best)[:SIZE]
    if best or not (current(sub) or {}).get("items"):  # leer (z. B. Budget aus) überschreibt keine volle Liste
        publish(sub, [rec(w, p, who, today) for w, p, who in best], today)
    for w in works:  # zuletzt benutzt: wichtig fürs Aufräumen des Pools
        table.update_item(
            Key={"PK": "WORK", "SK": w["SK"]},
            UpdateExpression="SET used = :d",
            ExpressionAttributeValues={":d": today.isoformat()},
        )
    stats["news"] = len(eds)
    return len(best)


def mix(chosen):
    """Freundes-Lieblinge zwischen die anderen: jedes dritte Buch (2., 5., 8. …), Rest hinten (Davids Wunsch 21.12.)."""
    friends, others = [c for c in chosen if c[2]], [c for c in chosen if not c[2]]
    out = []
    while friends or others:
        out.append(friends.pop(0) if friends and (len(out) % 3 == 1 or not others) else others.pop(0))
    return out


def rec(work, pick, who, today):
    # Neuauflage alter Bücher ist nicht neu: Erstausgabe (Open Library) höchstens ein Jahr vor dieser
    first, day_ = work.get("first_year"), release_day(work.get("release"))
    release = work.get("release") if day_ and (not first or int(first) >= day_.year - 1) else None
    try:
        band = max(1, min(5, int(pick.get("passt") or 3)))
    except (TypeError, ValueError):
        band = 3
    # Nutzernamen wie überall in Purl mit großem Anfangsbuchstaben
    chips = [{"label": gross(n), "stars": s, "friend": True, "level": 5, "avatar": a} for n, s, a in who[:2]]
    return {
        "id": work.get("googleId") or work["SK"],
        "work": work["SK"],
        "title": work["title"],
        "author": work["author"],
        "cover": work.get("cover"),
        # Erstausgabe (Open Library) vor dem Jahr der deutschen Ausgabe (Davids Wahl 21.12.)
        "published": str(work.get("first_year") or work.get("year") or "") or None,
        "genre": pick.get("genre") if pick.get("genre") in buecher.GENRE_LIST else None,
        "blurb": work.get("blurb") or "",
        "source": "freunde" if who else "neu" if fresh(work, today) else "ki",
        "new": fresh(work, today),
        "release": release,
        "band": band,
        "why": {"head": str(pick.get("grund") or "")[:120], "bars": chips},
    }


def gross(name):
    return name[:1].upper() + name[1:]


def publish(sub, recs_, today):
    """Ganze Liste in einem Eintrag: die alte gilt, bis die neue komplett ist."""
    table.put_item(
        Item={
            "PK": f"USER#{sub}",
            "SK": "REC_LIST",
            "at": today.isoformat(),
            "items": [{k: v for k, v in r.items() if v not in (None, "")} for r in recs_],
        }
    )
    # Alte Einzel-Einträge (REC#…, Version vor dem 21.12.) aufräumen
    with table.batch_writer() as batch:
        for old in query_all(f"USER#{sub}", "REC#"):
            batch.delete_item(Key={"PK": old["PK"], "SK": old["SK"]})


def due(meta, today):
    """Neu rechnen (Davids Entscheidung 21.12.: nur alle 30 Tage, sonst zu teuer): noch keine Liste, Liste vom
    alten Verfahren (vor REC_V) oder 30 Tage alt. Leer gewischt wartet bis dahin."""
    done = meta.get("done_at") or meta.get("at")  # at: Version vor dem 21.12.
    return not done or meta.get("v") != REC_V or (today - date.fromisoformat(done[:10])).days >= EVERY_DAYS


def turn(name, meta):
    """Reihenfolge im Nachtlauf: Testkonto zuerst, dann die älteste Liste (Davids Wunsch 22.12.)."""
    return name.lower() not in TESTERS, meta.get("done_at") or ""


def all_users(sk):
    # shortcut: Scan über die ganze Tabelle, reicht für wenige hundert Personen; danach eigene Liste der Profile
    kwargs = {"FilterExpression": "SK = :p", "ExpressionAttributeValues": {":p": sk}, "ProjectionExpression": "PK"}
    subs = []
    while True:
        resp = table.scan(**kwargs)
        subs += [i["PK"].removeprefix("USER#") for i in resp["Items"]]
        if "LastEvaluatedKey" not in resp:
            return subs
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


def waiting(sub):
    """Hat noch nichts mit Sternen neu bewertet: der Lauf wartet, sonst gälte eine Liste ohne Geschmack 30 Tage."""
    books = buecher.books_of(sub)
    return any(b.get("rating") for b in books) and not any(b.get("stars") for b in books)


def nightly(event, context):
    """EventBridge, jede Nacht: eine fällige Person bekommt einen eigenen Lauf (dieselbe Lambda mit {"sub": …}),
    weil einer einige Minuten dauert; alle gleichzeitig sprengten die Limits von DNB und Google (22.12.).
    Einmal-Auslöser {"sk": "PROFILE"}: alle mit diesem Eintrag, auch nicht fällige.
    {"name": "moonboy"}: nur diese Person (Name im Profil), sofort."""
    event = event or {}
    today = date.today()
    if event.get("sub"):
        return {"done": int(run(event["sub"], today))}
    if event.get("stand"):
        return {"stand": counts(today)}
    if event.get("termine"):
        return {"termine": release_dates(today)}
    if event.get("texte"):
        return {"texte": fix_blurbs()}
    # Werke aller Bücher, damit Übersetzungen bei Freunden passen, ohne dass sie Purl öffnen ({"werke": 1} = nur das)
    for sub in all_users("PROFILE"):
        buecher.fill_works(buecher.books_of(sub), limit=None)
    if event.get("werke"):
        return {"done": 0}
    werke.prune(werke.pool(), set())  # vor den Läufen: die schreiben gleich, was sie benutzen
    name = event.get("name")
    only = event.get("sk") or ("PROFILE" if name else None)
    item = lambda sub, sk: table.get_item(Key={"PK": f"USER#{sub}", "SK": sk}).get("Item") or {}  # noqa: E731
    queue = [
        sub
        for sub in all_users(only or "PROFILE")
        if (
            item(sub, "PROFILE").get("name", "").lower() == name
            if name
            else only or (due(item(sub, "REC_META"), today) and not waiting(sub))
        )
    ]
    if not only:  # Nachtlauf: nur eine Person je Nacht
        queue = sorted(queue, key=lambda sub: turn(item(sub, "PROFILE").get("name", ""), item(sub, "REC_META")))[:1]
    for sub in queue:
        if context:
            lambda_client.invoke(
                FunctionName=context.function_name, InvocationType="Event", Payload=json.dumps({"sub": sub})
            )
        else:  # lokal und in Tests: direkt
            run(sub, today)
    print(f"Empfehlungen: {len(queue)} Läufe gestartet")
    return {"done": len(queue)}


def counts(today):
    """Für den Deploy: Läufe seit gestern, Bücher und Dauer oder Fehler. Ohne Namen: das Log ist öffentlich."""
    since = (today - timedelta(days=1)).isoformat()
    out = []
    for sub in all_users("REC_META"):
        meta = table.get_item(Key={"PK": f"USER#{sub}", "SK": "REC_META"})["Item"]
        started, done = meta.get("started_at") or "", meta.get("done_at") or ""
        if max(started, done) < since:
            continue
        stats_ = meta.get("stats") or {}
        out.append(
            f"Start {started[11:16]}: "
            + (
                f"{len((current(sub) or {}).get('items', []))} Bücher in {stats_.get('seconds')} s"
                if done >= started
                else f"Fehler {meta['error'][:300]}"
                if meta.get("error")
                else "läuft oder abgebrochen"
            )
        )
    lists = [bool(current(sub).get("texte")) for sub in all_users("REC_LIST")]
    out.append(f"Texte ersetzt in {sum(lists)} von {len(lists)} Listen")
    return "; ".join(out)


def release_dates(today):
    """Einmal (28.12.): Erscheinungstermine für alle Merklisten. Nur Zahlen zurück, das Log ist öffentlich."""
    items = [i for sub in all_users("PROFILE") for i in buecher.books_of(sub)]
    for i in items:
        i.pop("release_lookup", None)  # auch heute schon Nachgeschlagenes: das nahm Taschenbuch-Termine (Gelbe Monster)
    buecher.fill_releases(items)
    dates = [i["published"] for i in items if i["status"] == "merk" and i.get("published")]
    known = [len(d) for d in dates if d >= today.isoformat()[: len(d)]]
    return f"Tag bei {known.count(10)}, Monat bei {known.count(7)}, nur Jahr bei {known.count(4)}"


def fix_blurbs():
    """Einmal (26.12.): Klappentexte in fertigen Listen neu holen (waren oft Hörbuch- oder Sonderausgaben-Texte).
    Auswahl und Cover bleiben. Gibt die Zahl der geänderten Texte zurück."""

    def fetched(r):
        try:
            text = werke.publisher_blurb(r["title"], r.get("author"))
        except Exception as e:
            print(f"Klappentext {r['id']}: {e}")
            text = None
        return text or werke.clean_blurb(r.get("blurb"))

    fixed = 0
    for sub in all_users("REC_LIST"):
        liste = current(sub)
        if liste.get("texte"):  # nach einem Zeitlimit startet Lambda neu: fertige Listen überspringen
            continue
        items = liste["items"]
        for n, (r, text) in enumerate(zip(items, parallel(fetched, items, 5), strict=True)):
            if not text or text == r.get("blurb"):
                continue
            with contextlib.suppress(
                table.meta.client.exceptions.ConditionalCheckFailedException
            ):  # inzwischen gewischt
                table.update_item(
                    Key={"PK": f"USER#{sub}", "SK": "REC_LIST"},
                    UpdateExpression=f"SET #i[{n}].blurb = :b",
                    ConditionExpression=f"#i[{n}].id = :id",
                    ExpressionAttributeNames={"#i": "items"},
                    ExpressionAttributeValues={":b": text, ":id": r["id"]},
                )
                fixed += 1
        table.update_item(
            Key={"PK": f"USER#{sub}", "SK": "REC_LIST"},
            UpdateExpression="SET texte = :b",
            ExpressionAttributeValues={":b": True},
        )
    print(f"Klappentexte ersetzt: {fixed}")
    return fixed


def run(sub, today):
    """Eine Person mit bis zu ATTEMPTS Versuchen; bei Fehler bleibt die alte Liste."""
    key = {"PK": f"USER#{sub}", "SK": "REC_META"}
    table.update_item(
        Key=key,
        UpdateExpression="SET started_at = :t",
        ExpressionAttributeValues={":t": datetime.now().isoformat(timespec="seconds")},
    )
    for attempt in range(1, ATTEMPTS + 1):
        start = time.monotonic()
        try:
            count = build(sub, today)
        except Exception as e:  # eine Person darf die anderen nicht aufhalten
            print(f"Empfehlungen {sub} Versuch {attempt}: {e}")
            error = str(e)[:600]
            continue
        log = {**stats, "count": count, "seconds": round(time.monotonic() - start, 1), "retries": attempt - 1}
        print(json.dumps({"empfehlungen": sub, **log}))
        table.update_item(
            Key=key,
            UpdateExpression="SET done_at = :t, v = :v, stats = :s REMOVE #e",
            ExpressionAttributeNames={"#e": "error"},
            ExpressionAttributeValues={
                ":t": datetime.now().isoformat(timespec="seconds"),
                ":v": REC_V,
                ":s": json.loads(json.dumps(log), parse_float=Decimal),
            },
        )
        return True
    table.update_item(
        Key=key,
        UpdateExpression="SET #e = :e",
        ExpressionAttributeNames={"#e": "error"},
        ExpressionAttributeValues={":e": error},
    )
    return False


# ---------- API ----------


def to_dto(i, today=None):
    return {
        "id": i["id"],
        "title": i["title"],
        "author": i.get("author") or "",
        "cover": buecher.shown(i.get("cover")),
        "published": i.get("published"),
        "genre": i.get("genre"),
        "blurb": i.get("blurb") or "",
        "reason": REASONS.get(i.get("source"), ""),
        "new": bool(i.get("new")),
        "release": i.get("release"),
        "status": status(i.get("release"), today or date.today())[0],
        "band": int(i.get("band") or 3),
        "head": (i.get("why") or {}).get("head") or REASONS.get(i.get("source"), ""),
        "bars": [
            {
                "label": b["label"],
                "level": int(b["level"]),
                "stars": int(b.get("stars") or 0),
                "friend": bool(b.get("friend")),
                **({"avatar": b["avatar"]} if b.get("avatar") else {}),
            }
            for b in (i.get("why") or {}).get("bars", [])
        ],
    }


def current(sub):
    return table.get_item(Key={"PK": f"USER#{sub}", "SK": "REC_LIST"}).get("Item")


def recs(sub):
    return [to_dto(i) for i in (current(sub) or {}).get("items", [])]


def pop_rec(sub, rec_id):
    """Empfehlung aus der Liste nehmen, None wenn es sie nicht gibt. Bedingt geschrieben: schnelles Wischen
    (zwei Aufrufe gleichzeitig) holt kein schon entferntes Buch zurück."""
    for _ in range(3):
        items = (current(sub) or {}).get("items", [])
        n = next((n for n, i in enumerate(items) if i["id"] == rec_id), None)
        if n is None:
            return None
        try:
            table.update_item(
                Key={"PK": f"USER#{sub}", "SK": "REC_LIST"},
                UpdateExpression=f"REMOVE #i[{n}]",
                ConditionExpression=f"#i[{n}].id = :id",
                ExpressionAttributeNames={"#i": "items"},
                ExpressionAttributeValues={":id": rec_id},
            )
            return items[n]
        except table.meta.client.exceptions.ConditionalCheckFailedException:
            continue  # Liste hat sich gerade geändert: neu lesen
    return None


def take(sub, rec_id):
    """Rechts gewischt: auf die Merkliste, aus den Empfehlungen raus."""
    rec_ = pop_rec(sub, rec_id)
    if not rec_:
        return None
    return buecher.add(
        sub,
        {
            "googleId": rec_id,
            "status": "merk",
            **{k: rec_.get(k) for k in ("title", "author", "cover", "published", "genre")},
        },
    )


def reject(sub, rec_id):
    """Links gewischt: weg und nie wieder vorschlagen."""
    rec_ = pop_rec(sub, rec_id)
    if not rec_:
        return False
    table.put_item(
        Item={"PK": f"USER#{sub}", "SK": f"REC_NO#{rec_id}", "title": rec_["title"], "author": rec_.get("author") or ""}
    )
    return True
