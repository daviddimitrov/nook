"""Einmaliger Umzug der Bücher aus Quarto. NOOK_IMPORT: "nookname=quartoname" (mehrere mit Komma).

Beim ersten Laden der Bücher kopiert Nook alle BOOK#-Einträge des Quarto-Profils mit diesem Namen in die eigene
Tabelle (gleiche IDs, also auch Lesedauer, Krone, frühere Lesungen). Quarto wird nur gelesen.
"""

import os

import boto3
from boto3.dynamodb.conditions import Attr, Key

from db import table

MARKER = "IMPORT#quarto"


def mapping():
    pairs = (p.split("=", 1) for p in os.environ.get("NOOK_IMPORT", "").split(",") if "=" in p)
    return {a.strip().lower(): b.strip().lower() for a, b in pairs}


def quarto_table():
    return boto3.resource("dynamodb").Table(os.environ.get("QUARTO_TABLE", "quarto"))


def quarto_user(qt, name):
    kwargs = {"FilterExpression": Attr("SK").eq("PROFILE")}
    while True:
        resp = qt.scan(**kwargs)
        hit = next((p for p in resp["Items"] if str(p.get("name", "")).lower() == name), None)
        if hit or "LastEvaluatedKey" not in resp:
            return hit and hit["PK"]
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


def run(sub, name):
    """True, wenn gerade importiert wurde."""
    source = mapping().get(name.lower())
    if not source or table.get_item(Key={"PK": f"USER#{sub}", "SK": MARKER}).get("Item"):
        return False
    qt = quarto_table()
    pk = quarto_user(qt, source)
    if not pk:
        print(f"Umzug: kein Quarto-Profil {source}")
        return False
    kwargs = {"KeyConditionExpression": Key("PK").eq(pk) & Key("SK").begins_with("BOOK#")}
    count = 0
    while True:
        resp = qt.query(**kwargs)
        for item in resp["Items"]:
            table.put_item(Item={**item, "PK": f"USER#{sub}"})
            count += 1
        if "LastEvaluatedKey" not in resp:
            break
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
    table.put_item(Item={"PK": f"USER#{sub}", "SK": MARKER, "from": source, "count": count})
    print(f"Umzug: {count} Bücher von {source}")
    return True
