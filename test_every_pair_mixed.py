"""Every-pair alerts: different candle sizes in one form work, ALLOLYMP accepts 30-second candles and finishes its scan inside the short candle."""
import json, os, sys, tempfile, time
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("OLYMP_ACCESS_TOKEN", "t")
os.environ.setdefault("OLYMP_PAIRS", "AAA_OTC,BBB_OTC")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app, candles as cdl  # noqa: E402
SENT = []
app.notify = lambda title, body, tags="", loud=True, image=None: (SENT.append((title, body)), True)[1]


def add(symbol, tf, rule, last):
    with app.db() as c:
        c.execute("DELETE FROM alerts")
        c.execute("INSERT INTO alerts(symbol,kind,target,window_min,repeat,note,created,pattern,timeframe,last_candle,rule,split) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (symbol, "candle", 0, 60, 1, "", 0, "custom", tf, last, json.dumps(rule), 0))


def feed(sec, exp, n=140):
    cs = [(exp - sec * (n - 1 - i), 1.0, 1.001, 0.999, 1.0, 5) for i in range(n)]
    cs[-3] = (cs[-3][0], 1.0, 1.0, 0.99, 0.995, 5)    # first half of the red 60 s candle
    cs[-2] = (cs[-2][0], 0.995, 0.996, 0.97, 0.98, 5)  # second half: the 60 s candle is red overall
    cs[-1] = (float(exp), 0.98, 1.03, 0.978, 1.02, 5)  # green 30 s candle
    return cs


def test_olymp_every_pair_30s_scan_with_mixed_sizes():
    SENT.clear()
    now = time.time() // 60 * 60 + 34         # 4 s after a 30-second candle closed, on the moment a 60 s candle has just closed too (:30 -> exp is a whole minute)
    exp = int(now) // 30 * 30 - 30
    rule = cdl.clean_rule({"steps": [{"mult": 2, "color": "red"}, {"color": "green"}]})   # a 60 s red candle then a 30 s green one
    add("ALLOLYMP", "30s", rule, exp - 30)
    asked = []
    app.scan_candles = lambda sym, tf, need=0: (asked.append((sym, tf, need)), feed(30, exp))[1]
    app.scan_all(now)
    assert asked and all(t == "30s" and n >= cdl.base_needed(rule) for _, t, n in asked), asked
    assert len(SENT) == 2 and SENT[1][0].startswith("OLYMP:BBB_OTC") and "OLYMP:AAA_OTC" in SENT[0][1] and "OLYMP:BBB_OTC" in SENT[0][1], SENT


def test_validation_accepts_30s_for_olymp_only():
    from fastapi.testclient import TestClient
    cl = TestClient(app.app)
    body = lambda sym, tf: {"symbol": sym, "kind": "candle", "pattern": "custom", "timeframe": tf, "rule": {"steps": [{"mult": 2, "color": "red"}, {"color": "green"}]}}
    assert cl.post("/api/alerts", json=body("ALLOLYMP", "30s")).status_code == 200
    app.OANDA_TOKEN = "x"
    r = cl.post("/api/alerts", json=body("ALLFOREX", "30s"))
    assert r.status_code == 400
    assert cl.post("/api/alerts", json=body("ALLFOREX", "5m")).status_code == 200


if __name__ == "__main__":
    test_olymp_every_pair_30s_scan_with_mixed_sizes(); print("PASS scan")
    test_validation_accepts_30s_for_olymp_only(); print("PASS validation")
