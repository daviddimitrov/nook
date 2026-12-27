"""HTTP API von Purl. Alle Routen unter /api, Login per Cognito-JWT (außer GET /api/invite/{code})."""

import base64
import json
import os
import re
import urllib.error
from decimal import Decimal

from botocore.exceptions import ClientError

import buecher
import empfehlungen
import freunde
import goodreads
import monitoring
import push
import regal
import session
import suche
import umzug
import werke
import willkommen
from db import table


def claims(event):
    return ((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt", {}).get("claims") or {}


def body_of(event):
    try:
        body = json.loads(event.get("body") or "{}")
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


# ---------- Bücher ----------


def books_list(me, p, q, body):
    umzug.run(me["sub"], me["name"])
    return 200, buecher.list_books(me["sub"])


def books_search(me, p, q, body):
    query = (q.get("q") or "").strip()
    try:
        seite = q.get("seite") or "0"
        page = min(int(seite), 10) if seite.isdigit() else 0
        return 200, suche.search(query, q.get("ausgaben") == "1", page) if len(query) >= 2 else []
    except urllib.error.HTTPError as e:
        print(f"Google Books {e.code}: {e.read()[:300]!r}")
        return 502, {"message": f"Die Büchersuche antwortet gerade nicht (Fehler {e.code})"}
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"Google Books: {e}")
        return 502, {"message": "Die Büchersuche antwortet gerade nicht"}


def books_isbn(me, p, q, body):
    try:
        return 200, suche.by_isbn(q.get("code"))
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"Google Books ISBN: {e}")
        return 502, {"message": "Die Büchersuche antwortet gerade nicht"}


def books_scan(me, p, q, body):
    """Cover-Foto (JPEG, base64): Haiku liest Titel und Autor, dann normale Suche. 429 bei erreichtem Monatsdeckel."""
    try:
        image = base64.b64decode(str(body.get("image") or ""), validate=True)
    except ValueError:
        return 400, {"message": "Bild fehlt"}
    if not image or len(image) > 4_000_000:
        return 400, {"message": "Bild fehlt oder zu groß"}
    month = buecher.today()[:7]
    text = empfehlungen.claude(
        'Das Foto zeigt ein Buchcover. Antworte nur mit JSON: {"title": "...", "author": "..."} '
        "(Felder null, wenn nicht lesbar).",
        month,
        image,
    )
    if text is None:
        return 429, {"message": "Cover-Erkennung gerade nicht verfügbar. Bitte per Barcode oder Titel suchen."}
    found = re.search(r"\{.*\}", text, re.S)
    try:
        data = json.loads(found.group(0)) if found else {}
    except ValueError:
        data = {}
    title = str((data or {}).get("title") or "").strip()
    if not title:
        return 200, []
    try:
        return 200, suche.search(f"{title} {(data.get('author') or '')}".strip())
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"Google Books: {e}")
        return 502, {"message": "Die Büchersuche antwortet gerade nicht"}


def jpeg(value):
    try:
        data = base64.b64decode(str(value or ""), validate=True)
    except ValueError:
        return None
    return data if 0 < len(data) <= 4_000_000 else None


def regal_foto(me, p, q, body):
    image = jpeg(body.get("image"))
    if not image:
        return 400, {"message": "Bild fehlt oder zu groß"}
    books = regal.read_photo(image)
    if books is None:
        return 429, {"message": "Regal-Erkennung gerade nicht verfügbar. Bitte später oder per Titel suchen."}
    return 200, books


def regal_list(me, p, q, body):
    return 200, regal.list_items(me["sub"])


def regal_add(me, p, q, body):
    return 201, regal.add(me["sub"], body.get("items"))


def regal_update(me, p, q, body):
    item = regal.update(me["sub"], p["id"], body)
    return (200, item) if item else (404, {"message": "Nicht gefunden"})


def regal_drop(me, p, q, body):
    regal.drop(me["sub"])
    return 204, None


def goodreads_import(me, p, q, body):
    return 200, goodreads.run(me["sub"], body.get("rows"))


def regal_finish(me, p, q, body):
    return 200, {"imported": regal.finish(me["sub"])}


def books_blurb(me, p, q, body):
    title, author = (q.get("title") or "").strip()[:200], (q.get("author") or "").strip()[:200]
    if not title:
        return 400, {"message": "title nötig"}
    return 200, {"blurb": werke.blurb_for(q.get("id"), title, author)}


def books_cover(me, p, q, body):
    try:
        data = buecher.cover_data(q.get("url"))
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"Cover laden: {e}")
        return 502, {"message": "Cover nicht erreichbar"}
    return (200, {"data": data}) if data else (400, {"message": "Nur Cover von Google Books oder Open Library"})


def books_together(me, p, q, body):
    year = str(q.get("year") or "")
    if year != "alle" and not year.isdigit():
        return 400, {"message": "year nötig (Jahr oder alle)"}
    return 200, freunde.together(me["sub"], None if year == "alle" else int(year))


def books_add(me, p, q, body):
    book = buecher.add(me["sub"], body)
    return (201, book) if book else (400, {"message": "googleId und status merk oder lese nötig"})


def welcome_books(me, p, q, body):
    genres = [g for g in str(q.get("genres") or "").split("|") if g in willkommen.BOOKS]
    if not genres:
        return 400, {"message": "genres nötig (mit | getrennt)"}
    start, n = str(q.get("ab") or "0"), str(q.get("n") or "30")
    if not (start.isdigit() and n.isdigit() and 0 < int(n) <= 40):
        return 400, {"message": "ab: Zahl, n: 1 bis 40"}
    out = willkommen.books(genres, int(start), int(n))
    return (200, out) if out else (503, {"message": "Die Büchersuche antwortet gerade nicht, bitte später noch mal"})


def books_update(me, p, q, body):
    book = buecher.update(me["sub"], p["id"], body)
    return (200, book) if book else (404, {"message": "Nicht gefunden"})


def books_delete(me, p, q, body):
    buecher.delete_book(me["sub"], p["id"])
    return 204, None


def notes_all(me, p, q, body):
    return 200, buecher.notes(me["sub"])


def notes_list(me, p, q, body):
    return 200, buecher.notes(me["sub"], p["id"])


def note_photo(me, p, q, body):
    """Foto oder Screenshot (JPEG, base64): Haiku liest Text und Seitenzahl. Das Bild wird nicht gespeichert."""
    image = jpeg(body.get("image"))
    if not image:
        return 400, {"message": "Bild fehlt oder zu groß"}
    answer = empfehlungen.claude(buecher.QUOTE_PROMPT, buecher.today()[:7], image, max_tokens=2500)
    if answer is None:
        return 429, {"message": "Texterkennung gerade nicht verfügbar. Bitte später versuchen oder abtippen."}
    return 200, buecher.read_quote(answer)


def note_save(me, p, q, body):
    note = buecher.save_note(me["sub"], p["id"], p["note"], body)
    return (200, note) if note else (404, {"message": "Nicht gefunden"})


def note_delete(me, p, q, body):
    buecher.delete_note(me["sub"], p["id"], p["note"])
    return 204, None


# ---------- Empfehlungen ----------


def recs_list(me, p, q, body):
    return 200, empfehlungen.recs(me["sub"])


def recs_run(me, p, q, body):
    """Letzter Lauf (Kosten, Modell, Anzahl) für die Admin-Seite."""
    meta = table.get_item(Key={"PK": f"USER#{me['sub']}", "SK": "REC_META"}).get("Item") or {}
    return 200, {"at": meta.get("done_at"), "error": meta.get("error"), "stats": meta.get("stats") or {}}


def rec_take(me, p, q, body):
    book = empfehlungen.take(me["sub"], p["id"])
    return (200, book) if book else (404, {"message": "Nicht gefunden"})


def rec_reject(me, p, q, body):
    return (204, None) if empfehlungen.reject(me["sub"], p["id"]) else (404, {"message": "Nicht gefunden"})


# ---------- Ich, Freunde, Teilen ----------


def me_get(me, p, q, body):
    profile = table.get_item(Key={"PK": f"USER#{me['sub']}", "SK": "PROFILE"}).get("Item") or {}
    out = {"name": me["name"], "avatar": freunde.avatar_of(me["sub"]), "recGenres": profile.get("rec_genres", {})}
    if me["pending"]:
        out["pending"] = True
    if freunde.is_admin(me["name"]):
        out["freigaben"] = len(freunde.pending_list())
    return 200, out


def me_put(me, p, q, body):
    if "recGenres" in body:  # Genres für Empfehlungen: love = Lieblingsgenre, no = nie empfehlen
        genres = body["recGenres"]
        if not isinstance(genres, dict) or any(
            g not in buecher.GENRE_LIST or v not in ("love", "no") for g, v in genres.items()
        ):
            return 400, {"message": "recGenres: Genre -> love oder no"}
        table.update_item(
            Key={"PK": f"USER#{me['sub']}", "SK": "PROFILE"},
            UpdateExpression="SET rec_genres = :g",
            ExpressionAttributeValues={":g": genres},
        )
    if "avatar" in body:
        freunde.set_avatar(me["sub"], body.get("avatar"))
    return 204, None


def me_delete(me, p, q, body):
    """Konto löschen: erst Passwort bei Cognito prüfen, dann Daten, zuletzt das Cognito-Konto (mit dessen Token)."""
    password = body.get("password")
    if not isinstance(password, str) or not password:
        return 400, {"message": "Passwort nötig"}
    try:
        result = session.cognito().initiate_auth(
            AuthFlow="USER_PASSWORD_AUTH",
            ClientId=session.CLIENT_ID,
            AuthParameters={"USERNAME": me["name"].lower(), "PASSWORD": password},
        )["AuthenticationResult"]
    except Exception as e:
        if session.rejected(e):
            return 403, {"message": "Passwort falsch"}
        raise
    freunde.delete_account(me["sub"])
    session.cognito().delete_user(AccessToken=result["AccessToken"])
    return 204, None


def approvals_list(me, p, q, body):
    return (200, freunde.pending_list()) if freunde.is_admin(me["name"]) else (403, {"message": "Nur für Admin"})


def approval_yes(me, p, q, body):
    if not freunde.is_admin(me["name"]):
        return 403, {"message": "Nur für Admin"}
    freunde.approve(p["id"])
    return 204, None


def approval_no(me, p, q, body):
    """Ablehnen: Daten und Cognito-Konto löschen, ohne Nachricht an die Person."""
    if not freunde.is_admin(me["name"]):
        return 403, {"message": "Nur für Admin"}
    name = freunde.reject(p["id"])
    try:
        session.cognito().admin_delete_user(UserPoolId=os.environ["USER_POOL_ID"], Username=name)
    except ClientError as e:
        if e.response["Error"]["Code"] != "UserNotFoundException":
            raise
    return 204, None


def monitoring_get(me, p, q, body):
    return (200, monitoring.status()) if freunde.is_admin(me["name"]) else (403, {"message": "Nur für Admin"})


def invite_new(me, p, q, body):
    return 200, {"invite": freunde.invite_code(me["sub"])}


def invite_check(me, p, q, body):
    name = freunde.invite_owner(p["code"])
    return (200, {"name": name}) if name else (404, {"message": "Einladungslink ungültig"})


def user_search(me, p, q, body):
    hit = freunde.find(me["sub"], q.get("name") or "")
    return (200, hit) if hit else (404, {"message": "Niemand mit diesem Namen"})


def friends_list(me, p, q, body):
    return 200, freunde.friends(me["sub"])


def friend_common(me, p, q, body):
    books = freunde.common_books(me["sub"], p["id"])
    return (200, books) if books is not None else (404, {"message": "Kein Freund"})


def book_friends(me, p, q, body):
    out = freunde.friends_rating(me["sub"], p["id"])
    return (200, out) if out is not None else (404, {"message": "Buch nicht gefunden"})


def friend_dna(me, p, q, body):
    books = freunde.profile_books(me["sub"], p["id"])
    return (200, books) if books is not None else (404, {"message": "Kein Freund"})


def friend_loved(me, p, q, body):
    books = freunde.loved_books(me["sub"], p["id"])
    return (200, books) if books is not None else (404, {"message": "Kein Freund"})


def friend_remove(me, p, q, body):
    freunde.remove(me["sub"], p["id"])
    return 204, None


def request_send(me, p, q, body):
    other = str(body.get("id") or "")
    state = freunde.send_request(me["sub"], other)
    if state == "out":
        push.notify(
            other,
            "Neue Freundschaftsanfrage",
            f"{freunde.name_of(me['sub'])} möchte mit dir befreundet sein.",
            "/#freunde",
            "anfrage",
        )
    else:
        push.notify(
            other,
            "Neue Freundschaft",
            f"{freunde.name_of(me['sub'])} und du seid jetzt befreundet.",
            "/#freunde",
            "freund",
        )
    return 200, {"state": state}


def request_accept(me, p, q, body):
    freunde.accept(me["sub"], p["id"])
    push.notify(
        p["id"],
        "Anfrage angenommen",
        f"{freunde.name_of(me['sub'])} und du seid jetzt befreundet.",
        "/#freunde",
        "freund",
    )
    return 204, None


def request_drop(me, p, q, body):
    freunde.drop_request(me["sub"], p["id"])
    return 204, None


def shares_list(me, p, q, body):
    return 200, freunde.shares(me["sub"])


def share_send(me, p, q, body):
    n = freunde.share(me["sub"], str(body.get("bookId") or ""), body.get("kind"), body.get("to"))
    if n is None:
        return 404, {"message": "Buch nicht gefunden"}
    book = freunde.get(buecher.key(me["sub"], str(body.get("bookId") or "")))
    for t in dict.fromkeys(map(str, body.get("to"))):
        push.notify(t, f"{freunde.name_of(me['sub'])} teilt ein Buch", book.get("title", ""), "/", "teilen")
    return 200, {"sent": n}


def share_dismiss(me, p, q, body):
    freunde.dismiss(me["sub"], p["id"])
    return 204, None


def share_heart(me, p, q, body):
    return (204, None) if freunde.heart(me["sub"], p["id"]) else (404, {"message": "Nicht gefunden"})


def push_key(me, p, q, body):
    return 200, {"key": push.vapid_keys()["publicKey"]}


def push_save(me, p, q, body):
    push.save_subscription(me["sub"], body)
    return 204, None


def push_drop(me, p, q, body):
    push.delete_subscription(me["sub"], str(body.get("endpoint") or ""))
    return 204, None


def push_test(me, p, q, body):
    return 200, {"sent": push.notify(me["sub"], "Purl", "Mitteilungen funktionieren.", "/", "test")}


ID = r"(?P<id>[\w.-]{1,100})"
NOTE = r"(?P<note>[\w-]{1,40})"
ROUTES = [
    ("GET", r"/api/books", books_list),
    ("POST", r"/api/books", books_add),
    ("GET", r"/api/books/search", books_search),
    ("GET", r"/api/books/isbn", books_isbn),
    ("POST", r"/api/books/scan", books_scan),
    ("GET", r"/api/books/cover", books_cover),
    ("GET", r"/api/blurb", books_blurb),
    ("POST", r"/api/regal/foto", regal_foto),
    ("POST", r"/api/regal/fertig", regal_finish),
    ("POST", r"/api/goodreads", goodreads_import),
    ("GET", r"/api/regal", regal_list),
    ("POST", r"/api/regal", regal_add),
    ("PUT", rf"/api/regal/{ID}", regal_update),
    ("DELETE", r"/api/regal", regal_drop),
    ("GET", r"/api/books/together", books_together),
    ("GET", r"/api/willkommen", welcome_books),
    ("GET", rf"/api/books/{ID}/friends", book_friends),
    ("PUT", rf"/api/books/{ID}", books_update),
    ("DELETE", rf"/api/books/{ID}", books_delete),
    ("GET", r"/api/notes", notes_all),
    ("POST", r"/api/notes/foto", note_photo),
    ("GET", rf"/api/books/{ID}/notes", notes_list),
    ("PUT", rf"/api/books/{ID}/notes/{NOTE}", note_save),
    ("DELETE", rf"/api/books/{ID}/notes/{NOTE}", note_delete),
    ("GET", r"/api/recs", recs_list),
    ("GET", r"/api/recs/lauf", recs_run),
    ("POST", rf"/api/recs/{ID}/merk", rec_take),
    ("POST", rf"/api/recs/{ID}/nein", rec_reject),
    ("GET", r"/api/me", me_get),
    ("PUT", r"/api/me", me_put),
    ("DELETE", r"/api/me", me_delete),
    ("GET", r"/api/freigaben", approvals_list),
    ("POST", rf"/api/freigaben/{ID}", approval_yes),
    ("DELETE", rf"/api/freigaben/{ID}", approval_no),
    ("GET", r"/api/monitoring", monitoring_get),
    ("POST", r"/api/invite", invite_new),
    ("GET", r"/api/invite/(?P<code>[\w-]{1,40})", invite_check),
    ("GET", r"/api/users", user_search),
    ("GET", r"/api/friends", friends_list),
    ("GET", rf"/api/friends/{ID}/common", friend_common),
    ("GET", rf"/api/friends/{ID}/dna", friend_dna),
    ("GET", rf"/api/friends/{ID}/loved", friend_loved),
    ("DELETE", rf"/api/friends/{ID}", friend_remove),
    ("POST", r"/api/requests", request_send),
    ("POST", rf"/api/requests/{ID}/accept", request_accept),
    ("DELETE", rf"/api/requests/{ID}", request_drop),
    ("GET", r"/api/shares", shares_list),
    ("POST", r"/api/shares", share_send),
    ("DELETE", rf"/api/shares/{ID}", share_dismiss),
    ("POST", rf"/api/shares/{ID}/heart", share_heart),
    ("GET", r"/api/push/key", push_key),
    ("POST", r"/api/push", push_save),
    ("DELETE", r"/api/push", push_drop),
    ("POST", r"/api/push/test", push_test),
]
PUBLIC = {invite_check}
WAITING = {me_get, me_put, me_delete}  # mehr darf ein Konto vor der Freigabe nicht


def default(o):
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    raise TypeError(type(o))


def respond(status, body):
    out = {"statusCode": status, "headers": {"Cache-Control": "no-store"}}
    if body is not None:
        out["headers"]["Content-Type"] = "application/json"
        out["body"] = json.dumps(body, default=default)
    return out


def handler(event, context):
    if "purge" in event:  # nur per Lambda-Invoke beim Deploy, HTTP-Events haben kein solches Feld
        freunde.purge(event["purge"])
        return {"ok": True}
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "")
    hits = ((fn, re.fullmatch(pattern, path)) for verb, pattern, fn in ROUTES if verb == method)
    found = next(((fn, m) for fn, m in hits if m), None)
    if not found:
        return respond(404, {"message": "Unbekannt"})
    fn, match = found
    c = claims(event)
    name = c.get("cognito:username") or c.get("username")
    pending = False
    try:
        pending = freunde.ensure_profile(c["sub"], name) if c.get("sub") and name else False
    except PermissionError:  # abgelehntes Konto mit noch gültigem Login
        name = None
    if fn not in PUBLIC and not (c.get("sub") and name):
        return respond(401, {"message": "Nicht angemeldet"})
    me = {"sub": c.get("sub"), "name": name, "pending": pending}
    if me["pending"] and fn not in WAITING:
        return respond(403, {"message": "Wartet auf Freigabe"})
    body = body_of(event)
    if body is None:
        return respond(400, {"message": "JSON-Objekt erwartet"})
    try:
        status, out = fn(me, match.groupdict(), event.get("queryStringParameters") or {}, body)
    except ValueError as e:
        status, out = 400, {"message": str(e)}
    return respond(status, out)
