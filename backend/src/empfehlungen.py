"""Empfehlungen: je Person bis zu 50 Bücher (Konzept „Empfehlungssystem“, 21.12.).

Ablauf je Person (nachts, siehe nightly), alles oder nichts:
1. Geschmacksprofil ab MIN_RATED bewerteten Büchern: eigene Bücher den Werken im Pool zuordnen (werke.py),
   fehlende Analysen nachholen, Merkmale nach Herzen und Aktualität gewichten.
2. Kandidaten: Freunde (nur 3 Herzen), Lieblingsautor:innen und Neuheiten bei der DNB, Ideen von Claude
   (nur wenn die DNB sie findet), beliebte Werke aus dem Pool. Externe Abfragen gegen ein Monatsbudget.
3. Filter: gelesen, auf einer Liste, abgelehnt, ohne ISBN.
4. Fehlende Analysen der besten CANDIDATES Kandidaten (eine je Werk, für alle wiederverwendet).
5. Deterministisches Scoring (score), beste SIZE, Liste in EINEM Eintrag schreiben (atomar).

Datenmodell (PK USER#<sub>):
- REC_LIST: items (Liste der Empfehlungen, beste zuerst), at
- REC_META: done_at (letzte erfolgreiche Berechnung), dirty_at (neue eigene oder Freundes-Bewertung),
  calls/calls_month (externe Abfragen im Monat), stats (letzter Lauf), error
- REC_NO#<id>: title, author (nach links gewischt, kommt nie wieder)
- PK COST / SK <JJJJ-MM>: usd (Bedrock-Kosten im Monat, Deckel MAX_USD)
"""

import json
import math
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal

import buecher
import freunde
import werke
from db import query_all, table

SIZE = 50
CANDIDATES = 150  # so viele kommen nach den Filtern in Analyse und Scoring
MIN_RATED = 10  # ab so vielen Bewertungen gibt es ein Geschmacksprofil, vorher Cold Start
MIN_SCORE = 0.3  # Qualität vor Menge: schlechter passende Bücher fallen weg, auch wenn es dann weniger als 50 sind
REFILL_BELOW = 10
EVERY_DAYS = 30
RECENT_DAYS = 730  # Bewertungen der letzten 24 Monate zählen voll
API_BUDGET = 2500  # externe Abfragen (DNB, Google, Open Library) je Person und Monat; ein Lauf ~350
OWN_MAX = 60  # so viele eigene Bücher (neueste zuerst) gehen ins Profil
TESTERS = {"moonboy"}  # Davids Testkonto: höheres Abfrage-Budget zum Ausprobieren (Davids Wunsch 21.12.)
TEST_BUDGET = 20_000
MAX_USERS = 25  # je Nacht, älteste Liste zuerst; der Rest kommt in der nächsten Nacht
ATTEMPTS = 2
PURL_LIKE = 50  # ein Herz in Purl zählt so viel wie 50 „will lesen“ bei Open Library
MAX_USD = 5.0
# shortcut: Preise von Haiku 4.5 (1 $ / 5 $ je Million Tokens), bei Preisänderung anpassen
USD_IN, USD_OUT = 1 / 1e6, 5 / 1e6
REASONS = {
    "reihe": "Die Reihe geht weiter",
    "freunde": "Bei deinen Freunden beliebt",
    "neu": "Neu erschienen",
    "ki": "Passt zu deinem Geschmack",
    "beliebt": "Gerade beliebt",
}
HEARTS = {3: 1.0, 2: 0.6, 1: -0.4, 0: -1.0}  # Gewicht einer Bewertung im Profil (0 = abgebrochen)
# Große Verlage: Neuheiten ohne Selbstverlag-Flut (Übersetzungen kommen über spo immer rein)
PUBLISHERS = (
    "Heyne", "dtv", "Piper", "Fischer", "Droemer", "Knaur", "Klett-Cotta", "Lyx", "Penhaligon", "Blanvalet",
    "Goldmann", "Rowohlt", "Kiepenheuer", "Hanser", "Diogenes", "Ullstein", "Suhrkamp", "Kampa", "Carlsen",
    "Loewe", "Arena", "Ravensburger", "Oetinger", "Bastei", "Aufbau", "btb", "Insel", "DuMont", "Luchterhand",
    "Penguin", "cbj", "cbt", "Thienemann", "Dragonfly", "Forever", "Moon Notes", "Kein & Aber", "Eichborn",
)  # fmt: skip

stats = {}


class OutOfBudget(Exception):
    """Monatsbudget für externe Abfragen erreicht: mit dem weiterrechnen, was schon da ist."""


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
    return [i for i in items if i["SK"].startswith("BOOK#") and i.get("rating") is not None]


def agreement(mine, theirs):
    """0 bis 1: wie ähnlich ein Freund gemeinsame Bücher bewertet (ohne gemeinsame: 0,5)."""
    pairs = freunde.common(mine, theirs)
    if not pairs:
        return 0.5
    return sum(1 - abs(int(m["rating"]) - int(t["rating"])) / 3 for m, t in pairs) / len(pairs)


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
    """Nur Netz (läuft auch parallel): Haiku über Bedrock. (Text, Tokens rein, Tokens raus), Text None bei Fehler."""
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
        text = "".join(c.get("text", "") for c in out["output"]["message"]["content"])
        return text, usage.get("inputTokens", 0), usage.get("outputTokens", 0)
    return None, 0, 0


def book_cost(month, tokens_in, tokens_out):
    stats["tokens_in"] = stats.get("tokens_in", 0) + tokens_in
    stats["tokens_out"] = stats.get("tokens_out", 0) + tokens_out
    table.update_item(
        Key={"PK": "COST", "SK": month},
        UpdateExpression="ADD usd :u",
        ExpressionAttributeValues={":u": Decimal(str(round(tokens_in * USD_IN + tokens_out * USD_OUT, 6)))},
    )


def claude(prompt, month, image=None, max_tokens=150):
    """Haiku über Bedrock, Kosten mitzählen. image: ein JPEG oder eine Liste davon.

    None, wenn der Monatsdeckel erreicht ist oder alles scheitert.
    """
    if spent(month) >= MAX_USD:
        return None
    text, tokens_in, tokens_out = converse(prompt, image, max_tokens)
    if text is not None:
        book_cost(month, tokens_in, tokens_out)
    return text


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
    """Eine externe Abfrage, gezählt gegen das Monatsbudget."""
    if stats["api"] >= stats["budget"]:
        raise OutOfBudget
    stats["api"] += 1
    return fn(*args)


def resolve(title, author, book_id=None):
    """Werk zu einem Buch aus Purl: aus dem Pool, sonst über die ISBN des Google-Bands oder Titel und Autor:in
    bei der DNB. None, wenn die DNB keine passende Ausgabe mit ISBN hat. Der Purl-Titel wird Schlüssel des Werks,
    damit das nächste Mal der Pool reicht."""
    keys = werke.keys_of(title, author)
    work = werke.find(keys)
    if work:
        return work
    isbn = fetch(werke.google_isbn, book_id) if book_id and re.fullmatch(r"[\w-]{12}", book_id) else None
    if isbn:
        ed = next(iter(fetch(werke.dnb, f"num={isbn}", 1)), None)
        if ed:
            return werke.from_edition(ed, keys)
    want, words = buecher.norm(title), re.findall(r"\w+", title)[:4]
    if not want or not words or not surname(author):
        return None
    eds = fetch(werke.dnb, f"tit={' and tit='.join(words)} and per={author.split(',')[0].split()[-1]}", 20)
    ed = next(
        (e for e in eds if buecher.norm(e["title"]).startswith(want) and surname(e["author"]) == surname(author)), None
    )
    return werke.from_edition(ed, keys) if ed else None


def enrich_all(works):
    """Cover, Klappentext, Beliebtheit für noch nicht angereicherte Werke, so weit das Budget reicht."""
    todo = [w for w in works if w.get("enriched") != werke.ENRICH_V][: max(stats["budget"] - stats["api"], 0) // 3]
    stats["api"] += 3 * len(todo)  # Google, Open Library, DNB
    # 3 gleichzeitig: Open Library trennt bei mehr die Verbindung
    for work, extra in zip(todo, parallel(werke.extras, todo, 3), strict=True):
        work.update(extra)
        werke.save(work)


def analyze_all(works, month):
    """Fehlende Analysen (eine je Werk, für alle wiederverwendet, nie automatisch neu), parallel."""
    todo = [w for w in works if not w.get("analysis") and not w.get("analysis_failed")]
    if not todo or spent(month) >= MAX_USD:  # shortcut: Deckel nur vor dem Stapel geprüft, max. ~0,50 $ drüber
        return
    enrich_all(todo)
    usage = []

    def ask(prompt):
        text, tokens_in, tokens_out = converse(prompt, max_tokens=400)
        usage.append((tokens_in, tokens_out))  # list.append ist threadsicher
        return text

    def one(work):
        try:
            return werke.analyze(work, ask)
        except ValueError as e:
            print(f"Analyse {work['SK']} endgültig ungültig: {e}")
            return e

    for work, result in zip(todo, parallel(one, todo), strict=True):
        if isinstance(result, ValueError):
            stats["errors"] = stats.get("errors", 0) + 1
            work["analysis_failed"] = True  # protokolliert, nicht jede Nacht neu bezahlen
        elif result is None:  # Bedrock nicht erreichbar: nächstes Mal wieder versuchen
            continue
        else:
            stats["analyses"] += 1
            work["analysis"] = result
        werke.save(work)
    book_cost(month, sum(u[0] for u in usage), sum(u[1] for u in usage))


# ---------- Profil ----------


def profile(own_works, mine_by_sk, today):
    """Merkmal -> Wert -> Neigung (-1 bis 1), aus analysierten eigenen Büchern."""
    total, seen = defaultdict(float), defaultdict(float)
    for sk, work in own_works.items():
        a = work.get("analysis")
        if not a:
            continue
        book = mine_by_sk[sk]
        w = HEARTS[int(book["rating"])] * weight(book, today)
        for feature, value in values(a):
            total[feature, value] += w
            seen[feature, value] += abs(w)
    # +1 im Nenner: ein einziges Buch macht noch keine starke Vorliebe
    return {k: total[k] / (seen[k] + 1) for k in total}


def values(a):
    """(Merkmal, Wert)-Paare einer Analyse; Genres zählen als Oberbegriff und als Untergenre."""
    out = [(f, a[f]) for f in werke.FEATURES if a.get(f)]
    out += [("genre", g.split("/")[0]) for g in a.get("genres", [])]
    out += [("untergenre", g) for g in a.get("genres", []) if "/" in g]
    out += [("thema", t) for t in a.get("themen", [])]
    return out


def content(a, taste):
    """0 bis 1: wie gut die Merkmale zum Profil passen (0,5 = neutral). Fehlende Merkmale zählen nicht."""
    by_feature = defaultdict(list)
    for feature, value in values(a):
        by_feature[feature].append(taste.get((feature, value), 0.0))
    if not by_feature:
        return 0.5
    return (sum(sum(v) / len(v) for v in by_feature.values()) / len(by_feature) + 1) / 2


def overlap(a, b):
    """0 bis 1: Anteil gleicher Merkmale zweier Analysen."""
    x, y = set(values(a)), set(values(b))
    return len(x & y) / max(len(x | y), 1)


def similarity(a, liked):
    """0 bis 1: Anteil gleicher Merkmale mit dem ähnlichsten gut bewerteten Buch."""
    return max((overlap(a, b) for b in liked), default=0.0)


def popularity(work, ctx):
    return math.log1p(ctx["pop"](work)) / math.log1p(ctx["max_pop"]) if ctx["max_pop"] else 0.0


def score(work, ctx):
    """Score eines Werks (deterministisch) und der Hauptgrund. ctx kommt aus build."""
    a = work.get("analysis") or {}
    key = work["SK"]
    friends = 1 - math.exp(-ctx["friends"].get(key, 0) / 2)
    pop = popularity(work, ctx)
    new = 1.0 if fresh(work, ctx["today"]) else 0.0
    series = a.get("reihe")
    sequel = bool(series) and any(
        s == series["name"] and b < series["band"] for s, b in ctx["liked_series"]
    )  # Vorgänger mit 2–3 Herzen
    if not ctx["taste"]:  # Cold Start: Beliebtheit und Freunde
        s = 0.5 * friends + 0.35 * pop + 0.15 * new if ctx["has_friends"] else 0.8 * pop + 0.2 * new
    else:
        conf = 0.6 + 0.4 * float(a.get("konfidenz", 0)) if a else 0.6
        fit = (0.35 * content(a, ctx["taste"]) + 0.2 * similarity(a, ctx["liked"])) * conf if a else 0.25
        author = 1.0 if surname(work["author"]) in ctx["authors"] else 0.0
        social = 0.15 * friends if ctx["has_friends"] else 0.0
        s = fit + social + (0.1 if ctx["has_friends"] else 0.25) * pop + 0.1 * new + 0.1 * author
        if series:  # Reihen-Vorliebe: -0,05 (mag Einzelbände) bis +0,05 (mag Reihen)
            s += 0.1 * (ctx["series_pref"] - 0.5)
        s += 0.3 if sequel else 0.0
    reason = (
        "reihe" if sequel
        else "freunde" if friends >= 0.3
        else "neu" if new
        else "ki" if ctx["taste"]
        else "beliebt"
    )  # fmt: skip
    return round(s, 4), reason


# ---------- Begründung ----------

FEATURE_LABELS = {
    ("tempo", "rasant"): "Rasant",
    ("tempo", "langsam"): "Ruhig erzählt",
    ("ton", "humorvoll"): "Humorvoll",
    ("ton", "bewegend"): "Bewegend",
    ("ton", "duester"): "Düster",
    ("ton", "leicht"): "Leichtfüßig",
    ("spannung", "hoch"): "Hochspannend",
    ("welt", "fantastisch"): "Fantastische Welt",
    ("welt", "futuristisch"): "Zukunftswelt",
    ("komplexitaet", "verschachtelt"): "Verschachtelt",
    ("komplexitaet", "mehrere_straenge"): "Viele Erzählstränge",
}


def why(work, ctx):
    """Gründe für eine Empfehlung: eine Zeile für die Laserschrift und bis zu 4 Balken (Stärke 1–5).
    Freund:innen mit Namen und Herzen."""
    a = work.get("analysis") or {}
    bars = []  # (Stärke 0–1, Eintrag)
    series = a.get("reihe")
    sequel = bool(series) and any(s == series["name"] and b < series["band"] for s, b in ctx["liked_series"])
    if sequel:
        bars.append((1.0, {"label": f"Band {series['band']} deiner Reihe"}))
    # Nutzernamen wie überall in Purl mit großem Anfangsbuchstaben
    friends = [
        (n[:1].upper() + n[1:], h) for n, h in sorted(ctx["friend_who"].get(work["SK"], []), key=lambda f: -f[1])[:2]
    ]
    bars += [(h / 3, {"label": name, "hearts": h, "friend": True}) for name, h in friends]
    fav = surname(work["author"]) in ctx["authors"]
    if fav:
        bars.append((0.9, {"label": f"Von {work['author']}"}))
    like = None
    if ctx["taste"] and a:
        genre = next((g.split("/")[0] for g in a.get("genres", [])), None)
        fit = (content(a, ctx["taste"]) - 0.5) * 2
        if genre and fit > 0.1:
            bars.append((fit, {"label": genre}))
        lean, feature = max(((ctx["taste"].get(k, 0), k) for k in values(a) if k in FEATURE_LABELS), default=(0, None))
        if lean > 0.2:
            bars.append((lean, {"label": FEATURE_LABELS[feature]}))
        like = max(((overlap(a, b), t, h) for t, h, b in ctx["liked_named"]), default=None)
        if like and like[0] >= 0.3:
            bars.append((min(like[0] * 1.6, 1.0), {"label": f"Wie „{like[1]}“"}))
        else:
            like = None
    pop = popularity(work, ctx)
    if pop >= 0.4:
        bars.append((pop, {"label": "Beliebt"}))
    bars.sort(key=lambda b: -b[0])
    loved = [n for n, h in friends if h == 3]
    head = (
        f"Band {series['band']} von {series['name']}" if sequel
        else f"{' und '.join(loved)} {'liebt' if len(loved) == 1 else 'lieben'} es" if loved
        else f"Weil du „{like[1]}“ {'geliebt hast' if like[2] == 3 else 'mochtest'}" if like
        else f"Neues von {work['author']}" if fav
        else "Passt zu deinem Geschmack" if ctx["taste"]
        else "Gerade beliebt"
    )  # fmt: skip
    return {"head": head, "bars": [{**e, "level": max(1, min(5, round(s * 5)))} for s, e in bars[:4]]}


# ---------- Berechnung ----------


def candidates(sub, mine, ctx, month, pool):
    """Werk-ID -> Werk. Reihenfolge: Freunde, Autor:innen, Neuheiten, Claude-Ideen, Pool."""
    found = {}

    def add(work):
        if work:
            found.setdefault(work["SK"], work)

    def guard(label, fn, *args):
        try:
            return fn(*args)
        except OutOfBudget:
            raise
        except Exception as e:  # eine Quelle darf die anderen nicht aufhalten
            print(f"Kandidaten {label}: {e}")
            stats["errors"] = stats.get("errors", 0) + 1
            return None

    try:
        for title, author, book_id, points, who in ctx["friend_books"]:
            work = guard(f"Freunde {title}", resolve, title, author, book_id)
            if work:
                add(work)
                ctx["friends"][work["SK"]] = ctx["friends"].get(work["SK"], 0) + points
                ctx["friend_who"].setdefault(work["SK"], []).extend(who)
        for name in ctx["author_names"]:
            q = f'per="{name}" and mat=books and spr=ger sortBy jhr/sort.descending'
            for ed in guard(f"Autor {name}", fetch, werke.dnb, q, 20) or []:
                add(werke.from_edition(ed))
        vlg = " or ".join(f'vlg="{p}"' for p in PUBLISHERS)
        for g in ctx["genres"]:
            if g in werke.DNB_GENRES:
                q = (
                    f'fsw="{werke.DNB_GENRES[g]}" and ({weeks(ctx["today"])}) and mat=books and spr=ger '
                    f"and (spo=eng or {vlg})"
                )
                for ed in guard(f"Neuheiten {g}", fetch, werke.dnb, q, 100) or []:
                    add(werke.from_edition(ed))
                q = q.replace(weeks(ctx["today"]), weeks(ctx["today"], 12, "N"))
                for ed in guard(f"Bald {g}", fetch, werke.dnb, q, 100) or []:
                    if status(ed["release"], ctx["today"])[0] == "bald":
                        add(werke.from_edition(ed))
        if ctx["taste"]:
            for d in ideas(mine, ctx["today"], month):
                add(guard(f"Idee {d['title']}", resolve, d["title"], d["author"]))
    except OutOfBudget:
        print(f"Empfehlungen {sub}: Abfrage-Budget erreicht")
    top_genres = set(ctx["genres"])
    reuse = [
        w
        for w in pool
        if not top_genres or top_genres & {g.split("/")[0] for g in (w.get("analysis") or {}).get("genres", [])}
    ]
    for w in sorted(reuse, key=lambda w: -ctx["pop"](w))[:100]:
        add(w)
    return found


def ideas(mine, today, month):
    """Bis zu 30 Titel von Claude, auch nächste Bände von Reihen, die gefallen haben."""
    lines = []
    for i in sorted(rated(mine), key=lambda i: -weight(i, today))[:80]:
        hearts = "abgebrochen" if int(i["rating"]) == 0 else "♥" * int(i["rating"])
        lines.append(f"- {i['title']} – {i.get('author') or '?'} {hearts}")
    text = claude(
        "Das hat jemand gelesen und bewertet (♥ bis ♥♥♥):\n" + "\n".join(lines) + "\n\n"
        "Schlage 30 Bücher vor, die dieser Person gefallen könnten und die sie noch nicht gelesen hat, "
        "auch den nächsten Band von Reihen mit ♥♥ oder ♥♥♥. Nur echte Titel, die es auf Deutsch gibt. "
        'Antworte nur mit JSON: [{"title": "deutscher Titel", "author": "Name"}, …]',
        month,
    )
    return [
        {"title": str(d["title"]), "author": str(d["author"])}
        for d in json_part(text, dict)
        if d.get("title") and d.get("author")
    ][:30]


def friend_books(sub, mine, today):
    """(Titel, Autor:in, Google-ID, Punkte, [(Name, Herzen)]) der Bücher, die Freunde mit 3 Herzen bewertet
    haben, beste 60."""
    scores, who = {}, defaultdict(list)
    for other, name in freunde.friend_ids(sub):
        theirs = query_all(f"USER#{other}", "BOOK#")
        agree = agreement(mine, theirs)
        for t in rated(theirs):
            if int(t["rating"]) == 3:  # nur Lieblingsbücher von Freunden
                k = (buecher.norm(t["title"]), surname(t.get("author")))
                old = scores.get(k, (0, t))
                scores[k] = (old[0] + (int(t["rating"]) - 1) * agree * weight(t, today), old[1])
                who[k].append((name, int(t["rating"])))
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


def build(sub, today=None, pool=None, likes=None):
    """Neue Liste für eine Person, erst am Ende geschrieben (ein Eintrag). Gibt die Anzahl zurück."""
    today = today or date.today()
    month = today.isoformat()[:7]
    pool = [] if pool is None else pool
    likes = likes or {}
    items = query_all(f"USER#{sub}")
    meta = next((i for i in items if i["SK"] == "REC_META"), {})
    used = int(meta.get("calls", 0)) if meta.get("calls_month") == month else 0
    stats.clear()
    name = next((i.get("name", "") for i in items if i["SK"] == "PROFILE"), "").lower()
    budget = TEST_BUDGET if name in TESTERS else API_BUDGET
    stats.update(api=0, budget=max(budget - used, 0), analyses=0)
    mine = [i for i in items if i["SK"].startswith("BOOK#")]
    own_keys = {k for b in mine for k in werke.keys_of(b["title"], b.get("author"))}
    nope = [i for i in items if i["SK"].startswith("REC_NO#")]
    own_keys |= {k for n in nope for k in werke.keys_of(n["title"], n.get("author"))}
    nope_ids = {n["SK"].removeprefix("REC_NO#") for n in nope}

    good = rated(mine)
    has_profile = len(good) >= MIN_RATED
    # Alle eigenen Bücher (auch Merkliste, Lese ich) ihren Werken zuordnen: schließt andere Ausgaben aus.
    # Ins Profil gehen davon die OWN_MAX neuesten bewerteten.
    newest = sorted(mine, key=lambda b: (b.get("rating") is not None, weight(b, today), b.get("finished") or ""))
    profile_sks = {b["SK"] for b in sorted(good, key=lambda b: (weight(b, today), b.get("finished") or ""))[-OWN_MAX:]}
    own_works, same = {}, {}
    for b in reversed(newest):
        try:
            work = resolve(b["title"], b.get("author") or "", b["SK"].removeprefix("BOOK#"))
        except OutOfBudget:
            break
        except Exception as e:
            print(f"Eigenes Buch {b['SK']}: {e}")
            continue
        if work:
            work = same.setdefault(work["SK"], work)  # zwei Ausgaben, ein Werk, eine Analyse
            if has_profile and b["SK"] in profile_sks:
                own_works[b["SK"]] = work
    enrich_all(list(same.values()))  # Open-Library-Werk zum Abgleich
    if has_profile:
        analyze_all(list({w["SK"]: w for w in own_works.values()}.values()), month)
    by_sk = {b["SK"]: b for b in mine}
    taste = profile(own_works, by_sk, today) if has_profile else {}
    liked_books = [sk for sk in own_works if int(by_sk[sk]["rating"]) >= 2]
    liked = [own_works[sk]["analysis"] for sk in liked_books if own_works[sk].get("analysis")]
    with_series = [a for a in liked if a.get("reihe")]
    counts = defaultdict(int)
    for b in good:
        if int(b["rating"]) >= 2 and b.get("genre"):
            counts[b["genre"]] += 1
    ctx = {
        "today": today,
        "taste": taste,
        "liked": liked,
        "liked_series": [(a["reihe"]["name"], a["reihe"]["band"]) for a in with_series],
        "series_pref": len(with_series) / len(liked) if liked else 0.5,
        "authors": {surname(b.get("author")) for b in good if int(b["rating"]) == 3},
        "author_names": list(
            dict.fromkeys(b["author"].split(",")[0].strip() for b in good if int(b["rating"]) == 3 and b.get("author"))
        )[:5],
        "genres": sorted(counts, key=lambda g: -counts[g])[:3],
        "friend_books": friend_books(sub, mine, today),
        "friends": {},
        "friend_who": {},
        "liked_named": [
            (by_sk[sk]["title"], int(by_sk[sk]["rating"]), own_works[sk]["analysis"])
            for sk in liked_books
            if own_works[sk].get("analysis")
        ],
        "pop": lambda w: int(w.get("pop") or 0) + PURL_LIKE * likes.get(w["SK"], 0),
    }
    ctx["has_friends"] = bool(ctx["friend_books"])
    found = candidates(sub, mine, ctx, month, pool)
    # Eigene Bücher auch über ihre Werke ausschließen (Originaltitel, andere Ausgaben)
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
    # Erst in mehr als 3 Monaten (Vorbestellungen, z. B. aus der Autor-Suche): noch nicht empfehlen
    soon = ctx["today"] + timedelta(days=SOON_DAYS)
    cands = [
        w for w in found.values() if not excluded(w, own, nope_ids) and (release_day(w.get("release")) or soon) <= soon
    ]
    # Vorsortieren ohne Analyse (billig), nur die besten werden angereichert und analysiert
    ctx["max_pop"] = max((ctx["pop"](w) for w in cands), default=0)
    plain = {**ctx, "taste": {}} if not taste else ctx
    cands = sorted(cands, key=lambda w: -score(w, plain)[0])[:CANDIDATES]
    enrich_all(cands)
    # Ohne Cover oder Klappentext keine Empfehlung; erst jetzt ist das Open-Library-Werk bekannt: noch mal ausschließen
    cands = [
        w for w in cands if w.get("enriched") and w.get("cover") and w.get("blurb") and not excluded(w, own, nope_ids)
    ]
    if taste:
        analyze_all(cands, month)
    ctx["max_pop"] = max((ctx["pop"](w) for w in cands), default=0)
    scored = sorted(((score(w, ctx), w) for w in cands), key=lambda p: (-p[0][0], p[1]["SK"]))
    best = [(r, w) for (s, r), w in scored if s >= MIN_SCORE or not taste][:SIZE]
    # Score-Band 5 (Volltreffer) bis 1 nach Rang in der eigenen Liste
    if best or not (current(sub) or {}).get("items"):  # leer (z. B. Budget aus) überschreibt keine volle Liste
        publish(sub, [rec(w, r, today, 5 - n * 5 // len(best), why(w, ctx)) for n, (r, w) in enumerate(best)], today)
    for w in cands:  # zuletzt benutzt: wichtig fürs Aufräumen des Pools
        table.update_item(
            Key={"PK": "WORK", "SK": w["SK"]},
            UpdateExpression="SET used = :d",
            ExpressionAttributeValues={":d": today.isoformat()},
        )
    stats["profile"] = bool(taste)
    stats["candidates"] = len(found)
    stats["calls_month"], stats["calls"] = month, used + stats["api"]
    return len(best)


def rec(work, reason, today, band=3, why_=None):
    # Neuauflage alter Bücher ist nicht neu: Erstausgabe (Open Library) höchstens ein Jahr vor dieser
    first, day = work.get("first_year"), release_day(work.get("release"))
    release = work.get("release") if day and (not first or int(first) >= day.year - 1) else None
    return {
        "id": work.get("googleId") or work["SK"],
        "work": work["SK"],
        "title": work["title"],
        "author": work["author"],
        "cover": work.get("cover"),
        "published": str(work["year"]) if work.get("year") else None,
        "genre": next((g.split("/")[0] for g in (work.get("analysis") or {}).get("genres", [])), None),
        "blurb": work.get("blurb") or "",
        "source": reason,
        "new": fresh(work, today),
        "release": release,
        "band": band,
        "why": why_,
    }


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


def mark(sub):
    """Neue Bewertung: Liste der Person und ihrer Freunde im nächsten Nachtlauf neu rechnen."""
    when = datetime.now().isoformat(timespec="seconds")
    for who in [sub, *(o for o, _ in freunde.friend_ids(sub))]:
        table.update_item(
            Key={"PK": f"USER#{who}", "SK": "REC_META"},
            UpdateExpression="SET dirty_at = :t",
            ExpressionAttributeValues={":t": when},
        )


def due(meta, left, today):
    """Neu rechnen: keine Liste, neue Bewertung seit der letzten Liste, 30 Tage alt oder fast leer gewischt."""
    done = meta.get("done_at") or meta.get("at")  # at: Version vor dem 21.12.
    if not done:
        return True
    return (
        (meta.get("dirty_at") or "") > done
        or (today - date.fromisoformat(done[:10])).days >= EVERY_DAYS
        or left < REFILL_BELOW
    )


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


def purl_likes(pool):
    """Werk-ID -> Zahl der Personen in Purl mit 2–3 Herzen (Titel-Schlüssel wie im Pool)."""
    # shortcut: Scan über alle Bücher je Nacht, reicht für wenige hundert Personen; danach Zähler beim Bewerten
    by_key = {k: w["SK"] for w in pool for k in w.get("keys", [])}
    kwargs = {
        "FilterExpression": "begins_with(SK, :b) AND rating >= :r",
        "ExpressionAttributeValues": {":b": "BOOK#", ":r": 2},
        "ProjectionExpression": "title, author",
    }
    likes = defaultdict(int)
    while True:
        resp = table.scan(**kwargs)
        for b in resp["Items"]:
            work = next((by_key[k] for k in werke.keys_of(b["title"], b.get("author")) if k in by_key), None)
            if work:
                likes[work] += 1
        if "LastEvaluatedKey" not in resp:
            return likes
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


def nightly(event, context):
    """EventBridge, jede Nacht: fällige Personen, älteste Liste zuerst, höchstens MAX_USERS.
    Einmal-Auslöser {"sk": "IMPORT#quarto"}: nur Personen mit diesem Eintrag, sofort (auch wenn nicht fällig)."""
    today = date.today()
    only = (event or {}).get("sk")
    queue = []
    for sub in all_users(only or "PROFILE"):
        meta = table.get_item(Key={"PK": f"USER#{sub}", "SK": "REC_META"}).get("Item") or {}
        lst = table.get_item(Key={"PK": f"USER#{sub}", "SK": "REC_LIST"}).get("Item") or {}
        left = len(lst.get("items", [])) if lst else len(query_all(f"USER#{sub}", "REC#"))
        if only or due(meta, left, today):
            queue.append((meta.get("done_at") or meta.get("at") or "", sub))
    queue = [sub for _, sub in sorted(queue)][:MAX_USERS]  # FIFO: am längsten nicht aktualisiert zuerst
    pool = werke.pool()
    likes = purl_likes(pool)
    done = 0
    for sub in queue:
        if context and context.get_remaining_time_in_millis() < 180_000:
            print("Empfehlungen: Zeit knapp, Rest in der nächsten Nacht")
            break
        if run(sub, today, pool, likes):
            done += 1
    werke.prune(werke.pool(), set())
    print(f"Empfehlungen: {done} von {len(queue)} fälligen neu berechnet")
    return {"done": done}


def run(sub, today, pool, likes):
    """Eine Person mit bis zu ATTEMPTS Versuchen; bei Fehler bleibt die alte Liste."""
    key = {"PK": f"USER#{sub}", "SK": "REC_META"}
    for attempt in range(1, ATTEMPTS + 1):
        start = time.monotonic()
        try:
            count = build(sub, today, pool, likes)
        except Exception as e:  # eine Person darf die anderen nicht aufhalten
            print(f"Empfehlungen {sub} Versuch {attempt}: {e}")
            error = str(e)[:300]
            continue
        log = {**stats, "count": count, "seconds": round(time.monotonic() - start, 1), "retries": attempt - 1}
        print(json.dumps({"empfehlungen": sub, **log}))
        table.update_item(
            Key=key,
            UpdateExpression="SET done_at = :t, calls = :c, calls_month = :m, stats = :s REMOVE #e",
            ExpressionAttributeNames={"#e": "error"},
            ExpressionAttributeValues={
                ":t": datetime.now().isoformat(timespec="seconds"),
                ":c": log.pop("calls"),
                ":m": log.pop("calls_month"),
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
        "cover": i.get("cover"),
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
                "hearts": int(b.get("hearts") or 0),
                "friend": bool(b.get("friend")),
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
