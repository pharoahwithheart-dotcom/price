"""The original alert candle ("first candle of each window: strong body, short closing wick") now works on EVERY span, not only 5m/15m and 10m/30m.
Run: python test_first_any_span.py"""
import json, os, sys, tempfile, time
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp()); os.environ.setdefault("OLYMP_ACCESS_TOKEN", "t"); os.environ.setdefault("OLYMP_PAIRS", "AAA_OTC")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candles as cdl  # noqa: E402

SIZES = {"1m": 60, "2m": 120, "3m": 180, "4m": 240, "5m": 300, "10m": 600, "15m": 900, "20m": 1200, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "1d": 86400}


def series(sec, open_time, green=True, wicks=(0.3, 0.1)):
    """30 quiet candles ending right before `open_time`, then a strong candle opening at `open_time` (body 1.5, opening wick .3, closing wick .1 unless changed)."""
    quiet = [(open_time - sec * (30 - i), 100.0, 100.05, 99.95, 100.01, 10.0) for i in range(30)]
    ow, cw = wicks
    if green:
        last = (open_time, 100.0, 101.5 + cw, 100.0 - ow, 101.5, 30.0)
    else:
        last = (open_time, 101.5, 101.5 + ow, 100.0 - cw, 100.0, 30.0)
    return quiet + [last]


def test_every_size_fires_on_the_first_candle_of_its_span():
    for name, sec in SIZES.items():
        t = (1_790_000_000 // (3 * sec) + 1) * 3 * sec  # opens exactly on a span boundary (a multiple of 3 candles)
        up = cdl.detect(series(sec, t), "first_up", False)
        assert up and "Strong green" in up and name in up, f"{name}: first_up should fire on the first candle of the span, got {up}"
        dn = cdl.detect(series(sec, t, green=False), "first_down", False)
        assert dn and "Strong red" in dn, f"{name}: first_down"
        assert cdl.detect(series(sec, t), "first_any", False) and cdl.detect(series(sec, t, green=False), "first_any", False), f"{name}: first_any both ways"


def test_second_and_third_candle_of_the_span_do_not_fire():
    for name, sec in SIZES.items():
        base = (1_790_000_000 // (3 * sec) + 1) * 3 * sec
        for k in (1, 2):
            assert not cdl.detect(series(sec, base + k * sec), "first_up", False), f"{name}: candle {k + 1} of the span must not fire"


def test_same_rules_as_the_original_signal():
    sec = 300
    t = (1_790_000_000 // 900 + 1) * 900
    for wicks, ok in (((0.3, 0.1), True), ((0.3, 0.6), False), ((2.5, 0.7), True), ((0.1, 0.7), False)):  # closing wick <=1/3 body, or <=1/2 body when the opening wick is longer than the body
        old, new = cdl.detect(series(sec, t, wicks=wicks), "first5_up", False), cdl.detect(series(sec, t, wicks=wicks), "first_up", False)
        assert bool(old) == bool(new) == ok, (wicks, old, new)


def test_weak_candles_and_wrong_colour_do_not_fire():
    sec, t = 1800, (1_790_000_000 // 5400 + 1) * 5400
    weak = series(sec, t)[:-1] + [(t, 100.0, 100.02, 99.99, 100.015, 10.0)]  # a body only 1.5x the quiet candles around it
    assert not cdl.detect(weak, "first_up", False), "a small candle must not count as strong"
    assert not cdl.detect(series(sec, t, green=False), "first_up", False), "first_up needs a green candle"


def test_alert_on_the_first_candle_works_end_to_end_on_olymp_at_other_spans():
    import app
    from fastapi import HTTPException
    sent = []
    app.notify = lambda t, b, tags="", loud=True: (sent.append(t), True)[1]
    for span, sec in (("15m", 300), ("30m", 600), ("1h", 1200), ("3h", 3600), ("6h", 7200), ("12h", 14400)):
        with app.db() as c:
            c.execute("DELETE FROM alerts")
        try:
            app.add_alert(app.NewAlert(symbol="OLYMP:AAA_OTC", kind="candle", pattern="first_up", timeframe=span, split=1))
        except HTTPException as e:
            raise AssertionError(f"{span}: could not create the alert: {e.msg}")
        sent.clear()
        t = (1_790_000_000 // (3 * sec) + 1) * 3 * sec
        cs = series(sec, t)
        app.get_candles = lambda s, tf, n, cs=cs: cs
        with app.db() as c:
            c.execute("UPDATE alerts SET last_candle=?", (t - sec,))
        app.check_candles(t + sec + 5)
        assert sent, f"{span} span ({sec}s candles): the first-candle alert must fire"


if __name__ == "__main__":
    fails = 0
    for n, f in sorted((n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)):
        try:
            f(); print("PASS", n)
        except Exception as e:  # noqa
            fails += 1; print("FAIL", n, "->", repr(e)[:230])
    sys.exit(1 if fails else 0)
