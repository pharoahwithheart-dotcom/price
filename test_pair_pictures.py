"""Every-pair alarm: each matching pair gets its own picture (one notification holds one image, so the first rides on the main alarm and each other pair follows as its own quiet notification)."""
import os, sys, tempfile, time, json
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp()); os.environ.setdefault("OLYMP_ACCESS_TOKEN", "t"); os.environ.setdefault("OLYMP_PAIRS", "AAA_OTC,BBB_OTC,CCC_OTC,DDD_OTC")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app, candles as cdl
time.sleep = lambda s: None
SENT = []
app.notify = lambda title, body, tags="", loud=True, image=None, name="": (SENT.append(dict(title=title, body=body, loud=loud, image=image, name=name)), True)[1]


def feed(exp, close, n=80):
    cs = [(exp - 300 * (n - 1 - i), 1.0, 1.01, 0.99, 1.0, 5) for i in range(n)]
    cs[-1] = (float(exp), 1.0, 1.0 + close, 0.99, 1.0 + close / 2, 5)  # a green candle, a different size per pair
    return cs


def test_each_pair_gets_its_picture():
    now = time.time() // 300 * 300 + 20; exp = int(now) // 300 * 300 - 300
    rule = cdl.clean_rule({"color": "green"})
    with app.db() as c:
        c.execute("DELETE FROM alerts")
        c.execute("INSERT INTO alerts(symbol,kind,target,window_min,repeat,note,created,pattern,timeframe,last_candle,rule,split,name) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  ("ALLOLYMP", "candle", 0, 60, 0, "", 0, "custom", "5m", exp - 300, json.dumps(rule), 0, "Green ones"))
    size = {"OLYMP:AAA_OTC": 0.02, "OLYMP:BBB_OTC": 0.05, "OLYMP:CCC_OTC": 0.08, "OLYMP:DDD_OTC": 0.11}
    app.scan_candles = lambda sym, tf, need=0: feed(exp, size[sym])
    app.scan_all(now)
    assert len(SENT) == 4, [s["title"] for s in SENT]
    main, rest = SENT[0], SENT[1:]
    assert main["loud"] and main["image"][:4] == b"\x89PNG" and "4 Olymp Trade signals" in main["title"]
    for s, sym in zip(rest, ("BBB", "CCC", "DDD")):
        assert not s["loud"] and sym in s["title"] and s["image"][:4] == b"\x89PNG" and s["name"] == "Green ones", s["title"]
    assert len({main["image"], *[s["image"] for s in rest]}) == 4, "four different pictures"
    SENT.clear()
    app.PICS_MAX = 2   # the cap
    with app.db() as c:
        c.execute("UPDATE alerts SET active=1, last_candle=?", (exp - 300,))
    app.scan_all(now)
    assert len(SENT) == 2, [s["title"] for s in SENT]


if __name__ == "__main__":
    test_each_pair_gets_its_picture(); print("ok")
