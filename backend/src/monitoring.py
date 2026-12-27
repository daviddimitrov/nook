"""Monitoring für den Admin: Nutzer, Bedrock-Kosten, Empfehlungs-Läufe, Serverfehler."""

import os
from datetime import UTC, date, datetime, timedelta

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

import buecher
import empfehlungen
import freunde

ACTIVE_DAYS = 7
RUN_HOUR = 2  # UTC, wie die Regel RecsNightly im Stack
RUN_LIMIT = timedelta(minutes=15)  # Zeitlimit der RecsFn: danach läuft sicher nichts mehr

cloudwatch = boto3.client("cloudwatch", config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 2}))


def server_errors(now):
    """Abstürze und Zeitlimits der Lambdas in den letzten 24 Stunden. None, wenn CloudWatch nicht antwortet."""
    names = [os.environ.get("AWS_LAMBDA_FUNCTION_NAME", ""), *os.environ.get("MONITOR_FUNCTIONS", "").split(",")]
    metric = lambda name: {  # noqa: E731
        "Namespace": "AWS/Lambda",
        "MetricName": "Errors",
        "Dimensions": [{"Name": "FunctionName", "Value": name}],
    }
    try:
        out = cloudwatch.get_metric_data(
            MetricDataQueries=[
                {"Id": f"m{n}", "MetricStat": {"Metric": metric(name), "Period": 3600, "Stat": "Sum"}}
                for n, name in enumerate(names)
                if name
            ],
            StartTime=now - timedelta(days=1),
            EndTime=now,
        )
    except (BotoCoreError, ClientError) as e:
        print(f"CloudWatch: {e}")
        return None
    return int(sum(sum(r["Values"]) for r in out["MetricDataResults"]))


def failure(meta, now):
    """Grund, wenn der letzte Lauf nicht fertig wurde, sonst None."""
    started = meta.get("started_at") or ""
    if started <= (meta.get("done_at") or ""):
        return None
    if meta.get("error"):
        return meta["error"]
    return "Abgebrochen (Zeitlimit)" if now - datetime.fromisoformat(started) > RUN_LIMIT else None


def next_run(people, now):
    """Wen der Nachtlauf als Nächstes nimmt und wann (UTC), nach denselben Regeln wie empfehlungen.nightly."""
    first = now.date() + timedelta(days=now.hour >= RUN_HOUR)
    for n in range(empfehlungen.EVERY_DAYS + 1):
        night = first + timedelta(days=n)
        due = [(name, meta) for name, meta in people if empfehlungen.due(meta, night)]
        if due:
            name, _ = min(due, key=lambda p: empfehlungen.turn(*p))
            return {"name": name, "at": f"{night}T{RUN_HOUR:02d}:00:00"}
    return None


def status(now=None):
    now = now or datetime.now(UTC).replace(tzinfo=None)  # wie started_at und done_at: UTC ohne Zone
    get = lambda sub, sk: freunde.get(freunde.user_key(sub, sk)) or {}  # noqa: E731
    users = [(get(sub, "PROFILE"), get(sub, "REC_META")) for sub in empfehlungen.all_users("PROFILE")]
    people = [(p.get("name", ""), meta) for p, meta in users]
    active_from = (date.fromisoformat(buecher.today()) - timedelta(days=ACTIVE_DAYS - 1)).isoformat()
    members = [p for p, _ in users if not p.get("pending")]
    done = [(name, meta) for name, meta in people if meta.get("done_at")]
    name, last = max(done, key=lambda p: p[1]["done_at"], default=(None, None))
    return {
        "users": len(members),
        "active": sum(p.get("seen", "") >= active_from for p in members),
        "approvals": len(freunde.pending_list()),
        "usd": empfehlungen.spent(buecher.today()[:7]),
        "maxUsd": empfehlungen.MAX_USD,
        "last": last and {"name": name, "at": last["done_at"], "count": (last.get("stats") or {}).get("count", 0)},
        "next": next_run(people, now),
        "failed": [
            {"name": name, "at": meta["started_at"], "error": error}
            for name, meta in people
            if (error := failure(meta, now))
        ],
        "errors": server_errors(now),
    }
