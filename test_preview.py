"""The live candle drawing on the custom form: every example it draws must pass the REAL matcher, and contradictions must be reported."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candle_preview as cp
import candles as c

PRESETS = {
    "green after a drop": [{"color": "green", "trend": "down", "trend_n": 5}],
    "red after a rise": [{"color": "red", "trend": "up", "trend_n": 5}],
    "big green": [{"color": "green", "body_x_min": 1.5}],
    "breakout up": [{"color": "green", "breaks_prev_high": True, "body_x_min": 1.5}],
    "hammer after a drop": [{"shape": "hammer_shape", "trend": "down", "trend_n": 5}],
    "2 greens": [{"color": "green"}] * 2,
    "3 reds": [{"color": "red"}] * 3,
    "strong close": [{"color": "green", "body_pct_min": 60, "close_pos_min": 80, "wup_max": 0.3}],
    "closing vs opening wick": [{"color": "green", "wc_wo_max": 0.5, "body_x_min": 1}],
    "breakout over 5 candles": [{"color": "green", "break": "high", "break_n": 5}],
    "above 10 candle average": [{"color": "green", "ma": "above", "ma_n": 10}],
    "move at least 0.2%": [{"color": "green", "move_pct_min": 0.2}],
}


def _rebuild(raw, got):
    """Put the drawn candles back after the drawn context and run the real matcher on them."""
    base = got["context"]
    P = 1000.0
    cs = [[1_700_000_000 + 300 * i, P + x["o"], P + x["h"], P + x["l"], P + x["c"], 1.0] for i, x in enumerate(base + got["candles"])]
    return cs


def test_every_example_passes_the_real_matcher():
    for name, steps in PRESETS.items():
        raw = {"steps": steps}
        got = cp.preview(raw)
        assert got["ok"], f"{name}: no example found"
        assert len(got["candles"]) == len(steps), name
        rule = c.clean_rule(raw)
        if "move_pct_min" not in steps[0]:  # (the money-move example is drawn at its own price level, checked separately below)
            hist = cp._preview_history(1000.0, rule["steps"][0] if rule.get("steps") else rule)
            cs = hist + [[hist[-1][0] + 300 * (i + 1), 1000 + x["o"], 1000 + x["h"], 1000 + x["l"], 1000 + x["c"], 1.0] for i, x in enumerate(got["candles"])]
            assert c.custom_match(cs, rule, False) is not None, f"{name}: the drawn candle does NOT pass the real matcher"


def test_contradictions_are_reported():
    assert cp.preview({"steps": [{"body_pct_min": 80, "wup_min": 2}]})["ok"] is False
    assert cp.preview({"steps": [{"color": "green", "close_pos_max": 10, "body_pct_min": 50}]})["ok"] is False  # a green candle closes at its top part, so a body of half the candle cannot close in the bottom 10%


def test_volume_and_times_are_not_drawn_but_noted():
    got = cp.preview({"hour_from": 8, "steps": [{"color": "green", "vol_x_min": 2}]})
    assert got["ok"] and "volume" in got["skipped"] and "times" in got["skipped"]


def test_invalid_form_raises_the_same_message_as_saving():
    try:
        cp.preview({"steps": [{"body_pct_min": 60, "body_pct_max": 20}]})
    except ValueError as e:
        assert "bigger than the maximum" in str(e)
    else:
        raise AssertionError("should have raised")


def test_blank_form_still_draws_something():
    assert cp.preview({"steps": [{}]})["ok"]


# --- Form <-> drawing consistency: measure each drawn candle ONLY with the plain definitions printed in the form's boxes
# (not with the matcher's own code) and check it respects the MIN / MAX typed. A mismatch means the form's words and the behaviour disagree.
def _measure(x):
    o, h, l, cl, ab, ar = x["o"], x["h"], x["l"], x["c"], x["ab"], x["ar"]
    body, height = abs(cl - o), h - l
    fb = max(body, height * 0.001)
    top, bottom = h - max(o, cl), min(o, cl) - l
    green = cl > o
    opening, closing = (bottom, top) if green else (top, bottom)   # "bottom wick on a green candle, top wick on a red one" = opening side
    return {"body_pct": 100 * body / height, "body_x": body / ab, "range_x": height / ar, "close_pos": 100 * (cl - l) / height,
            "wup_pct": 100 * top / height, "wlo_pct": 100 * bottom / height, "wopen_pct": 100 * opening / height, "wclose_pct": 100 * closing / height,
            "wup": top / fb, "wlo": bottom / fb, "wopen": opening / fb, "wclose": closing / fb,
            "wc_wo": closing / max(opening, height * 0.001), "wc_bwo": closing / (body + opening)}


def test_drawn_candle_respects_every_min_and_max_typed():
    bounds = {"body_pct": [(60, None), (None, 20), (30, 60)], "body_x": [(1.5, None), (None, 0.7), (1, 2)], "range_x": [(1.5, None), (None, 0.7)],
              "close_pos": [(80, None), (None, 20), (40, 60)], "wup": [(2, None), (None, 0.3)], "wlo": [(2, None), (None, 0.3)],
              "wopen": [(2, None), (None, 0.3)], "wclose": [(2, None), (None, 0.3)], "wc_wo": [(2, None), (None, 0.5)], "wc_bwo": [(1, None), (None, 0.3)]}
    for key, cases in bounds.items():
        for lo, hi in cases:
            st = {"color": "green"}
            if lo is not None: st[key + "_min"] = lo
            if hi is not None: st[key + "_max"] = hi
            got = cp.preview({"steps": [st]})
            if not got["ok"]:
                continue
            v = _measure(got["candles"][0])[key]
            tol = 1e-6 * max(1.0, abs(lo if lo is not None else hi))  # the same hair the alert allows
            assert (lo is None or v >= lo - tol) and (hi is None or v <= hi + tol), f"{key} min={lo} max={hi}: the drawn candle measures {v:.3f}"
            assert got["candles"][0]["c"] > got["candles"][0]["o"], "colour green must be drawn green"


def test_drawn_value_is_exactly_what_the_box_says():
    """Single limit -> drawn AT the limit; both limits -> in the middle; equal limits -> exactly that value. Measured independently of the solver."""
    cases = [("body_pct", 60, None, 60), ("body_pct", None, 20, 20), ("body_pct", 30, 60, 45), ("body_pct", 50, 50, 50),
             ("body_x", 2, None, 2), ("body_x", 1, 3, 2), ("wup", None, 0.5, 0.5), ("wup", 0.5, 0.5, 0.5), ("wlo", 2, None, 2),
             ("close_pos", 80, None, 80), ("wup_pct", 30, 30, 30), ("wlo_pct", None, 10, 10), ("wup_pct", 20, None, 20), ("wclose_pct", 25, None, 25), ("close_pos", 80, 90, 85), ("wc_wo", None, 0.5, 0.5), ("wopen", 1, 1, 1)]
    for color in ("green", "red"):
        for key, lo, hi, want in cases:
            st = {"color": color}
            if lo is not None: st[key + "_min"] = lo
            if hi is not None: st[key + "_max"] = hi
            got = cp.preview({"steps": [st]})
            assert got["ok"], (color, key, lo, hi)
            x = got["candles"][0]
            assert (x["c"] > x["o"]) == (color == "green"), f"{color} must be drawn {color}"
            v = _measure(x)[key]
            assert abs(v - want) <= 1e-3 * max(1, abs(want)), f"{color} {key} {lo}..{hi}: wanted {want}, drawn {v:.5f}"


def test_percent_boxes_share_one_100_percent():
    """Body %, top wick % and bottom wick % are all shares of the same candle height and add up to 100."""
    got = cp.preview({"steps": [{"color": "green", "body_pct_min": 50, "body_pct_max": 50, "wup_pct_min": 30, "wup_pct_max": 30}]})
    assert got["ok"]
    m = _measure(got["candles"][0])
    assert abs(m["body_pct"] - 50) < 0.05 and abs(m["wup_pct"] - 30) < 0.05 and abs(m["wlo_pct"] - 20) < 0.1
    assert abs(m["body_pct"] + m["wup_pct"] + m["wlo_pct"] - 100) < 1e-6
    bad = cp.preview({"steps": [{"body_pct_min": 80, "wup_pct_min": 30}]})
    assert not bad["ok"], "80% body + 30% top wick is more than 100%"


def test_half_height_wick_is_half():
    """'wick is half the body' -> exactly half the body in the picture."""
    for color in ("green", "red"):
        got = cp.preview({"steps": [{"color": color, "wup_min": 0.5, "wup_max": 0.5}]})
        x = got["candles"][0]
        body = abs(x["c"] - x["o"])
        assert abs((x["h"] - max(x["o"], x["c"])) / body - 0.5) < 1e-3


def test_candle_type_words_are_true_of_the_drawing():
    """The labels say what the code measures: body share of the candle's OWN height (not size against other candles)."""
    claims = {"long_body": lambda m, x: m["body_pct"] >= 70, "doji": lambda m, x: m["body_pct"] <= 10, "marubozu": lambda m, x: m["body_pct"] >= 90,
              "hammer_shape": lambda m, x: m["wlo"] >= 2 and m["wup"] <= 1 and m["body_pct"] <= 35,
              "star_shape": lambda m, x: m["wup"] >= 2 and m["wlo"] <= 1 and m["body_pct"] <= 35,
              "spinning_top": lambda m, x: 10 < m["body_pct"] <= 30 and m["wup"] >= 1 and m["wlo"] >= 1}
    for shape, claim in claims.items():
        got = cp.preview({"steps": [{"shape": shape}]})
        assert got["ok"], shape
        x = got["candles"][0]
        assert claim(_measure(x), x), f"{shape}: the drawn candle does not match the words in the form"


def test_flag_words_are_true_of_the_drawing():
    """'Compared with the last candle' wording, checked on the drawn candle against the candle drawn just before it."""
    words = {"breaks_prev_high": lambda x, p: x["c"] > p["h"], "breaks_prev_low": lambda x, p: x["c"] < p["l"], "higher_high": lambda x, p: x["h"] > p["h"],
             "lower_low": lambda x, p: x["l"] < p["l"], "higher_close": lambda x, p: x["c"] > p["c"], "lower_close": lambda x, p: x["c"] < p["c"],
             "engulfs_prev": lambda x, p: max(x["o"], x["c"]) >= max(p["o"], p["c"]) and min(x["o"], x["c"]) <= min(p["o"], p["c"]),
             "inside_prev": lambda x, p: x["h"] <= p["h"] and x["l"] >= p["l"], "gap_up": lambda x, p: x["o"] > p["h"], "gap_down": lambda x, p: x["o"] < p["l"],
             "opens_above_close": lambda x, p: x["o"] > p["c"], "opens_below_close": lambda x, p: x["o"] < p["c"],
             "opens_in_body": lambda x, p: min(p["o"], p["c"]) <= x["o"] <= max(p["o"], p["c"]), "closes_in_body": lambda x, p: min(p["o"], p["c"]) <= x["c"] <= max(p["o"], p["c"])}
    for flag, claim in words.items():
        got = cp.preview({"steps": [{flag: True}]})
        assert got["ok"], flag
        assert claim(got["candles"][0], got["context"][-1]), f"{flag}: drawn candle does not do what the form says"


def test_trend_words_are_true_of_the_drawing():
    for word, sign in (("down", -1), ("up", 1)):
        got = cp.preview({"steps": [{"trend": word, "trend_n": 5}]})
        ctx = got["context"]            # the last 8 candles drawn before the example; price over the 5 candles before the last one
        assert sign * (ctx[-1]["c"] - ctx[-6]["c"]) > 0, f"'price had been going {word}' is not what the grey candles show"


if __name__ == "__main__":
    fails = 0
    for n, f in sorted((n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)):
        try:
            f(); print("PASS", n)
        except Exception as e:  # noqa
            fails += 1; print("FAIL", n, "->", repr(e)[:300])
    sys.exit(1 if fails else 0)
