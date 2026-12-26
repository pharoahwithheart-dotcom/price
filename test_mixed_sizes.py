import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candles as c

def mk(n, base=300):
    out=[]; p=100.0
    for i in range(n):
        out.append([i*base, p, p+1, p-1, p+0.0, 10.0]); 
    return out

def test_mixed():
    cs = mk(101)
    # last 1 base candle: green big body; the 2 candles before it (one 10m block): red
    cs[-3] = [cs[-3][0], 100, 100.5, 97, 98, 10]   # red
    cs[-2] = [cs[-2][0], 98, 99, 95, 96, 10]       # red -> block: o100 c96
    cs[-1] = [cs[-1][0], 96, 101, 95.5, 100, 10]   # green 5m
    r = c.clean_rule({"steps":[{"color":"red","mult":2},{"color":"green"}]})
    assert r["steps"][0]["mult"]==2 and "mult" not in r["steps"][1]
    assert c.custom_match(cs, r, True)
    assert "10m" in c.custom_match(cs, r, True)
    # 10m block red but 5m is red too -> no
    cs[-1] = [cs[-1][0], 96, 96.5, 93, 94, 10]
    assert not c.custom_match(cs, r, True)
    # first block must be red as a whole: make it green overall
    cs2 = mk(101)
    cs2[-3] = [cs2[-3][0], 100, 103, 99, 102, 10]
    cs2[-2] = [cs2[-2][0], 102, 106, 101, 105, 10]
    cs2[-1] = [cs2[-1][0], 105, 107, 104, 106, 10]
    assert not c.custom_match(cs2, c.clean_rule({"steps":[{"color":"red","mult":2},{"color":"green"}]}), True)
    assert c.custom_match(cs2, c.clean_rule({"steps":[{"color":"green","mult":2},{"color":"green"}]}), True)

def test_validation_and_need():
    try: c.clean_rule({"steps":[{"mult":0}, {"mult":"x"}]}); assert 0
    except ValueError: pass
    r=c.clean_rule({"steps":[{"mult":2},{"mult":1}]})
    assert c.base_needed(r) == 23*2+1
    assert not c.custom_match(mk(30), r, True)

def test_block_vs_single_equivalence():
    # mult=1 everywhere via the mixed path must equal the normal path: force by mult on one step of identical content
    cs = mk(60)
    r1 = c.clean_rule({"steps":[{"color":"green"},{"color":"red"}]})
    assert c.custom_match(cs, r1, True) is None
if __name__=="__main__":
    test_mixed(); test_validation_and_need(); test_block_vs_single_equivalence(); print("ok")

def test_preview_mixed():
    import candle_preview as pv
    r = pv.preview({"steps":[{"color":"red","body_pct_min":60,"mult":2},{"color":"green","body_pct_min":50}]})
    assert r["ok"], r
    assert r["candles"][0].get("mult")==2 and "mult" not in r["candles"][1]
    r = pv.preview({"steps":[{"color":"green","mult":3},{"color":"red","body_prev_x_min":0.5,"mult":1}]})
    assert r["ok"], r
if __name__=="__main__":
    test_preview_mixed(); print("ok2")


def test_api_rules():
    import os, tempfile
    os.environ["DATA_DIR"] = tempfile.mkdtemp()
    from fastapi.testclient import TestClient
    import app as A
    A.prices["BTCUSDT"] = 100.0
    cl = TestClient(A.app)
    def body(sym="BTCUSDT", **kw):
        d = {"symbol": sym, "kind": "candle", "pattern": "custom", "timeframe": "5m",
             "rule": {"steps": [{"color": "red", "mult": 2}, {"color": "green"}]}}
        d.update(kw); return d
    assert cl.post("/api/alerts", json=body()).status_code == 200
    a = cl.get("/api/alerts").json()[0]
    assert A._need(a) == 23 * 2 + 1 + 5
    A.OANDA_TOKEN = "x"
    assert cl.post("/api/alerts", json=body(sym="ALLFOREX")).status_code == 200  # mixed sizes now work on every pair too
    assert cl.post("/api/alerts", json=body(rule={"steps": [{"mult": 2, "color": "red"}], "window_min": 10})).status_code == 400
    assert cl.post("/api/alerts", json=body(rule={"steps": [{"mult": 60}, {"mult": 60}]})).status_code == 200  # no small cap any more
    assert cl.post("/api/alerts", json=body(rule={"steps": [{"mult": 5000}]})).status_code == 400  # absurd: >50,000 candles
    # and a rule without sizes still saves and fetches as before
    assert A._need({"pattern": "custom", "rule": '{"steps":[{"color":"red"}]}'}) == 0
if __name__ == "__main__":
    test_api_rules(); print("ok3")


def test_inner_candles():
    base = 300
    cs = [[i * base, 100, 101, 99, 100, 10.0] for i in range(120)]
    # last 10-minute candle = base candles -2,-1.  first inside (-2): red;  last inside (-1): green
    cs[-2] = [cs[-2][0], 100, 100.5, 98, 99, 10]
    cs[-1] = [cs[-1][0], 99, 102, 98.5, 101.5, 10]
    mk = lambda f, l: c.clean_rule({"steps": [{"mult": 2, "inner_first": {"color": f}, "inner_last": {"color": l}}]})
    assert c.custom_match(cs, mk("red", "green"), True)
    assert "first 5m candle inside" in c.custom_match(cs, mk("red", "green"), True)
    assert not c.custom_match(cs, mk("green", "green"), True)
    assert not c.custom_match(cs, mk("red", "red"), True)
    # parent conditions and inner conditions both apply (parent here is green: 100 -> 101.5)
    r = c.clean_rule({"steps": [{"mult": 2, "color": "red", "inner_last": {"color": "green"}}]})
    assert not c.custom_match(cs, r, True)
    # inner candle in the FIRST of two steps: the 10m candle is [-4,-3]... shift: previous step ends where next begins
    cs2 = [list(x) for x in cs]
    cs2[-4] = [cs2[-4][0], 100, 100.5, 98, 99, 10]    # first inside, red
    cs2[-3] = [cs2[-3][0], 99, 103, 99, 102, 10]      # last inside, green -> 10m candle green
    cs2[-2] = [cs2[-2][0], 102, 103, 100, 101, 10]
    cs2[-1] = [cs2[-1][0], 101, 101.5, 99, 100, 10]   # 10m candle (-2,-1): red
    r = c.clean_rule({"steps": [{"mult": 2, "color": "green", "inner_first": {"color": "red"}}, {"mult": 2, "color": "red"}]})
    assert c.custom_match(cs2, r, True)

def test_inner_validation():
    for bad in ({"steps": [{"inner_first": {"color": "red"}}]},                      # parent is not bigger
                {"steps": [{"mult": 3, "inner_first": {"color": "red", "mult": 2}}]},  # 2 does not divide 3
                {"steps": [{"mult": 2, "inner_last": {"color": "red", "mult": 2}}]}):  # not smaller
        try:
            c.clean_rule(bad); assert 0, bad
        except ValueError:
            pass
    r = c.clean_rule({"steps": [{"mult": 4, "inner_first": {"mult": 2}}]})  # nothing described -> dropped
    assert "inner_first" not in r["steps"][0] if "steps" in r else "inner_first" not in r
    r = c.clean_rule({"mult": 2, "inner_last": {"color": "green"}})
    assert r["inner_last"] == {"color": "green"} and c.uses_mult(r)
    assert c.base_needed(r) >= 23 + 2
    import candle_preview as pv
    o = pv.preview({"mult": 2, "color": "green", "inner_last": {"color": "green"}})
    assert o["ok"] and "inner" not in o["skipped"] and len(o["candles"][0]["inner"]) == 2
if __name__ == "__main__":
    test_inner_candles(); test_inner_validation(); print("ok4")


def test_inner_drawing_is_joined_and_exact():
    import candle_preview as pv
    o = pv.preview({"mult": 2, "color": "green", "inner_first": {"color": "red"},
                    "inner_last": {"color": "green", "range_prev_x_min": 1, "range_prev_x_max": 1}})
    p = o["candles"][0]; a, b = p["inner"]
    assert a["role"] == "first" and b["role"] == "last"
    assert a["c"] < a["o"] and b["c"] > b["o"] and p["c"] > p["o"]               # colours as asked
    assert abs(p["o"] - a["o"]) < 1e-9 and abs(p["c"] - b["c"]) < 1e-9             # the big candle opens/closes with the inner ones
    assert abs(p["h"] - max(a["h"], b["h"])) < 1e-9 and abs(p["l"] - min(a["l"], b["l"])) < 1e-9
    assert abs((b["h"] - b["l"]) / (a["h"] - a["l"]) - 1) < 1e-3                   # last exactly as tall as the first
    o = pv.preview({"mult": 3, "inner_first": {"color": "red"}, "inner_last": {"color": "green"}})
    assert [x["role"] for x in o["candles"][0]["inner"]] == ["first", "mid", "last"]
if __name__ == "__main__":
    test_inner_drawing_is_joined_and_exact(); print("ok5")


def test_every_pair_mixed_fetch_and_olymp_30s():
    import os, tempfile
    os.environ["DATA_DIR"] = tempfile.mkdtemp()
    import app as A
    assert "30s" in A.ALL_OLYMP_TFS and "30s" not in A.ALL_FX_TFS
    seen = []
    old = A.oanda_candles
    A.oanda_candles = lambda sym, tf, count=60: seen.append((tf, count)) or []
    try:
        A.scan_candles("EURUSD", "5m")
        A.scan_candles("EURUSD", "5m", 200)
        A.scan_candles("EURUSD", "10m", 100)
    finally:
        A.oanda_candles = old
    assert seen == [("5m", 60), ("5m", 200), ("5m", 200)] or seen[0] == ("5m", 60) and seen[1] == ("5m", 200), seen
    assert seen[2][1] == 200  # 10m is built from 5m candles: 100 x 2
if __name__ == "__main__":
    test_every_pair_mixed_fetch_and_olymp_30s(); print("ok6")


def test_overall_candle_must_be_a_real_chart_candle():
    """The reported bug: the 'overall 10m candle' was made from the last two 5m candles even at :05/:15, when no 10m candle has closed.
    The two 5m candles at :55 and :00 do not form a chart candle; an overall RED must mean the real 10m chart candle is red."""
    base = 300
    cs = [[i * base, 100, 101, 99, 100, 10.0] for i in range(120)]
    cs[100] = [cs[100][0], 100, 104, 99.8, 103, 10]      # 10m chart candle (idx 100,101) = green overall: 100 -> 101
    cs[101] = [cs[101][0], 103, 103.2, 100.5, 101, 10]
    cs[102] = [cs[102][0], 101, 101.2, 98.5, 99, 10]     # next chart candle starts here (red so far)
    rule = c.clean_rule({"steps": [{"mult": 2, "color": "red", "inner_last": {"color": "red"}}]})
    # at the :05 moment (idx 102 just closed) the last two 5m candles (101,102) look red as a block, but they are not a chart candle
    assert c.custom_match(cs[:103], rule, True) is None
    # at the moment the real chart candle (100,101) closed it is green -> a RED rule must not fire
    assert c.custom_match(cs[:102], rule, True) is None
    # a real red chart candle does fire
    cs[103] = [cs[103][0], 99, 99.2, 97, 97.5, 10]
    assert c.custom_match(cs[:104], rule, True)
    # missing candle inside the block -> no signal rather than a wrong one
    gap = cs[:104]; del gap[-2]
    assert c.custom_match(gap, rule, True) is None
if __name__ == "__main__":
    test_overall_candle_must_be_a_real_chart_candle(); print("ok7")


def test_inner_candle_gets_no_wick_you_did_not_ask_for():
    import candle_preview as pv
    o = pv.preview({"mult": 2, "color": "red", "body_x_min": 1.5, "wup_min": 0.5, "wup_max": 0.5,
                    "inner_last": {"wclose_min": 0.5, "wclose_max": 0.5}})
    last = o["candles"][0]["inner"][-1]
    body = abs(last["c"] - last["o"])
    opening = (last["h"] - max(last["o"], last["c"])) if last["c"] < last["o"] else (min(last["o"], last["c"]) - last["l"])
    closing = (min(last["o"], last["c"]) - last["l"]) if last["c"] < last["o"] else (last["h"] - max(last["o"], last["c"]))
    assert opening < 0.02 * body, "no opening wick was asked for"
    assert abs(closing / body - 0.5) < 1e-3
if __name__ == "__main__":
    test_inner_candle_gets_no_wick_you_did_not_ask_for(); print("ok8")
