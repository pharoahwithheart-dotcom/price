"""Olymp Trade assets can alert on every candle size the app supports: 5s, 10s, 15s, 30s (built from 5-second candles), 1m-4m, 5m-2h, 4h and 1d
(built from 5-minute candles fetched page by page). Offline test with a fake Olymp feed.   Run: python test_olymp_timeframes.py"""
import json, os, sys, tempfile, time

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp()); os.environ.setdefault("OLYMP_ACCESS_TOKEN", "t"); os.environ.setdefault("OLYMP_PAIRS", "AAA_OTC")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app, olymp  # noqa: E402
from fastapi import HTTPException  # noqa: E402

CALLS, SENT = [], []
app.notify = lambda t, b, tags="", loud=True: (SENT.append(t), True)[1]


def feed(asset, size, count=60, to=None):
    if size not in (5, 60, 300):
        raise RuntimeError("System error")  # Olymp answers this to every size it does not serve
    CALLS.append(to is not None)
    base = int(to or time.time()) // size * size
    n = min(count, 600)
    out = [(float(base - size * (n - 1 - i)), 1.0, 1.002, 0.998, 1.0005, 3.0) for i in range(n)]
    if to is None:
        t = out[-2][0]; out[-2] = (t, 1.0, 1.03, 0.999, 1.025, 3.0)  # the last closed candle is a big green one
    return out


olymp.raw_candles = feed


def test_every_size_gives_enough_candles():
    for size in (5, 10, 15, 30, 60, 120, 180, 240, 300, 600, 900, 1200, 1800, 3600, 7200, 14400, 86400):
        olymp._hist5.clear()
        assert len(olymp.candles("X_OTC", size)) >= 21, f"{size}s candles: not enough to judge a pattern"


def test_long_history_is_fetched_once_then_reused():
    olymp._hist5.clear(); CALLS.clear(); olymp.candles("X_OTC", 86400)
    assert len(CALLS) > 5 and any(CALLS), "a daily candle needs several pages of 5-minute history, paged back with `to`"
    CALLS.clear(); olymp.candles("X_OTC", 86400); olymp.candles("X_OTC", 14400)
    assert CALLS == [False, False], f"later calls must fetch only the newest page, got {len(CALLS)} requests"


def test_missing_older_history_does_not_crash():
    keep = olymp.raw_candles
    olymp.raw_candles = lambda a, s, count=60, to=None: feed(a, s, count) if to is None else []
    try:
        olymp._hist5.clear(); assert 0 < len(olymp.candles("X_OTC", 14400)) < 21  # alert will say "need 21+", nothing raises
    finally:
        olymp.raw_candles = keep


def _make(**k):
    base = dict(symbol="OLYMP:AAA_OTC", kind="candle", pattern="any_bullish", timeframe="15m", split=1); base.update(k)
    try:
        app.add_alert(app.NewAlert(**base)); return None
    except HTTPException as e:
        return e.detail


def test_creating_alerts_on_every_olymp_size():
    for span in ("15s", "30s", "45s", "90s", "3m", "15m", "1h", "6h", "12h", "3d"):  # 3 x 5s ... 3 x 4h, 3 x 1d
        assert _make(timeframe=span) is None, f"span {span} must be accepted for Olymp assets"
    assert "Olymp" in (_make(symbol="BTCUSDT", timeframe="15s") or ""), "seconds candles must be refused for non-Olymp markets"


def test_checker_fires_on_seconds_4h_and_daily_candles():
    rule = json.dumps({"steps": [{"color": "green"}]})
    for tf in ("5s", "15s", "30s", "4h", "1d"):
        app._candle_cache.clear(); SENT.clear(); olymp._hist5.clear()
        with app.db() as c:
            c.execute("DELETE FROM alerts")
            c.execute("INSERT INTO alerts(symbol,kind,target,window_min,repeat,note,created,pattern,timeframe,last_candle,rule,split) VALUES('OLYMP:AAA_OTC','candle',0,60,1,'',0,'custom',?,0,?,0)", (tf, rule))
        app.check_candles(time.time())  # first look
        sec = app.TIMEFRAMES[tf]
        real = time.time
        now = (int(real()) // sec + 1) * sec + 2
        time.time = lambda: now
        app._candle_cache.clear()
        try:
            app.check_candles(now)
        finally:
            time.time = real
        assert SENT, f"an Olymp alert on {tf} candles must fire when the candle matches"


def test_candle_building_tolerates_missing_candles():
    import candles as cdl
    base = 1_790_000_100 // 3600 * 3600
    five = [(float(base + 300 * i), 1.0 + i * .001, 1.01 + i * .001, 0.99 + i * .001, 1.005 + i * .001, 1.0) for i in range(12)]  # a full hour
    del five[7]                                                                                                                      # a quiet 5 minutes with no candle
    first_cut = [c for c in five if c[0] != float(base + 300)]                                                                       # the first bucket also lost a candle (like a fetch window cut)
    strict = cdl.aggregate(five, 1200, 300)
    tolerant = cdl.aggregate(five + [(float(base + 3600), 1, 1, 1, 1, 1)], 1200, 300, gaps=True)
    assert len(tolerant) > len(strict), "gaps=True must still build the bucket that lost a candle (a later candle proves it is final)"
    cut = cdl.aggregate(first_cut + [(float(base + 3600), 1, 1, 1, 1, 1)], 1200, 300, gaps=True)
    assert all(b[0] != float(base) for b in cut), "an incomplete FIRST bucket may have been cut by the fetch window, so it is dropped"
    assert any(b[0] == float(base + 1200) for b in tolerant), "an incomplete bucket in the middle is built from the candles present"
    assert not cdl.aggregate(five, 1200, 300, gaps=True) or cdl.aggregate(five, 1200, 300, gaps=True)[-1][0] + 1200 <= base + 3600, "a bucket with no later candle is not final"
    assert cdl.aggregate(five, 1200, 300) == strict, "default behaviour (gaps=False) must be unchanged"


def test_replay_shows_what_would_have_fired():
    sec = 300
    now = time.time() // sec * sec
    cs = []
    for i in range(60):
        t = now - sec * (60 - i)
        cs.append((t, 1.0, 1.03, 0.998, 1.025, 3.0) if i % 10 == 9 else (t, 1.0, 1.001, 0.999, 1.0001, 3.0))  # every 10th candle is a big green one
    app.get_candles = lambda s, tf, n: cs
    with app.db() as c:
        c.execute("DELETE FROM alerts")
        c.execute("INSERT INTO alerts(symbol,kind,target,window_min,repeat,note,created,pattern,timeframe,last_candle,rule,split) VALUES('OLYMP:AAA_OTC','candle',0,60,1,'',0,'custom','5m',0,?,0)", (json.dumps({"steps": [{"color": "green", "body_pct_min": 60}]}),))
        aid = c.execute("SELECT MAX(id) FROM alerts").fetchone()[0]
    r = app.replay_alert(aid)
    assert r["judged"] == 30 and r["matches"] == 3 and len(r["results"]) == 30, r["matches"]
    assert r["results"][-1]["t"] == cs[-1][0] and r["results"] == sorted(r["results"], key=lambda x: x["t"]), "oldest first, newest last"
    app.get_candles = lambda s, tf, n: (_ for _ in ()).throw(RuntimeError("System error"))
    assert "System error" in app.replay_alert(aid)["error"], "a feed problem must be reported, not hidden"


if __name__ == "__main__":
    fails = 0
    for n, f in sorted((n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)):
        try:
            f(); print("PASS", n)
        except Exception as e:  # noqa
            fails += 1; print("FAIL", n, "->", repr(e)[:200])
    sys.exit(1 if fails else 0)
