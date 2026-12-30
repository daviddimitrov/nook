"""Web Push (RFC 8291 aes128gcm, VAPID nach RFC 8292), nur mit cryptography.

Die VAPID-Schlüssel erzeugt die Lambda beim ersten Gebrauch und legt sie in der eigenen Tabelle ab.
"""

import base64
import functools
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

from botocore.exceptions import ClientError
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import buecher
import empfehlungen
from db import query_all, table

VAPID_SUB = os.environ.get("VAPID_SUB", "mailto:noreply@daviddimitrov.de")
VAPID_KEY = {"PK": "CONFIG", "SK": "VAPID"}


def b64u(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64u(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@functools.cache
def vapid_keys():
    """{"publicKey", "privateKey"}: aus der Tabelle, beim allerersten Mal neu erzeugt."""
    item = table.get_item(Key=VAPID_KEY).get("Item")
    if item is None:
        private = ec.generate_private_key(ec.SECP256R1())
        item = {
            **VAPID_KEY,
            "privateKey": b64u(private.private_numbers().private_value.to_bytes(32, "big")),
            "publicKey": b64u(
                private.public_key().public_bytes(
                    serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
                )
            ),
        }
        try:
            table.put_item(Item=item, ConditionExpression="attribute_not_exists(PK)")
        except ClientError as e:  # eine parallele Lambda war schneller
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            item = table.get_item(Key=VAPID_KEY)["Item"]
    return {"publicKey": item["publicKey"], "privateKey": item["privateKey"]}


def encrypt(p256dh, auth, payload):
    ua_public = unb64u(p256dh)
    as_private = ec.generate_private_key(ec.SECP256R1())
    as_public = as_private.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    shared = as_private.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public))
    ikm = HKDF(hashes.SHA256(), 32, salt=unb64u(auth), info=b"WebPush: info\x00" + ua_public + as_public).derive(shared)
    salt = os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, salt=salt, info=b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt=salt, info=b"Content-Encoding: nonce\x00").derive(ikm)
    ciphertext = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + (4096).to_bytes(4, "big") + bytes([len(as_public)]) + as_public + ciphertext


def vapid_header(endpoint):
    keys = vapid_keys()
    url = urllib.parse.urlparse(endpoint)
    claims = {"aud": f"{url.scheme}://{url.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": VAPID_SUB}
    signing_input = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode()) + "." + b64u(json.dumps(claims).encode())
    private = ec.derive_private_key(int.from_bytes(unb64u(keys["privateKey"]), "big"), ec.SECP256R1())
    r, s = decode_dss_signature(private.sign(signing_input.encode(), ec.ECDSA(hashes.SHA256())))
    jwt = signing_input + "." + b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={jwt}, k={keys['publicKey']}"


def send(subscription, message):
    """Schickt eine Nachricht an ein Abo. Gibt den HTTP-Status zurück."""
    if not subscription["endpoint"].startswith("https://"):
        raise ValueError("Push-Endpoint muss https sein")
    body = encrypt(subscription["keys"]["p256dh"], subscription["keys"]["auth"], json.dumps(message).encode())
    request = urllib.request.Request(  # noqa: S310 - Schema oben geprüft
        subscription["endpoint"],
        data=body,
        method="POST",
        headers={
            "Authorization": vapid_header(subscription["endpoint"]),
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": "43200",
            "Urgency": "high",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310 - Schema oben geprüft
            return response.status
    except urllib.error.HTTPError as e:
        print(f"Push {e.code}: {e.read()[:200]!r}")
        return e.code
    except OSError as e:
        print(f"Push Netzwerkfehler: {e}")
        return 0


# ---------- Abos ----------


def device_id(endpoint):
    return hashlib.sha256(endpoint.encode()).hexdigest()[:32]


def sub_key(user_id, endpoint):
    return {"PK": f"USER#{user_id}", "SK": "PUSH#" + device_id(endpoint)}


def valid(subscription):
    keys = subscription.get("keys") if isinstance(subscription, dict) else None
    return (
        isinstance(keys, dict)
        and isinstance(subscription.get("endpoint"), str)
        and subscription["endpoint"].startswith("https://")
        and isinstance(keys.get("p256dh"), str)
        and isinstance(keys.get("auth"), str)
    )


def save_subscription(user_id, subscription):
    if not valid(subscription):
        raise ValueError("Ungültiges Push-Abo")
    keys = subscription["keys"]
    table.put_item(
        Item={
            **sub_key(user_id, subscription["endpoint"]),
            "endpoint": subscription["endpoint"],
            "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]},
            "created": buecher.now(),
        }
    )


def delete_subscription(user_id, endpoint):
    table.delete_item(Key=sub_key(user_id, endpoint))


def notify(user_id, title, body, url="/", tag="nook"):
    """Mitteilung an alle Geräte einer Person. Tote Abos (404/410) werden gelöscht, Fehler nie weitergereicht."""
    sent = 0
    try:
        for item in query_all(f"USER#{user_id}", "PUSH#"):
            status = send(item, {"title": title, "body": body, "url": url, "tag": tag})
            if status in (404, 410):
                table.delete_item(Key={"PK": item["PK"], "SK": item["SK"]})
            elif 200 <= status < 300:
                sent += 1
    except Exception as e:  # eine Mitteilung darf die Aktion nie scheitern lassen
        print(f"Push-Fehler: {e!r}")
    return sent


# ---------- Jahresrückblick ----------


def read_in(books, year):
    """Hat im Jahr mindestens ein Buch fertig (bewertet oder abgebrochen), auch als frühere Lesung."""
    return any(
        (b["status"] == "gelesen" and buecher.stars(b) is not None and b.get("year") == year)
        or any(r.get("year") == year for r in b.get("reads", []))
        for b in books
    )


def new_year(event, context):
    """EventBridge, 31. Dezember: Mitteilung „Jahresrückblick ist da“ an alle, die dieses Jahr gelesen
    und alle Bücher mit Sternen bewertet haben."""
    year = int(buecher.today()[:4])
    # shortcut: Scan über die ganze Tabelle wie bei den Empfehlungen, reicht für wenige hundert Personen
    kwargs = {
        "FilterExpression": "SK = :p",
        "ExpressionAttributeValues": {":p": "PROFILE"},
        "ProjectionExpression": "PK",
    }
    subs = []
    while True:
        resp = table.scan(**kwargs)
        subs += [i["PK"].removeprefix("USER#") for i in resp["Items"]]
        if "LastEvaluatedKey" not in resp:
            break
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
    sent = 0
    for sub in subs:
        books = buecher.books_of(sub)
        if read_in(books, year) and not buecher.unrated(books):
            sent += notify(
                sub, f"Dein Jahr {year} in Büchern", "Der Jahresrückblick ist da. Schau ihn dir an!", tag="rueckblick"
            )
    print(f"Jahresrückblick: {sent} Mitteilungen an {len(subs)} Personen")
    return {"sent": sent}


# ---------- Neuerscheinungen ----------

RELEASE_DAYS = 7  # so lange holt der Lauf Verpasstes nach (Ausfall, Termin erst spät gefunden)


def release_day(published):
    """Ab wann ein Buch sicher da ist: der Tag selbst, bei nur bekanntem Monat der Erste danach, sonst None."""
    published = published or ""
    try:
        if len(published) == 7:
            return (date.fromisoformat(f"{published}-01") + timedelta(days=31)).replace(day=1)
        return date.fromisoformat(published) if len(published) == 10 else None
    except ValueError:
        return None


def just_out(book, today):
    """Merklisten-Buch, das beim Merken noch nicht erschienen war, jetzt da ist und noch nicht gemeldet wurde."""
    day = release_day(book.get("published"))
    return (
        book["status"] == "merk"
        and "out" not in book
        and day is not None
        and (book.get("added") or "") < day.isoformat()
        and today - timedelta(days=RELEASE_DAYS) < day <= today
    )


def releases(event, context):
    """Jeden Morgen um 9: Mitteilung und Blase für Bücher der Merkliste, die jetzt erschienen sind."""
    today = date.fromisoformat(buecher.today())
    found = sent = 0
    for sub in empfehlungen.all_users("PROFILE"):
        books = buecher.books_of(sub)
        buecher.fill_releases(books)  # verschobene Termine zuerst, sonst käme die Meldung zu früh
        new = [b for b in books if just_out(b, today)]
        if not new:
            continue
        for b in new:
            b["out"] = True
            buecher.save(b)
        found += len(new)
        titles = ", ".join(b["title"] for b in new)
        if len(new) > 1:
            sent += notify(sub, f"{len(new)} Bücher deiner Merkliste sind da", titles, tag="erschienen")
        else:
            when = "heute " if new[0]["published"] == today.isoformat() else ""
            sent += notify(sub, titles, f"Ist {when}erschienen", tag="erschienen")
    print(f"Neuerscheinungen: {found} Bücher, {sent} Mitteilungen")
    return {"found": found, "sent": sent}
