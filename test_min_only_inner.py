"""Typing only a MIN (no max) on an inner candle must not make the drawing blow up (it once drew candles thousands of times too big)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candle_preview as cp

rule = {"steps": [{"color": "red", "wopen_min": 0.5, "wopen_max": 0.5, "mult": 2, "inner_last": {"range_prev_x_min": 1.01}},
                  {"color": "green", "wopen_min": 2, "wopen_max": 3, "mult": 2, "inner_first": {"wclose_min": 0.3, "wclose_max": 0.3},
                   "inner_last": {"wopen_min": 0.2, "breaks_prev_high": True}}]}
for lo, hi in ((0.2, None), (3, None), (None, 0.5), (0.3, 0.6), (2, 3), (0.7, 0.9), (0.2, 0.2)):  # any min and/or max, not just 0.2
    il = {"breaks_prev_high": True}
    if lo is not None: il["wopen_min"] = lo
    if hi is not None: il["wopen_max"] = hi
    rule["steps"][1]["inner_last"] = il
    r = cp.preview(rule)
    assert r["ok"] and not r["skipped"], (lo, hi, r)
    ps = [v for c in r["candles"] for z in [c] + c["inner"] for v in (z["o"], z["h"], z["l"], z["c"])]
    assert max(ps) - min(ps) < 20, (lo, hi, min(ps), max(ps))
    last = r["candles"][1]["inner"][1]
    wo = [p["val"] for p in last["pins"] if p["key"] == "wopen"][0]
    assert (lo is None or wo >= lo - 1e-6) and (hi is None or wo <= hi + 1e-6), (lo, hi, wo)
print("ok")
