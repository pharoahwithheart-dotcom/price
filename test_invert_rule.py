"""Inverting a description = describing the mirror image of the market: it matches exactly the mirrored candles, and inverting twice gives the original."""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candles as c

FLAGS = list(c.FLAGS)
SHAPES = list(c.SHAPES)


def mirror(cs, K=200.0):
    return [[x[0], K - x[1], K - x[3], K - x[2], K - x[4], x[5]] for x in cs]


def rand_candle(rng, inner=True):
    st = {}
    if rng.random() < .6: st["color"] = rng.choice(["green", "red"])
    if rng.random() < .3: st["prev_color"] = rng.choice(["green", "red"])
    if rng.random() < .3: st["trend"] = rng.choice(["up", "down"]); st["trend_n"] = rng.choice([2, 3, 5])
    if rng.random() < .2: st["break"] = rng.choice(["high", "low"]); st["break_n"] = rng.choice([2, 4])
    if rng.random() < .2: st["ma"] = rng.choice(["above", "below"]); st["ma_n"] = rng.choice([3, 8])
    if rng.random() < .15: st["shape"] = rng.choice(SHAPES)
    for f in rng.sample(FLAGS, rng.choice([0, 0, 1, 2])): st[f] = True
    for k in ("wup", "wlo", "wup_pct", "wlo_pct", "wopen", "wclose", "wopen_pct", "wclose_pct", "body_pct", "body_x", "range_x", "close_pos", "body_prev_x", "range_prev_x"):
        if rng.random() < .22:
            hi = 100 if k.endswith("pct") or k == "close_pos" else 4
            a, b = sorted([round(rng.uniform(0, hi), 2), round(rng.uniform(0, hi), 2)])
            if rng.random() < .5: st[k + "_min"] = a
            if rng.random() < .5: st[k + "_max"] = b
            if k + "_min" in st and k + "_max" in st and st[k + "_min"] > st[k + "_max"]: del st[k + "_max"]
    return st


def rand_rule(rng):
    steps = []
    for _ in range(rng.choice([1, 1, 2, 3])):
        st = rand_candle(rng)
        if rng.random() < .15:
            st["mult"] = 2
            if rng.random() < .8: st[rng.choice(["inner_first", "inner_last"])] = rand_candle(rng, False)
        steps.append(st)
    return {"steps": steps} if len(steps) > 1 or rng.random() < .5 else steps[0]


def rand_candles(rng, n=90):
    cs, p = [], 100.0
    for i in range(n):
        o = p; c_ = o + rng.gauss(0, 0.8); h = max(o, c_) + abs(rng.gauss(0, .5)); l = min(o, c_) - abs(rng.gauss(0, .5))
        cs.append([i * 300, o, h, l, c_, rng.uniform(5, 15)]); p = c_
    return cs


def test_inverted_rule_matches_mirrored_market():
    rng = random.Random(7); n_match = 0
    for _ in range(3000):
        try:
            rule = c.clean_rule(rand_rule(rng))
        except ValueError:
            continue
        inv = c.invert_rule(rule)
        assert c.invert_rule(inv) == rule, (rule, inv)
        cs = rand_candles(rng); cs = cs[: rng.choice([88, 89, 90])]
        a = bool(c.custom_match(cs, rule, True)); b = bool(c.custom_match(mirror(cs), c.clean_rule(inv), True))
        assert a == b, (rule, inv)
        n_match += a
    assert n_match > 20, n_match   # the comparison was not vacuous


def test_example_and_patterns():
    r = {"color": "red", "wup_min": 0.5, "wup_max": 0.5, "close_pos_min": 10, "close_pos_max": 30, "breaks_prev_low": True, "trend": "down"}
    assert c.invert_rule(r) == {"color": "green", "wlo_min": 0.5, "wlo_max": 0.5, "close_pos_min": 70, "close_pos_max": 90, "breaks_prev_high": True, "trend": "up"}
    assert c.invert_pattern("hammer") == "shooting_star" and c.invert_pattern("shooting_star") == "hammer"
    assert c.invert_pattern("bull_engulf") == "bear_engulf" and c.invert_pattern("surge_up") == "surge_down"
    assert c.invert_pattern("first_up") == "first_down" and c.invert_pattern("first5_down") == "first5_up"
    assert c.invert_pattern("custom") == "custom" and c.invert_pattern("first_any") == "first_any"
    r2 = {"steps": [{"mult": 2, "color": "red", "inner_last": {"wclose_min": 0.5, "wclose_max": 0.5, "color": "green"}}], "hour_from": 8, "hour_to": 12}
    assert c.invert_rule(r2) == {"steps": [{"mult": 2, "color": "green", "inner_last": {"wclose_min": 0.5, "wclose_max": 0.5, "color": "red"}}], "hour_from": 8, "hour_to": 12}


if __name__ == "__main__":
    test_example_and_patterns(); print("PASS patterns")
    test_inverted_rule_matches_mirrored_market(); print("PASS mirror property")


def test_api_invert():
    import tempfile
    os.environ["DATA_DIR"] = tempfile.mkdtemp()
    from fastapi.testclient import TestClient
    import app as A
    cl = TestClient(A.app)
    r = cl.post("/api/invert", json={"pattern": "custom", "rule": {"steps": [{"color": "red", "wup_min": 0.5}, {"color": "green", "breaks_prev_high": True}]}}).json()
    assert r["pattern"] == "custom" and r["rule"]["steps"][0]["color"] == "green" and r["rule"]["steps"][0]["wlo_min"] == 0.5 and r["rule"]["steps"][1]["breaks_prev_low"] is True
    assert cl.post("/api/invert", json={"pattern": "hammer"}).json()["pattern"] == "shooting_star"
    assert cl.post("/api/invert", json={"pattern": "custom", "rule": {"color": "purple"}}).status_code == 400
if __name__ == "__main__":
    test_api_invert(); print("PASS api")
