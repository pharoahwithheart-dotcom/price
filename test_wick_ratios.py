"""Closing wick vs opening wick comparisons in the custom candle rule.   Run: python test_wick_ratios.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candles as cdl

BASE = [(1000.0 + 300 * i, 100.0, 100.4, 99.6, 100.0, 5.0) for i in range(30)]


def hit(candle, **rule):
    cs = BASE + [(1000.0 + 300 * 30,) + candle + (5.0,)]
    return cdl.custom_match(cs, cdl.clean_rule({"steps": [rule]}), False)


# candle = (open, high, low, close).  Green: opening wick = open - low, closing wick = high - close.
GREEN = (100.0, 103.0, 99.5, 101.0)   # body 1, opening wick 0.5, closing wick 2  -> 4x the opening wick; 2/(1+0.5) = 1.33x (body + opening wick)
RED = (101.0, 101.5, 98.0, 100.0)     # mirror: body 1, opening wick (top) 0.5, closing wick (bottom) 2


def test_closing_vs_opening_wick():
    for name, c in (("green", GREEN), ("red", RED)):
        assert hit(c, wc_wo_min=3), f"{name}: closing wick is 4x the opening wick, min 3 must match"
        assert not hit(c, wc_wo_min=5), f"{name}: min 5 must NOT match"
        assert hit(c, wc_wo_max=4.5) and not hit(c, wc_wo_max=3), f"{name}: max works"


def test_closing_wick_vs_body_plus_opening_wick():
    for name, c in (("green", GREEN), ("red", RED)):
        assert hit(c, wc_bwo_min=1.0), f"{name}: 1.33x (body + opening wick), min 1 must match"
        assert hit(c, wc_bwo_min=0.5), f"{name}: the 'half is also ok' setting must match"
        assert not hit(c, wc_bwo_min=1.5), f"{name}: min 1.5 must NOT match"


def test_closing_wick_shorter_than_opening_wick_is_just_a_max():
    c = (100.0, 100.6, 98.0, 100.5)  # green, long opening wick (2.0), short closing wick (0.1)
    assert hit(c, wc_wo_max=1.0) and not hit(c, wc_wo_min=1.0)


def test_no_opening_wick_counts_as_very_long_closing_wick():
    c = (100.0, 102.0, 100.0, 100.5)  # green, no opening wick at all, closing wick 1.5
    assert hit(c, wc_wo_min=10), "a missing opening wick must not crash or divide by zero"


def test_a_doji_cannot_be_judged_and_does_not_match():
    assert not hit((100.0, 101.0, 99.0, 100.0), wc_wo_min=1), "no colour means no opening or closing side"


def test_combines_with_other_boxes_and_old_boxes_still_work():
    assert hit(GREEN, color="green", wc_wo_min=3, wclose_min=1, wopen_max=1)
    assert not hit(GREEN, color="red", wc_wo_min=3)



def test_custom_form_is_a_filter_nothing_is_mandatory():
    import candles as c
    r = c.clean_rule({"steps": [{}]})  # nothing filled in: allowed, every candle matches
    assert r.get("name") == ""
    assert c.clean_rule({"hour_from": 8, "steps": [{}]})["hour_to"] == 23  # one side of the hours is enough
    assert c.clean_rule({"hour_to": 8, "steps": [{}]})["hour_from"] == 0


def test_filled_requirements_are_never_skipped():
    import candles as c
    cs = [[1_700_000_000 + 300 * i, 100 + i * 0.01, 100.6 + i * 0.01, 99.8 + i * 0.01, 100.4 + i * 0.01, 10.0] for i in range(40)]
    ok = c.clean_rule({"steps": [{"color": "green"}]})
    assert c.custom_match(cs, ok, True) is not None
    vol = c.clean_rule({"steps": [{"color": "green", "vol_x_min": 1000}]})
    assert c.custom_match(cs, vol, True) is None            # volume too low: no alert
    assert c.custom_match(cs, vol, False) is None           # market has no volume: requirement cannot be met, no alert (it used to be skipped)
    assert c.custom_match(cs, c.clean_rule({"steps": [{"color": "red"}]}), True) is None


def test_close_above_green_and_close_below_red():
    """'Last candle GREEN and this closes above it' / 'last candle RED and this closes below it': if the last candle has the wrong colour (or is a doji) nothing fires."""
    import candles as cdl
    base = [[1_700_000_000 + 300 * i, 100 + (i % 2), 102, 98, 100 + (1 - i % 2), 1.0] for i in range(30)]  # quiet history
    def run(prev, cur, flag):
        cs = base + [[1_700_009_000, *prev, 1.0], [1_700_009_300, *cur, 1.0]]  # candle = o,h,l,c
        return cdl.custom_match(cs, cdl.clean_rule({"steps": [{flag: True}]}), False) is not None
    green, red, doji = (100, 105, 99, 104), (104, 105, 99, 100), (100, 105, 95, 100)
    above = (104, 108, 103, 107)   # closes 107 > 105, the green candle's high
    below = (100, 101, 94, 95)     # closes 95 < 99, the red candle's low
    inside = (101, 104, 100, 103)
    assert run(green, above, "close_above_green") and not run(green, inside, "close_above_green")
    assert not run(red, above, "close_above_green"), "previous candle is red: must not fire even though it closes above it"
    assert not run(doji, above, "close_above_green"), "previous candle has no colour: must not fire"
    assert run(red, below, "close_below_red") and not run(red, inside, "close_below_red")
    assert not run(green, below, "close_below_red"), "previous candle is green: must not fire even though it closes below it"
    assert not run(doji, below, "close_below_red")


if __name__ == "__main__":
    fails = 0
    for n, f in sorted((n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)):
        try:
            f(); print("PASS", n)
        except Exception as e:  # noqa
            fails += 1; print("FAIL", n, "->", repr(e)[:200])
    sys.exit(1 if fails else 0)

