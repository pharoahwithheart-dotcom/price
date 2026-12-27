"""The alarm rule of this project: a candle alert ALWAYS sends its notification, exactly as it always has. Learning (pretend trades, demo auto-trade,
playbook, adaptive direction, forex check) may FEED on the alert but must never change it, delay it or stop it.
Run:  python test_alarm_independence.py     (or: pytest test_alarm_independence.py)"""
import ast, inspect, json, os, re, sys, tempfile, time

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("OLYMP_ACCESS_TOKEN", "t")
os.environ.setdefault("OLYMP_PAIRS", "AAA_OTC,BBB_OTC")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app, candles as cdl, fxplay, paper, trader  # noqa: E402

SENT = []
app.notify = lambda title, body, tags="", loud=True, image=None: (SENT.append((title, body)), True)[1]


def series(tf_sec, now, green=True):
    exp = int(now) // tf_sec * tf_sec - tf_sec
    hist = [(exp - tf_sec * (30 - i), 1.0, 1.001, 0.999, 1.0001, 5) for i in range(30)]
    return hist + [(float(exp), 1.0, 1.03, 0.998, 1.02, 5)], exp


def add_alert(symbol, tf="15m", last=0, pattern="custom", rule=None, split=0):
    with app.db() as c:
        c.execute("INSERT INTO alerts(symbol,kind,target,window_min,repeat,note,created,pattern,timeframe,last_candle,rule,split) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (symbol, "candle", 0, 60, 1, "my note", 0, pattern, tf, last, json.dumps(rule or {"steps": [{"color": "green"}]}), split))
        return c.execute("SELECT MAX(id) FROM alerts").fetchone()[0]


def reset():
    SENT.clear()
    with app.db() as c:
        for t in ("alerts", "paper"):
            c.execute(f"DELETE FROM {t}")


def boom(*a, **k):
    raise RuntimeError("learning side exploded")


def test_detection_cannot_depend_on_learning():
    imports = {n.names[0].name.split(".")[0] for n in ast.walk(ast.parse(open(cdl.__file__).read())) if isinstance(n, (ast.Import, ast.ImportFrom))}
    assert imports <= {"time"}, f"candles.py (the alert detection) must stay independent, but imports {imports}"


def test_alarm_is_sent_before_any_learning_hook():
    src = inspect.getsource(app.check_candles)
    assert src.index("notify(f\"{a['symbol']}") < src.index("learn(c,"), "the alarm must be sent BEFORE the learning hooks"


def test_alarm_survives_every_hook_failing():
    reset()
    now = time.time() // 900 * 900 + 20
    cs, exp = series(900, now)
    app.get_candles = lambda sym, tf, n: cs
    ids = [add_alert("CRYPTO:AAAUSDT", last=exp - 900), add_alert("CRYPTO:BBBUSDT", last=exp - 900), add_alert("EURUSD", last=exp - 900)]
    keep = (paper.open_trade, trader.queue, fxplay.on_signal)
    paper.open_trade = trader.queue = fxplay.on_signal = boom
    try:
        app.check_candles(now)
    finally:
        paper.open_trade, trader.queue, fxplay.on_signal = keep
    assert len(SENT) == 3, f"all 3 alarms must go out even though every hook crashed, got {len(SENT)}"
    assert all("my note" in b for _, b in SENT)
    with app.db() as c:
        assert all(c.execute("SELECT last_candle FROM alerts WHERE id=?", (i,)).fetchone()[0] == exp for i in ids), "candle must still be marked as seen"
    assert "alarm was still sent" in app.state["last_error"]


def test_failed_hook_leaves_nothing_half_written():
    reset()
    now = time.time() // 900 * 900 + 20
    cs, exp = series(900, now)
    app.get_candles = lambda sym, tf, n: cs
    add_alert("CRYPTO:AAAUSDT", last=exp - 900)

    def half_then_boom(c, *a):
        c.execute("INSERT INTO paper(ts,alert_id,symbol,signal,direction,entry_time,entry_price) VALUES(0,1,'X','half','up',0,1)")
        raise RuntimeError("died in the middle")
    keep = paper.open_trade
    paper.open_trade = half_then_boom
    try:
        app.check_candles(now)
    finally:
        paper.open_trade = keep
    with app.db() as c:
        assert c.execute("SELECT COUNT(*) FROM paper WHERE signal='half'").fetchone()[0] == 0, "a failed hook's partial writes must be undone"
    assert len(SENT) == 1


def test_normal_flow_still_learns():
    reset()
    now = time.time() // 900 * 900 + 20
    cs, exp = series(900, now)
    app.get_candles = lambda sym, tf, n: cs
    add_alert("OLYMP:AAA_OTC", last=exp - 900)
    app.check_candles(now)
    assert len(SENT) == 1
    with app.db() as c:
        assert c.execute("SELECT COUNT(*) FROM paper").fetchone()[0] == 1, "the alert must still feed the pretend-trade learning"


def test_all_pairs_alarm_survives_hook_failures():
    reset()
    now = time.time() // 300 * 300 + 12
    exp = int(now) // 300 * 300 - 300
    cs, _ = series(300, now)
    app.scan_candles = lambda sym, tf: cs
    add_alert("ALLOLYMP", tf="5m", last=exp - 300)
    keep = (paper.open_trade, trader.queue, fxplay.on_signal)
    paper.open_trade = trader.queue = fxplay.on_signal = boom
    try:
        app.scan_all(now)
    finally:
        paper.open_trade, trader.queue, fxplay.on_signal = keep
    assert len(SENT) == 2 and SENT[1][0].startswith("OLYMP:BBB_OTC") and "OLYMP:AAA_OTC" in SENT[0][1] and "OLYMP:BBB_OTC" in SENT[0][1], f"the bundled alarm must list both pairs: {SENT}"


def test_detection_is_the_same_whatever_the_learning_state():
    cs, _ = series(900, time.time())
    base = cdl.detect(cs, "custom", True, rule={"steps": [{"color": "green"}]})
    assert base
    for key in ("adapt", "playbook_mode", "playbook_signals"):  # flip every learning switch we can find: detection must not notice
        try:
            with app.db() as c:
                c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, "0"))
        except Exception:  # noqa
            pass
        assert cdl.detect(cs, "custom", True, rule={"steps": [{"color": "green"}]}) == base


def _series_at(open_time, sec):
    hist = [(open_time - sec * (30 - i), 1.0, 1.001, 0.999, 1.0001, 5) for i in range(30)]
    return hist + [(float(open_time), 1.0, 1.03, 0.998, 1.02, 5)]


def test_three_part_alert_alarms_on_every_match_but_trades_only_on_the_first_third():
    """The alarm is what this project is about and never depends on the 3-part span. Only the pretend/demo TRADE needs the first third."""
    sec = 300
    for label, open_time, trades in (("first third (opens on a 15m boundary)", 1_790_000_100 // 900 * 900, 1), ("second third", 1_790_000_100 // 900 * 900 + 300, 0),
                                     ("third third", 1_790_000_100 // 900 * 900 + 600, 0)):
        reset()
        cs = _series_at(open_time, sec)
        app.get_candles = lambda s, tf, n, cs=cs: cs
        add_alert("OLYMP:AAA_OTC", tf="5m", last=open_time - sec, split=1)
        app.check_candles(open_time + sec + 10)
        assert len(SENT) == 1, f"{label}: the alarm must be sent for every matching candle, got {len(SENT)}"
        with app.db() as c:
            n = c.execute("SELECT COUNT(*) FROM paper").fetchone()[0]
        assert n == trades, f"{label}: expected {trades} pretend trade(s), got {n}"


def test_all_pairs_three_part_alarm_on_every_match():
    sec = 300
    for open_time, trades in ((1_790_000_100 // 900 * 900, 2), (1_790_000_100 // 900 * 900 + 300, 0)):
        reset()
        cs = _series_at(open_time, sec)
        app.scan_candles = lambda s, tf, cs=cs: cs
        add_alert("ALLOLYMP", tf="5m", last=open_time - sec, split=1)
        real = time.time
        time.time = lambda: open_time + sec + 12
        try:
            app.scan_all(open_time + sec + 12)
        finally:
            time.time = real
        assert len(SENT) == 2 and SENT[1][0].startswith("OLYMP:BBB_OTC") and "AAA_OTC" in SENT[0][1] and "BBB_OTC" in SENT[0][1], f"bundled alarm expected for every match: {SENT}"
        with app.db() as c:
            assert c.execute("SELECT COUNT(*) FROM paper").fetchone()[0] == trades


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted((n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)):
        try:
            fn(); print("PASS", name)
        except Exception as e:  # noqa
            fails += 1; print("FAIL", name, "->", repr(e)[:200])
    sys.exit(1 if fails else 0)
