"""'Every pair' alerts accept 4-hour and 1-day candles; for OANDA they are built from 1-hour candles on UTC boundaries so the checker, hour boxes and Olymp agree."""
import os, sys, tempfile, datetime as dt
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as A


def _feed(last_close_hour=13, n=800):
    end = int(dt.datetime(2026, 12, 16, last_close_hour, 0, tzinfo=dt.timezone.utc).timestamp())
    return [(end - 3600 * (n - i), 100 + i * 0.01, 100 + i * 0.01 + 0.5, 100 + i * 0.01 - 0.5, 100 + i * 0.01 + 0.2, 1.0) for i in range(n)]


def test_built_from_hours_on_utc_boundaries():
    hrs = _feed()
    old = A.oanda_candles
    A.oanda_candles = lambda sym, tf, count=60: hrs[-count:]
    try:
        for tf, sec in (("4h", 14400), ("1d", 86400)):
            cs = A.scan_candles("EURUSD", tf)
            assert len(cs) >= 20, "enough candles for the 20-candle average"
            assert all(c[0] % sec == 0 for c in cs), "opens on a UTC boundary"
            assert all(b[0] - a[0] == sec for a, b in zip(cs, cs[1:]))
            last = cs[-1]
            members = [h for h in hrs if last[0] <= h[0] < last[0] + sec]
            assert len(members) == sec // 3600, "the last candle is a complete one"
            assert last[2] == max(h[2] for h in members) and last[3] == min(h[3] for h in members)
            assert last[1] == members[0][1] and last[4] == members[-1][4]
    finally:
        A.oanda_candles = old


def test_every_pair_accepts_4h_and_1d_but_not_odd_sizes():
    assert {"4h", "1d"} <= A.ALL_FX_TFS and "3h" not in A.ALL_FX_TFS


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("PASS", n)
