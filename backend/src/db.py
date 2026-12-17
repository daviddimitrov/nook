"""Eine DynamoDB-Tabelle für alles (PK/SK). Ein Client je Lambda-Instanz."""

import os

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config

table = boto3.resource("dynamodb", config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 3})).Table(
    os.environ.get("TABLE_NAME", "nook")
)


def query_all(pk, prefix=None):
    """Alle Einträge eines PK, optional nur SK mit diesem Anfang."""
    cond = Key("PK").eq(pk) & Key("SK").begins_with(prefix) if prefix else Key("PK").eq(pk)
    kwargs = {"KeyConditionExpression": cond}
    items = []
    while True:
        resp = table.query(**kwargs)
        items += resp["Items"]
        if "LastEvaluatedKey" not in resp:
            return items
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
