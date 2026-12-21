"""Cognito Pre-Sign-up: Registrieren nur mit gültigem Einladungslink und erlaubtem Benutzernamen.

Die App schickt den Code als ValidationData "invite". Kein MFA, keine Mail-Bestätigung: das Konto ist sofort aktiv,
die Mail gilt als bestätigt (für „Passwort vergessen“). Nutzen kann es die App erst nach Freigabe (freunde.approve).
"""

import time

import freunde


def handler(event, context):
    req = event.get("request") or {}
    code = (req.get("validationData") or {}).get("invite")
    if not freunde.invite_owner(code):
        raise ValueError("Einladungslink ungültig")
    if not freunde.NAME_RE.fullmatch(event.get("userName", "")):
        raise ValueError("Benutzername: 3 bis 20 Zeichen aus a-z, 0-9, Punkt und Unterstrich")
    # Merker für das erste Laden: Konto wartet dann auf Freigabe (freunde.ensure_profile)
    item = freunde.get({"PK": f"INVITE#{code}", "SK": "INVITE"})
    freunde.table.put_item(
        Item={
            "PK": f"SIGNUP#{event['userName'].lower()}",
            "SK": "SIGNUP",
            "by": item["by"] if item else "",
            "expires": int(time.time()) + 86400,
        }
    )
    event.setdefault("response", {})
    event["response"]["autoConfirmUser"] = True
    event["response"]["autoVerifyEmail"] = "email" in (req.get("userAttributes") or {})
    return event
