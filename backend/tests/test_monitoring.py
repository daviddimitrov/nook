from datetime import datetime
from decimal import Decimal

import buecher
import empfehlungen
import monitoring
from conftest import call

NOW = datetime(2026, 12, 27, 9, 0)


def meta(db, sub, **fields):
    db.put_item(Item={"PK": f"USER#{sub}", "SK": "REC_META", "v": empfehlungen.REC_V, **fields})


def test_nur_fuer_admin(profile):
    assert call("GET", "/api/monitoring")[0] == 403
    code, out = call("GET", "/api/monitoring", sub="m", name="MoonBoy")
    assert code == 200
    assert (out["users"], out["last"], out["failed"], out["usd"], out["maxUsd"]) == (2, None, [], 0, 10)


def test_nutzer_laeufe_und_naechster(db, monkeypatch):
    monkeypatch.setattr(buecher, "today", lambda: "2026-12-27")
    monkeypatch.setattr(monitoring, "server_errors", lambda now: 3)
    for sub, name in (("a", "judith"), ("b", "tom"), ("c", "maxi"), ("d", "lena")):
        call("GET", "/api/me", sub=sub, name=name)
        call("GET", "/api/me", sub=sub, name=name)  # erst ab dem zweiten Aufruf gibt es das Profil schon
    db.update_item(
        Key={"PK": "USER#b", "SK": "PROFILE"},
        UpdateExpression="SET seen = :d",
        ExpressionAttributeValues={":d": "2026-12-20"},
    )
    db.update_item(
        Key={"PK": "USER#d", "SK": "PROFILE"},
        UpdateExpression="SET pending = :t",
        ExpressionAttributeValues={":t": True},
    )
    meta(db, "a", started_at="2026-12-26T14:20:00", done_at="2026-12-26T14:21:36", stats={"count": 33})
    meta(db, "b", started_at="2026-11-29T02:00:00", done_at="2026-11-29T02:03:00")
    meta(db, "c", started_at="2026-12-27T02:00:00", done_at="2026-12-01T02:00:00", error="HTTP Error 429")
    meta(db, "d", started_at="2026-12-27T08:55:00", done_at="2026-12-10T02:00:00")  # läuft gerade: kein Fehler
    out = monitoring.status(NOW)
    assert (out["users"], out["active"], out["errors"]) == (3, 2, 3)
    assert out["last"] == {"name": "judith", "at": "2026-12-26T14:21:36", "count": 33}
    assert out["failed"] == [{"name": "maxi", "at": "2026-12-27T02:00:00", "error": "HTTP Error 429"}]
    assert out["next"] == {"name": "tom", "at": "2026-12-29T02:00:00"}  # 30 Tage nach dem 29.11.
    assert monitoring.status(datetime(2026, 12, 27, 9, 30))["failed"][1]["error"].startswith("Abgebrochen")


def test_naechster_lauf_vor_zwei_uhr_heute_und_testkonto_zuerst():
    people = [("tom", {}), ("MoonBoy", {})]
    assert monitoring.next_run(people, datetime(2026, 12, 27, 1)) == {"name": "MoonBoy", "at": "2026-12-27T02:00:00"}
    assert monitoring.next_run([], NOW) is None


def test_serverfehler_summe_und_ausfall(monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "api")
    monkeypatch.setenv("MONITOR_FUNCTIONS", "recs,session")

    class Fake:
        def get_metric_data(self, MetricDataQueries, **kw):
            assert len(MetricDataQueries) == 3
            return {"MetricDataResults": [{"Values": [1.0, 2.0]}, {"Values": []}, {"Values": [1.0]}]}

    monkeypatch.setattr(monitoring, "cloudwatch", Fake())
    assert monitoring.server_errors(NOW) == 4

    def kaputt(**kw):
        raise monitoring.BotoCoreError

    monkeypatch.setattr(Fake, "get_metric_data", lambda self, **kw: kaputt())
    assert monitoring.server_errors(NOW) is None


def test_haiku_kosten_zaehlen_mit_dem_preis_des_modells(db):
    out = {"usage": {"inputTokens": 1_000_000, "outputTokens": 1_000_000}}
    buecher.haiku_cost(buecher.MODELS[0], out)
    buecher.haiku_cost(buecher.MODELS[1], out)
    buecher.haiku_cost(buecher.MODELS[0], {})
    item = db.get_item(Key={"PK": "COST", "SK": buecher.today()[:7]})["Item"]
    assert item["usd"] == Decimal("7.26")
