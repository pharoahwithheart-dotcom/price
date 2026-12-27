"""Adding an Olymp Trade asset tries the typed spelling and the _OTC variant, keeps the one that works, and says what it tried when none does."""
import os, sys, tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fastapi.testclient import TestClient
import app as A, olymp

olymp.enabled = lambda: True
KNOWN = {"EURUSD", "LATAM_X", "GBPJPY_OTC", "ASIA_X", "NY2027_X"}
olymp.raw_candles = lambda asset, size, count=60, to=None: [[1, 1, 1, 1, 1, 1]] if asset in KNOWN else []
client = TestClient(A.app)


def test_otc_ending_is_tried_both_ways():
    r = client.post("/api/olymp-pairs", json={"name": "eurusd_otc"})
    assert r.status_code == 200 and r.json()["added"] == "EURUSD"
    r = client.post("/api/olymp-pairs", json={"name": "GBPJPY"})
    assert r.status_code == 200 and r.json()["added"] == "GBPJPY_OTC"


def test_names_with_spaces_and_unknown_names():
    assert client.post("/api/olymp-pairs", json={"name": "latam x"}).json()["added"] == "LATAM_X"
    r = client.post("/api/olymp-pairs", json={"name": "NOPE"})
    assert r.status_code == 400 and "NOPE" in r.json()["detail"] and "NOPE_OTC" in r.json()["detail"], "says what it tried"
    assert "NOPE" not in olymp.PAIRS and "NOPE_OTC" not in olymp.PAIRS


def test_composite_index_names_find_the_short_id():
    r = client.post("/api/olymp-pairs", json={"name": "Asia Composite Index"})
    assert r.status_code == 200 and r.json()["added"] == "ASIA_X", r.text
    r = client.post("/api/olymp-pairs", json={"name": "NOPE INDEX"})
    assert r.status_code == 400 and "F12" in r.json()["detail"], "tells the person how to find the real id"


def test_names_seen_on_olymp_map_to_their_ids():
    assert client.post("/api/olymp-pairs", json={"name": "Fresh Start 2027"}).json()["added"] == "NY2027_X"
    assert client.post("/api/olymp-pairs", json={"name": "ny2027_x"}).json()["added"] == "NY2027_X"


def test_alert_uses_the_spelling_that_worked():
    A.prices["EURUSD"] = 1.1
    r = client.post("/api/alerts", json={"symbol": "OLYMP:EURUSD_OTC", "kind": "candle", "pattern": "custom", "timeframe": "5m", "rule": {"steps": [{"color": "green"}]}})
    assert r.status_code == 200, r.text
    assert "OLYMP:EURUSD" in [a["symbol"] for a in client.get("/api/alerts").json()]


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("PASS", n)
