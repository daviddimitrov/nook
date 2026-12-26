"""Gemeinsame Fixtures: DynamoDB per moto, nichts geht ins Netz."""

import json
import os

os.environ.setdefault("AWS_DEFAULT_REGION", "eu-central-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")
os.environ["TABLE_NAME"] = "nook-test"

import boto3
import pytest
from moto import mock_aws

# Der Mock muss laufen, bevor die Module ihre DynamoDB-Ressource anlegen
_mock = mock_aws()
_mock.start()

import api
import db as dbmod
import werke

USER = "u1"
DNB = werke.dnb  # echte Funktion, die Fixture ersetzt sie sonst


def create(name):
    boto3.client("dynamodb").create_table(
        TableName=name,
        KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
        AttributeDefinitions=[
            {"AttributeName": "PK", "AttributeType": "S"},
            {"AttributeName": "SK", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )


@pytest.fixture(autouse=True)
def no_sources(monkeypatch):
    """DNB und Open Library antworten leer, bis ein Test etwas anderes einsetzt."""
    import buecher
    import suche

    monkeypatch.setattr(buecher, "work_key", lambda title, author: None)
    monkeypatch.setattr(buecher, "openlibrary_volumes", lambda **kw: [])
    monkeypatch.setattr(werke, "dnb", lambda cql, *a, **kw: [])
    suche.dnb.cache_clear()
    suche.openlibrary.cache_clear()


@pytest.fixture(autouse=True)
def db():
    create("nook-test")
    yield dbmod.table
    boto3.client("dynamodb").delete_table(TableName="nook-test")


@pytest.fixture
def profile(db):
    """Angemeldet als david (u1)."""
    call("GET", "/api/me")


def call(method, path, body=None, query=None, sub=USER, name="david", raw=None):
    """Ruft api.handler wie das HTTP-API mit Cognito-Claims auf."""
    event = {
        "rawPath": path,
        "body": raw if raw is not None else (json.dumps(body) if body is not None else None),
        "queryStringParameters": query,
        "requestContext": {
            "http": {"method": method},
            "authorizer": {"jwt": {"claims": {"sub": sub, "cognito:username": name}}} if sub else {},
        },
    }
    res = api.handler(event, None)
    return res["statusCode"], json.loads(res["body"]) if res.get("body") else None
