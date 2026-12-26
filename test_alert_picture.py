"""The picture sent with a custom-candle alarm: drawn from the real matched candles, never able to stop or delay the alarm."""
import json, os, sys, tempfile, time
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app, candles as cdl, alert_image  # noqa: E402

SENT = []
NAMES = []
app.notify = lambda title, body, tags="", loud=True, image=None, name="": (SENT.append((title, body, image)), NAMES.append(name), True)[2]


def matching_series(base=300, n=140):
    cs = [[i * base, 100 + 0.1 * ((i * 7) % 5), 101, 99, 100.1, 10.0] for i in range(n)]
    # real 10m candle (idx n-2, n-1): red overall, top wick = 0.5 x its body, last 5m candle closing wick = 0.5 x its body
    cs[-2] = [cs[-2][0], 100.0, 100.0 + 0.0, 97.0, 98.0, 10]
    cs[-1] = [cs[-1][0], 98.0, 98.0, 95.0, 96.0, 10]
    return cs


def test_png_is_made_for_mixed_and_plain_custom_rules():
    cs = matching_series()
    for raw in ({"steps": [{"mult": 2, "color": "red", "inner_last": {"color": "red"}}]}, {"steps": [{"color": "red"}, {"color": "red"}]}, {"steps": [{"color": "red"}]}):
        png = alert_image.render(cs, cdl.clean_rule(raw), "EURUSD 5m")
        assert png and png[:8] == b"\x89PNG\r\n\x1a\n", raw


def test_picture_numbers_are_the_real_candles():
    cs = matching_series()
    rule = cdl.clean_rule({"steps": [{"mult": 2, "color": "red", "body_pct_min": 50, "inner_last": {"color": "red", "wclose_min": 0.5, "wclose_max": 0.5}}]})
    L = cdl.match_layout(cs, rule)
    s = L["steps"][0]
    assert s["row"][1] == cs[-2][1] and s["row"][4] == cs[-1][4] and s["row"][2] == max(cs[-2][2], cs[-1][2]) and s["row"][3] == min(cs[-2][3], cs[-1][3])
    assert [x["role"] for x in s["inner"]] == ["first", "last"] and s["inner"][-1]["row"][:5] == list(cs[-1][:5])
    facts = alert_image._facts(s["inner"][-1]["row"], s["inner"][-1]["hist"], s["inner"][-1]["step"])
    assert any("closing wick x body: asked exactly 0.5 -> got 0.5" in f for f in facts), facts


def test_alarm_goes_out_with_picture_and_without_it_when_drawing_breaks():
    with app.db() as c:
        c.execute("DELETE FROM alerts")
    now = time.time() // 600 * 600 + 620      # 20 s after a 5m candle closed, and the newest closed 5m candle ends a real 10m candle
    cs = matching_series()
    exp = int(now) // 300 * 300 - 300
    cs = [[exp - 300 * (len(cs) - 1 - i)] + list(r[1:]) for i, r in enumerate(cs)]
    app.get_candles = lambda sym, tf, n, *x: cs
    rule = {"steps": [{"mult": 2, "color": "red", "inner_last": {"color": "red"}}]}
    with app.db() as c:
        c.execute("INSERT INTO alerts(symbol,kind,target,window_min,repeat,note,created,pattern,timeframe,last_candle,rule,split) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  ("CRYPTO:AAAUSDT", "candle", 0, 60, 1, "", 0, "custom", "5m", exp - 300, json.dumps(cdl.clean_rule(rule)), 0))
    SENT.clear()
    app.check_candles(now)
    assert len(SENT) == 1 and SENT[0][2] and SENT[0][2][:4] == b'\x89PNG', 'the alarm carries the picture'
    assert NAMES == [""], "an unnamed alert sends no name"
    with app.db() as c:  # the same alert, now named: the name travels with the alarm
        c.execute("UPDATE alerts SET name='Hammer after drop', last_candle=?", (exp - 300,))
    SENT.clear(); NAMES.clear()
    app.check_candles(now)
    assert len(SENT) == 1 and NAMES == ["Hammer after drop"], NAMES
    broke = alert_image.render
    alert_image.render = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        assert app.signal_picture(cs, {"pattern": "custom", "rule": json.dumps(cdl.clean_rule(rule))}, "t") is None
    finally:
        alert_image.render = broke
    assert app.signal_picture(cs, {"pattern": "hammer", "rule": None}, "t") is None


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("PASS", n)


def test_notify_sends_picture_to_ntfy_and_falls_back_plain():
    import importlib, httpx
    real = importlib.reload(app) if False else None
    calls = []
    class R:  # noqa
        def __init__(s, c): s.status_code = c
    old_put, old_post, old_topic, old_push = httpx.put, httpx.post, app.NTFY_TOPIC, (app.PUSHOVER_TOKEN, app.PUSHOVER_USER)
    app.PUSHOVER_TOKEN = app.PUSHOVER_USER = ""
    app.NTFY_TOPIC = "t"
    n = __import__("builtins")
    orig_notify = None
    try:
        import inspect
        src = inspect.getsource(app).split("def notify(", 1)[1]  # the real function (the module-level name is stubbed above)
        ns = {}
        exec("def notify(" + src.split("\n\n\ndef ")[0], app.__dict__, ns)
        real_notify = ns["notify"]
        httpx.put = lambda url, **k: (calls.append(("put", k)), R(200))[1]
        httpx.post = lambda url, **k: (calls.append(("post", k)), R(200))[1]
        assert real_notify("T", "line1\nline2", "bar_chart", True, b"PNGDATA")
        assert calls[0][0] == "put" and calls[0][1]["content"] == b"PNGDATA" and calls[0][1]["headers"]["Filename"] == "signal.png"
        assert "\n" not in calls[0][1]["headers"]["Message"]
        calls.clear()
        httpx.put = lambda url, **k: (calls.append(("put", k)), R(500))[1]   # the picture upload fails -> the plain alarm still goes out
        assert real_notify("T", "x", "bar_chart", True, b"PNGDATA") and [c[0] for c in calls] == ["put", "post"]
        calls.clear()
        assert real_notify("T", "x") and [c[0] for c in calls] == ["post"]    # no picture: exactly as before
    finally:
        httpx.put, httpx.post, app.NTFY_TOPIC = old_put, old_post, old_topic
        app.PUSHOVER_TOKEN, app.PUSHOVER_USER = old_push
if __name__ == "__main__":
    test_notify_sends_picture_to_ntfy_and_falls_back_plain(); print("PASS ntfy")
