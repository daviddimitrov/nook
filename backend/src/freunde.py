"""Freunde, Einladungslinks und Teilen.

Datenmodell (PK / SK):
- USER#<sub> / PROFILE: name (Benutzername aus Cognito, fest), seen (Tag der letzten Nutzung, für das Monitoring)
- NAME#<name> / NAME: sub (Suche nur nach exaktem Namen)
- USER#<sub> / INVITE: code; INVITE#<code> / INVITE: by, name (Link mehrfach nutzbar, jederzeit neu)
- USER#<sub> / REQ_IN#<other>, REQ_OUT#<other>: offene Anfragen
- USER#<sub> / FRIEND#<other>: name, since (immer beide Seiten)
- USER#<sub> / SHARE#<zeit>.<von>: geteiltes Buch an mich (Blase), läuft nach 14 Tagen ab (TTL expires)
- SIGNUP#<name> / SIGNUP: by (wer eingeladen hat, "" beim Startlink), vom Pre-Sign-up geschrieben, läuft nach 1 Tag ab
- FREIGABE / <sub>: name, by, at: neues Konto wartet auf Freigabe durch ADMIN (PROFILE hat dann pending)
- GONE / <sub>: abgelehntes Konto, sein alter Login bekommt 401 (TTL 1 Tag)
"""

import contextlib
import os
import re
import secrets
import time

from boto3.dynamodb.conditions import Attr

import buecher
from db import query_all, table

NAME_RE = re.compile(r"[A-Za-z0-9._]{3,20}")
KINDS = {"lese": "lese", "bewertet": "gelesen", "merk": "merk"}
SHARE_DAYS = 14
INVITE_DAYS = 14
ADMIN = "moonboy"  # gibt neue Konten frei (Davids Wunsch 21.12.)
AVATARS = tuple(f"{i:02d}" for i in range(1, 37))  # Bilder web/public/avatare/01.webp … 36.webp
BOOK_FIELDS = ("title", "author", "cover", "published", "genre")


def user_key(sub, sk):
    return {"PK": f"USER#{sub}", "SK": sk}


def get(key):
    return table.get_item(Key=key).get("Item")


# ---------- Profil und Einladung ----------


def ensure_profile(sub, name):
    """Beim ersten Aufruf: Profil (Name wie gewählt, etwa MoonBoy) und Namens-Eintrag für die Suche (klein).
    Frisch registriert (SIGNUP-Eintrag da): Profil wartet auf Freigabe, ohne Namens-Eintrag, ADMIN bekommt Push.
    Gibt zurück, ob das Konto noch wartet."""
    profile = get(user_key(sub, "PROFILE"))
    if profile is None:
        if get({"PK": "GONE", "SK": sub}):
            raise PermissionError("Konto abgelehnt")
        signup = get({"PK": f"SIGNUP#{name.lower()}", "SK": "SIGNUP"})
        if signup is None:  # Konten von vor der Freigabe-Pflicht
            table.put_item(Item={**user_key(sub, "PROFILE"), "name": name})
            table.put_item(Item={"PK": f"NAME#{name.lower()}", "SK": "NAME", "sub": sub})
            return False
        by = signup.get("by", "")
        table.put_item(Item={**user_key(sub, "PROFILE"), "name": name, "pending": True})
        table.put_item(Item={"PK": "FREIGABE", "SK": sub, "name": name, "by": by, "at": buecher.now()})
        table.delete_item(Key={"PK": f"SIGNUP#{name.lower()}", "SK": "SIGNUP"})
        import push  # erst hier: signup.py nutzt freunde ohne Krypto-Layer

        admin = get({"PK": f"NAME#{ADMIN}", "SK": "NAME"})
        if admin:
            via = f"Eingeladen von {name_of(by).upper()}" if by else "Über den Startlink"
            push.notify(admin["sub"], "Purl", f"{name.upper()} möchte rein. {via}", "/#freigaben", "freigabe")
        return True
    if profile.get("seen") != buecher.today():
        with contextlib.suppress(table.meta.client.exceptions.ConditionalCheckFailedException):  # gerade gelöscht
            table.update_item(
                Key=user_key(sub, "PROFILE"),
                UpdateExpression="SET seen = :d",
                ConditionExpression="attribute_exists(PK)",
                ExpressionAttributeValues={":d": buecher.today()},
            )
    return bool(profile.get("pending"))


def is_admin(name):
    return (name or "").lower() == ADMIN


def pending_list():
    return [
        {"id": i["SK"], "name": i["name"], "by": name_of(i["by"]) if i["by"] else "Purl", "at": i["at"]}
        for i in query_all("FREIGABE")
    ]


def approve(sub):
    """Freigeben: Namens-Eintrag für die Suche anlegen, mit der einladenden Person befreunden."""
    item = get({"PK": "FREIGABE", "SK": sub})
    if item is None:
        raise ValueError("Keine Freigabe offen")
    table.update_item(Key=user_key(sub, "PROFILE"), UpdateExpression="REMOVE pending")
    table.put_item(Item={"PK": f"NAME#{item['name'].lower()}", "SK": "NAME", "sub": sub})
    if item["by"] and get(user_key(item["by"], "PROFILE")):
        befriend(sub, item["by"])
    table.delete_item(Key={"PK": "FREIGABE", "SK": sub})


def reject(sub):
    """Ablehnen: alle Daten weg, gibt den Benutzernamen fürs Löschen in Cognito zurück."""
    item = get({"PK": "FREIGABE", "SK": sub})
    if item is None:
        raise ValueError("Keine Freigabe offen")
    delete_account(sub)
    table.delete_item(Key={"PK": "FREIGABE", "SK": sub})
    gone(sub)
    return item["name"]


def gone(sub):
    """Der alte Login gilt noch bis zu einem Tag: so legt er kein neues Profil an."""
    table.put_item(Item={"PK": "GONE", "SK": sub, "expires": int(time.time()) + 86400})


def purge(name):
    """Einmalig beim Deploy: Konto ohne Cognito-Login aufräumen (abgelehnt vor dem GONE-Fix)."""
    item = get({"PK": f"NAME#{name.lower()}", "SK": "NAME"})
    if item:
        delete_account(item["sub"])
        gone(item["sub"])


def name_of(sub):
    return (get(user_key(sub, "PROFILE")) or {}).get("name", "?")


def valid_avatar(value):
    """Profilbild-Id "01" … "36". Alte Ids (etwa "hase.pink") gelten nicht mehr, dann greift avatar_of den Zufall."""
    return value in AVATARS


def avatar_of(sub):
    """Gewähltes Profilbild, sonst eins aus dem Namen, damit jede Person von Anfang an eins hat."""
    profile = get(user_key(sub, "PROFILE")) or {}
    if valid_avatar(profile.get("avatar")):
        return profile["avatar"]
    return AVATARS[sum(map(ord, profile.get("name", "?"))) % len(AVATARS)]


def set_avatar(sub, avatar):
    if not valid_avatar(avatar):
        raise ValueError("Unbekanntes Profilbild")
    table.update_item(
        Key=user_key(sub, "PROFILE"), UpdateExpression="SET avatar = :a", ExpressionAttributeValues={":a": avatar}
    )


def invite_code(sub):
    """Neuer Einladungslink (Code), 14 Tage gültig. Frühere Links bleiben bis dahin gültig."""
    code = secrets.token_urlsafe(9)
    expires = int(time.time()) + INVITE_DAYS * 86400
    table.put_item(Item={"PK": f"INVITE#{code}", "SK": "INVITE", "by": sub, "name": name_of(sub), "expires": expires})
    return code


def invite_owner(code):
    """Name der Person, deren Link das ist, sonst None. Der Startlink (NOOK_START_INVITE) gehört „Purl“:
    damit legt sich das erste Konto an, bevor es Einladungen gibt."""
    if not isinstance(code, str) or not re.fullmatch(r"[\w-]{6,40}", code):
        return None
    start = os.environ.get("NOOK_START_INVITE", "")
    if len(start) >= 16 and secrets.compare_digest(code, start):
        return "Purl"
    item = get({"PK": f"INVITE#{code}", "SK": "INVITE"})
    # DynamoDB löscht abgelaufene Einträge erst später per TTL, deshalb hier prüfen
    return item["name"] if item and int(item["expires"]) > time.time() else None


# ---------- Freunde ----------


def is_friend(sub, other):
    return get(user_key(sub, f"FRIEND#{other}")) is not None


def find(sub, name):
    """Person mit genau diesem Benutzernamen und wie wir verbunden sind, sonst None."""
    item = get({"PK": f"NAME#{str(name).strip().lower()}", "SK": "NAME"})
    if not item or item["sub"] == sub:
        return None
    other = item["sub"]
    state = "none"
    for prefix, s in (("FRIEND#", "friend"), ("REQ_OUT#", "out"), ("REQ_IN#", "in")):
        if get(user_key(sub, f"{prefix}{other}")):
            state = s
    return {"id": other, "name": name_of(other), "avatar": avatar_of(other), "state": state}


def send_request(sub, other):
    """Anfrage senden. Hat die andere Person mich schon gefragt, sind wir sofort verbunden."""
    if other == sub or get(user_key(other, "PROFILE")) is None:
        raise ValueError("Unbekannte Person")
    if is_friend(sub, other):
        return "friend"
    if get(user_key(sub, f"REQ_IN#{other}")):
        accept(sub, other)
        return "friend"
    now = buecher.now()
    table.put_item(Item={**user_key(other, f"REQ_IN#{sub}"), "name": name_of(sub), "at": now})
    table.put_item(Item={**user_key(sub, f"REQ_OUT#{other}"), "name": name_of(other), "at": now})
    return "out"


def drop_request(sub, other):
    """Anfrage ablehnen oder zurückziehen, in beide Richtungen."""
    for a, b in ((sub, other), (other, sub)):
        table.delete_item(Key=user_key(a, f"REQ_IN#{b}"))
        table.delete_item(Key=user_key(a, f"REQ_OUT#{b}"))


def accept(sub, other):
    if not get(user_key(sub, f"REQ_IN#{other}")):
        raise ValueError("Keine Anfrage")
    drop_request(sub, other)
    befriend(sub, other)


def befriend(sub, other):
    since = buecher.today()
    table.put_item(Item={**user_key(sub, f"FRIEND#{other}"), "name": name_of(other), "since": since})
    table.put_item(Item={**user_key(other, f"FRIEND#{sub}"), "name": name_of(sub), "since": since})


def remove(sub, other):
    table.delete_item(Key=user_key(sub, f"FRIEND#{other}"))
    table.delete_item(Key=user_key(other, f"FRIEND#{sub}"))


def friend_ids(sub):
    return [(i["SK"].removeprefix("FRIEND#"), i["name"]) for i in query_all(f"USER#{sub}", "FRIEND#")]


# ---------- Gemeinsam gelesen ----------


def surnames(author):
    return {buecher.norm((n.strip().split() or [""])[-1]) for n in (author or "").split(",")} - {""}


def title_parts(title):
    """Titelteile ohne Bandnummern: „Die Gefährten (Der Herr der Ringe 1)“ = {diegefährten, derherrderringe}."""
    parts = re.split(r"[:()\u2013.\-]|\b(?:band|bd|teil)\b|\d+", (title or "").lower())
    return {buecher.norm(p) for p in parts} - {""}


def same_book(a, b):
    """Gleiches Werk: gleiche ID oder gleiches Open-Library-Werk (Übersetzung: „Der Report der Magd“ = „The Handmaid's
    Tale“), sonst ein gemeinsamer Autoren-Nachname und dazu gleicher Titel ohne Untertitel, alle Titelteile des einen
    im anderen (Band einer Reihe anders geschrieben, Gesamtausgabe = jeder Band) oder gleiches Erstausgabe-Jahr."""
    if a["SK"] == b["SK"] or (a.get("ol_key") and a.get("ol_key") == b.get("ol_key")):
        return True
    sa, sb = surnames(a.get("author")), surnames(b.get("author"))
    if buecher.norm(a["title"]) == buecher.norm(b["title"]):
        return not sa or not sb or bool(sa & sb)
    if not sa & sb:
        return False
    pa, pb = title_parts(a["title"]), title_parts(b["title"])
    if pa and pb and (pa.issubset(pb) or pb.issubset(pa)):
        return True
    # shortcut: zwei Werke derselben Person aus demselben Jahr gelten als eins, selten; sonst Werk-ID nötig
    return bool(a.get("first_year")) and a.get("first_year") == b.get("first_year")


def read(items):
    """Gelesene Bücher mit Bewertung (0 = abgebrochen zählt wie in Quarto mit)."""
    return [i for i in items if buecher.stars(i) is not None and buecher.lesungen(i)]


def common(mine, theirs):
    """Paare (meins, deins) der Bücher, die beide gelesen haben."""
    return [(m, t) for m in read(mine) for t in read(theirs) if same_book(m, t)]


def friends(sub):
    """Freundesliste mit Zahl gemeinsam gelesener Bücher, dazu offene Anfragen."""
    items = query_all(f"USER#{sub}")
    mine = [i for i in items if i["SK"].startswith("BOOK#")]
    out = []
    for other, name in friend_ids(sub):
        pairs = common(mine, buecher.books_of(other))
        out.append({"id": other, "name": name, "avatar": avatar_of(other), "common": len({m["SK"] for m, _ in pairs})})
    reqs = lambda p: [  # noqa: E731
        {"id": i["SK"].removeprefix(p), "name": i["name"], "avatar": avatar_of(i["SK"].removeprefix(p))}
        for i in items
        if i["SK"].startswith(p)
    ]
    return {
        "friends": sorted(out, key=lambda f: f["name"]),
        "incoming": reqs("REQ_IN#"),
        "outgoing": reqs("REQ_OUT#"),
    }


def common_books(sub, other):
    """Gemeinsam gelesene Bücher (meine Ausgabe) mit meiner und seiner Bewertung."""
    if not is_friend(sub, other):
        return None
    seen, out = set(), []
    for m, t in common(buecher.books_of(sub), buecher.books_of(other)):
        if m["SK"] not in seen:
            seen.add(m["SK"])
            dto = buecher.to_dto(m)
            out.append({k: dto[k] for k in ("id", "title", "author", "cover")})
            out[-1] |= {"mine": buecher.stars(m), "theirs": buecher.stars(t)}
    return out


def friends_rating(sub, book_id):
    """Wie meine Freunde dieses Buch bewertet haben (nur wer es gelesen und bewertet hat; 0 = abgebrochen)."""
    mine = get(buecher.key(sub, book_id))
    if not mine:
        return None
    out = []
    for other, name in friend_ids(sub):
        for t in read(buecher.books_of(other)):
            if same_book(mine, t):
                out.append({"id": other, "name": name, "avatar": avatar_of(other), "rating": buecher.stars(t)})
                break
    return sorted(out, key=lambda f: (-f["rating"], f["name"]))


DNA_FIELDS = (
    "status",
    "rating",
    "year",
    "started",
    "finished",
    "days",
    "genre",
    "firstYear",
    "published",
    "pages",
    "authorGender",
    "authorCountry",
    "series",
    "reads",
)


def profile_books(sub, other):
    """Für die Lese-DNA im Freundesprofil: Bücher des Freundes nur mit Zahlen und Genre, ohne Titel, Autor und Cover."""
    if not is_friend(sub, other):
        return None
    return [{k: dto[k] for k in DNA_FIELDS} for dto in map(buecher.to_dto, buecher.books_of(other))]


# Ab so vielen Sternen zählt ein Buch als Tipp für Freunde (Davids Wahl 28.12.)
LOVED = 4


def loved_books(sub, other):
    """Bücher mit 4 oder 5 Sternen beim Freund, die bei mir weder gelesen noch gemerkt noch am Lesen sind."""
    if not is_friend(sub, other):
        return None
    mine = buecher.books_of(sub)
    seen, out = set(), []
    for t in read(buecher.books_of(other)):
        if buecher.stars(t) >= LOVED and t["SK"] not in seen and not any(same_book(m, t) for m in mine):
            seen.add(t["SK"])
            dto = buecher.to_dto(t)
            out.append({k: dto[k] for k in ("id", "title", "author", "cover", "published", "genre", "pages", "rating")})
    return sorted(out, key=lambda b: (-b["rating"], b["title"].lower()))


def together(sub, year):
    """Für den Rückblick: je Freund die gemeinsam gelesenen Bücher des Jahres (year None = Lebenswerk, alle Jahre)
    mit Sternen beider, dazu Seitenzahlen aller gelesenen (Stapel). Bei nicht gemeinsamen Büchern verrät die Antwort
    weder Titel noch Cover."""

    def in_year(items):
        if year is None:
            return read(items)
        return [i for i in read(items) if any(r.get("year") == year for r in buecher.lesungen(i))]

    mine = in_year(buecher.books_of(sub))
    out = []
    for other, name in friend_ids(sub):
        books = []
        for t in in_year(buecher.books_of(other)):
            entry = {"rating": buecher.stars(t), "pages": int(t["pages"]) if t.get("pages") else None}
            if any(same_book(m, t) for m in mine):
                m = next(m for m in mine if same_book(m, t))
                entry |= {"id": t["SK"].removeprefix("BOOK#"), "title": m["title"], "author": m.get("author") or ""}
                entry["cover"] = m.get("cover")
            else:
                entry |= {"id": "", "title": "", "author": "", "cover": None}
            books.append(entry)
        out.append({"name": name, "avatar": avatar_of(other), "books": books})
    return out


# ---------- Teilen ----------


def share(sub, book_id, kind, to):
    """Buch an ausgewählte Freunde teilen: lese (Lese ich gerade), bewertet (mit Sternen), merk (Merkliste)."""
    if kind not in KINDS or not isinstance(to, list) or not to or len(to) > 100:
        raise ValueError("kind lese, bewertet oder merk, to: Liste von Freunden")
    book = get(buecher.key(sub, book_id))
    if book is None:
        return None
    if book["status"] != KINDS[kind] or (kind == "bewertet" and not buecher.stars(book)):
        raise ValueError("Passt nicht zum Stand des Buchs")
    targets = [t for t in dict.fromkeys(map(str, to)) if is_friend(sub, t)]
    if len(targets) != len(set(map(str, to))):
        raise ValueError("Nur an Freunde")
    snapshot = {k: book[k] for k in BOOK_FIELDS if book.get(k)}
    rating = buecher.stars(book) if kind == "bewertet" else None
    for t in targets:
        put_share(t, sub, kind, book_id, snapshot, rating)
    return len(targets)


def put_share(to, sub, kind, book_id, snapshot, rating=None):
    stamp = f"{time.time_ns()}"
    item = {
        **user_key(to, f"SHARE#{stamp}.{sub}"),
        "from": sub,
        "name": name_of(sub),
        "kind": kind,
        "bookId": book_id,
        "book": snapshot,
        "stars": rating,
        "at": buecher.now(),
        "expires": int(time.time()) + SHARE_DAYS * 86400,
    }
    table.put_item(Item={k: v for k, v in item.items() if v is not None})


def shares(sub):
    """Meine Blasen, neueste zuerst. Abgelaufene filtert der Code, DynamoDB löscht sie später per TTL."""
    now = int(time.time())
    items = [i for i in query_all(f"USER#{sub}", "SHARE#") if int(i["expires"]) > now]
    return [
        {
            "id": i["SK"].removeprefix("SHARE#"),
            "from": i["from"],
            "name": i["name"],
            "avatar": avatar_of(i["from"]),
            "kind": i["kind"],
            "bookId": i["bookId"],
            "book": i["book"],
            "rating": buecher.stars(i),
            "at": i["at"],
        }
        for i in reversed(items)
    ]


def dismiss(sub, share_id):
    table.delete_item(Key=user_key(sub, f"SHARE#{share_id}"))


def heart(sub, share_id):
    """Herz zurück: der Teilende bekommt eine eigene Blase, meine verschwindet."""
    item = get(user_key(sub, f"SHARE#{share_id}"))
    if item is None or item["kind"] == "herz":
        return False
    if is_friend(sub, item["from"]):
        put_share(item["from"], sub, "herz", item["bookId"], item["book"])
    dismiss(sub, share_id)
    return True


# ---------- Konto löschen ----------


def delete_account(sub):
    """Alle Daten dieser Person weg: eigene Einträge, Name, Einladungen, Gegenseiten bei Freunden und Anfragen,
    an Freunde geteilte Blasen. Cognito-Konto löscht api.me_delete danach."""
    mine = query_all(f"USER#{sub}")
    profile = get(user_key(sub, "PROFILE"))
    keys = [{"PK": i["PK"], "SK": i["SK"]} for i in mine]
    if profile:
        keys.append({"PK": f"NAME#{profile['name'].lower()}", "SK": "NAME"})
    other_side = {"FRIEND#": "FRIEND#", "REQ_IN#": "REQ_OUT#", "REQ_OUT#": "REQ_IN#"}
    for i in mine:
        for prefix, back in other_side.items():
            if i["SK"].startswith(prefix):
                other = i["SK"].removeprefix(prefix)
                keys.append(user_key(other, f"{back}{sub}"))
                if prefix == "FRIEND#":
                    keys += [user_key(other, s["SK"]) for s in query_all(f"USER#{other}", "SHARE#") if s["from"] == sub]
    kwargs = {"FilterExpression": Attr("by").eq(sub) & Attr("SK").eq("INVITE")}
    while True:
        resp = table.scan(**kwargs)
        keys += [{"PK": i["PK"], "SK": i["SK"]} for i in resp["Items"]]
        if "LastEvaluatedKey" not in resp:
            break
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
    with table.batch_writer(overwrite_by_pkeys=["PK", "SK"]) as batch:
        for k in keys:
            batch.delete_item(Key=k)
