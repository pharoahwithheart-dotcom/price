"""Candle 2's first lower candle is compared with candle 1's LAST lower candle (the real one before it), in the drawing too."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candle_preview as cp
r = cp.preview({"steps": [{"mult": 2, "color": "red", "inner_last": {"mult": 1, "range_prev_x_min": 1}},
                          {"mult": 2, "color": "green", "wopen_min": 1, "closes_in_body": True, "inner_first": {"mult": 1, "range_prev_x_max": 0.8}}]})
assert r["ok"] and not r["skipped"], r
a, b = r["candles"]
h = lambda x: x["h"] - x["l"]
ratio = h(b["inner"][0]) / h(a["inner"][1])
assert 0.6 < ratio <= 0.8 + 1e-3, ratio
assert abs(b["inner"][0]["pins"][0]["val"] - ratio) < 1e-6
assert h(a["inner"][1]) >= h(a["inner"][0]) - 1e-6
print("ok")
