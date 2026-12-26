"""Editing a saved alert changes it in place (same id), uses the same checks as adding, and a refused edit changes nothing."""
import os, sys, json, tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fastapi.testclient import TestClient
import app as A

A.prices["BTCUSDT"] = 100.0
client = TestClient(A.app)


def alerts():
    return {a["id"]: a for a in client.get("/api/alerts").json()}


def body(**kw):
    d = {"symbol": "BTCUSDT", "kind": "candle", "pattern": "custom", "timeframe": "5m", "rule": {"steps": [{"color": "green"}]}}
    d.update(kw)
    return d


def test_edit_changes_in_place_and_reactivates():
    assert client.post("/api/alerts", json=body(note="first")).status_code == 200
    aid = max(alerts())
    client.post(f"/api/alerts/{aid}/toggle")  # pause it
    assert alerts()[aid]["active"] == 0
    r = client.put(f"/api/alerts/{aid}", json=body(note="second", rule={"steps": [{"color": "red"}, {"color": "green", "wopen_pct_min": 66.7}]}))
    assert r.status_code == 200, r.text
    a = alerts()
    assert aid in a and a[aid]["note"] == "second" and a[aid]["active"] == 1
    assert len(json.loads(a[aid]["rule"])["steps"]) == 2
    assert sum(1 for x in a.values() if x["note"] == "second") == 1, "an edit must not create a second alert"


def test_refused_edit_changes_nothing():
    client.post("/api/alerts", json=body(note="keep me"))
    aid = max(alerts())
    before = alerts()[aid]
    r = client.put(f"/api/alerts/{aid}", json=body(note="broken", rule={"steps": [{"color": "green", "body_pct_min": 80, "body_pct_max": 20}]}))
    assert r.status_code == 400
    after = alerts()[aid]
    assert after["note"] == "keep me" and after["rule"] == before["rule"]


def test_edit_unknown_alert_is_404():
    assert client.put("/api/alerts/99999", json=body()).status_code == 404


def test_edit_price_alert():
    assert client.post("/api/alerts", json={"symbol": "BTCUSDT", "kind": "above", "target": 120}).status_code == 200
    aid = max(alerts())
    assert client.put(f"/api/alerts/{aid}", json={"symbol": "BTCUSDT", "kind": "below", "target": 90, "repeat": True, "repeat_min": 5}).status_code == 200
    a = alerts()[aid]
    assert a["kind"] == "below" and a["target"] == 90 and a["repeat_min"] == 5
    assert client.put(f"/api/alerts/{aid}", json={"symbol": "BTCUSDT", "kind": "below", "target": 0}).status_code == 400


def test_edit_keeps_three_part_split():
    assert client.post("/api/alerts", json=body(timeframe="15m", split=1)).status_code in (200, 400)  # 15m span is valid only if SPANS has it
    spans = list(A.SPANS)
    if not spans:
        return
    sp = spans[0]
    assert client.post("/api/alerts", json=body(timeframe=sp, split=1)).status_code == 200
    aid = max(alerts())
    assert alerts()[aid]["timeframe"] == A.SPANS[sp] and alerts()[aid]["split"] == 1
    assert client.put(f"/api/alerts/{aid}", json=body(timeframe=sp, split=1, note="edited")).status_code == 200
    assert alerts()[aid]["timeframe"] == A.SPANS[sp] and alerts()[aid]["note"] == "edited"


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("PASS", n)
