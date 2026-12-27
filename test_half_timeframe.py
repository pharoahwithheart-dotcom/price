"""2 min 30 sec candles (half of 5m), which Olymp Trade does not draw: built from its 5-second candles, aligned with the 5m candles, alertable, and drawn live."""
import os, sys, tempfile, time, random
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp()); os.environ.setdefault("OLYMP_ACCESS_TOKEN", "t")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olymp, candles as cdl, app

rng = random.Random(3)
NOW = time.time() // 5 * 5 + 2
START = int(NOW) // 900 * 900 - 5 * 4000          # 4000 five-second candles of history, the last one still forming
SERIES = {}
p = 100.0
for t in range(START, int(NOW) // 5 * 5 + 5, 5):
    o = p; c = o + rng.uniform(-.05, .05); SERIES[t] = (float(t), o, max(o, c) + .01, min(o, c) - .01, c, 1.0); p = c
calls = []


def fake_raw(asset, size, count=60, to=None):
    calls.append((size, count, to))
    if size != 5:  # Olymp serves 1m and 5m itself, forming candle included
        b = {}
        for t in sorted(SERIES):
            b.setdefault(t // size * size, []).append(SERIES[t])
        rows = [(float(k), g[0][1], max(x[2] for x in g), min(x[3] for x in g), g[-1][4], 1.0) for k, g in sorted(b.items())]
        return rows[-count:]
    ks = [t for t in sorted(SERIES) if to is None or t <= to]
    return [SERIES[t] for t in ks][-min(count, 600):]


olymp.raw_candles = fake_raw


def t_builds_150():
    cs = olymp.candles("X", 150)
    assert len(cs) >= 20 and all(int(c[0]) % 150 == 0 for c in cs), len(cs)
    c = cs[-1]; rows = [SERIES[t] for t in range(int(c[0]), int(c[0]) + 150, 5)]
    assert (c[1], c[4], c[2], c[3]) == (rows[0][1], rows[-1][4], max(r[2] for r in rows), min(r[3] for r in rows))
    assert c[0] + 150 <= time.time() + 1                                       # closed candles only
    assert all(cs[i + 1][0] - cs[i][0] == 150 for i in range(len(cs) - 1))      # no holes
    big = olymp.candles("X", 150, need=100)                                      # a long history is paged back past 600 five-second candles
    assert len(big) >= 95 and any(k[2] is not None for k in calls), (len(big), calls[-3:])


def t_half_of_5m_lines_up():
    cs = olymp.candles("X", 150, 100); five = cdl.aggregate([SERIES[t] for t in sorted(SERIES)], 300, 5, gaps=True)
    for f in five[-10:]:
        a, b = [c for c in cs if f[0] <= c[0] < f[0] + 300][:2]
        assert (a[1], b[4], max(a[2], b[2]), min(a[3], b[3])) == (f[1], f[4], f[2], f[3]), f      # two halves make exactly one 5m candle


def t_half_of_15m():
    assert app.TIMEFRAMES["450s"] == 450 and app.LIVE_HALF["15m"] == "450s"
    cs = olymp.candles("X", 450, 60); fifteen = cdl.aggregate([SERIES[t] for t in sorted(SERIES)], 900, 5, gaps=True)
    assert all(int(c[0]) % 450 == 0 for c in cs)
    for f in fifteen[-6:]:
        a, b = [c for c in cs if f[0] <= c[0] < f[0] + 900][:2]
        assert (a[1], b[4], max(a[2], b[2]), min(a[3], b[3])) == (f[1], f[4], f[2], f[3]), f
    r15 = olymp.live("X", 900, 8); assert len(r15["candles"]) == 8 and r15["forming"] and r15["forming"][0] == int(NOW) // 900 * 900, r15["forming"]
    r = olymp.live("X", 450, 10); assert len(r["candles"]) == 10 and r["forming"][0] == int(NOW) // 450 * 450
    from fastapi.testclient import TestClient
    cl = TestClient(app.app)
    j = cl.get("/api/chart", params={"symbol": "OLYMP:EURUSD", "big": "15m"}).json(); assert j["half"]["tf"] == "450s" and j["half"]["sec"] == 450
    ok = {"symbol": "OLYMP:EURUSD", "kind": "candle", "target": 0, "pattern": "hammer", "timeframe": "450s"}
    assert cl.post("/api/alerts", json=ok).status_code == 200 and cl.post("/api/alerts", json={**ok, "symbol": "BTCUSDT"}).status_code == 400


def t_live():
    r = olymp.live("X", 150, 12)
    assert len(r["candles"]) == 12 and r["forming"] and r["forming"][0] == int(NOW) // 150 * 150
    r5 = olymp.live("X", 300, 8)
    assert len(r5["candles"]) == 8 and r5["forming"] and r5["forming"][0] == int(NOW) // 300 * 300
    assert r5["forming"][0] == r["forming"][0] or r5["forming"][0] == r["forming"][0] - 150     # the forming 2m30s sits inside the forming 5m


def t_alert_and_api():
    assert app.TIMEFRAMES["150s"] == 150 and "150s" in app.ALL_OLYMP_TFS
    from fastapi.testclient import TestClient
    cl = TestClient(app.app)
    ok = {"symbol": "OLYMP:EURUSD", "kind": "candle", "target": 0, "pattern": "hammer", "timeframe": "150s"}
    assert cl.post("/api/alerts", json=ok).status_code == 200
    bad = cl.post("/api/alerts", json={**ok, "symbol": "BTCUSDT"}); assert bad.status_code == 400 and "Olymp" in bad.text
    # a rule mixing the 2m30s base with the 5m candle (mult 2) works and is judged on real 5m candles
    rule = cdl.clean_rule({"steps": [{"color": "red", "mult": 2, "inner_last": {"color": "red"}}]})
    assert cdl.base_needed(rule) >= 1
    # the chart endpoint
    app.olymp.live = olymp.live
    r = cl.get("/api/chart", params={"symbol": "OLYMP:EURUSD", "big": "5m"}).json()
    assert r["big"]["tf"] == "5m" and r["half"]["tf"] == "150s" and r["half"]["sec"] == 150 and r["half"]["forming"], r.keys()
    assert cl.get("/api/chart", params={"symbol": "  "}).status_code == 400
    assert cl.get("/api/chart", params={"symbol": "OLYMP:X", "big": "7m"}).status_code == 400


if __name__ == "__main__":
    for f in (t_builds_150, t_half_of_5m_lines_up, t_half_of_15m, t_live, t_alert_and_api):
        f(); print("PASS", f.__name__)
