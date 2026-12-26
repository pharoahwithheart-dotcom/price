"""In the live drawing, a candle that 'closes above the previous high' clears it visibly (not just touching), and a candle that only carries such a yes/no box is not drawn as an 'any' candle."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candle_preview as cp

r = cp.preview({"steps": [{"color": "red"}, {"color": "green", "breaks_prev_high": True}]})
assert r["ok"] and r["candles"][1]["c"] >= r["candles"][0]["h"] + 0.1, r["candles"]
assert r["candles"][1]["flags"] == ["breaks_prev_high"] and r["candles"][0]["flags"] == []
r = cp.preview({"steps": [{"color": "red", "mult": 2}, {"color": "green", "mult": 2, "inner_last": {"breaks_prev_high": True}}]})
f, l = r["candles"][1]["inner"]  # the first 5m (undescribed) then the last 5m (only a yes/no box)
assert l["c"] >= f["h"] + 0.1 and l["flags"] == ["breaks_prev_high"] and f["flags"] == [], (f, l)
r = cp.preview({"steps": [{"color": "green"}, {"color": "red", "breaks_prev_low": True}]})
assert r["candles"][1]["c"] <= r["candles"][0]["l"] - 0.1, r["candles"]
# impossible with a gap (exact height ratio) still draws something valid rather than nothing
r = cp.preview({"steps": [{"color": "red"}, {"color": "green", "breaks_prev_high": True, "range_prev_x_min": 1, "range_prev_x_max": 1}]})
assert r["ok"] and not r["skipped"], r
print("ok")
# a green first candle is drawn climbing OUT of the grey candles (like a red one falls out below), not inside them
import time
g = cp.preview({"steps": [{"color": "green", "mult": 2, "wopen_max": 0.5}]})
c = g["candles"][0]; ctx = g["context"]
assert min(c["o"], c["c"]) >= max(x["h"] for x in ctx[-2:]) - 1.6 or c["c"] > max(x["h"] for x in ctx), (c, ctx[-1])
assert c["c"] > max(x["h"] for x in ctx)
rd = cp.preview({"steps": [{"color": "red", "mult": 2, "wopen_max": 0.5}]})
assert rd["candles"][0]["c"] < min(x["l"] for x in rd["context"])
# the drawing appears quickly (it used to take 3-5 s)
t = time.time(); cp.preview({"steps": [{"color": "red", "mult": 2, "wopen_max": 0.5, "inner_last": {"range_prev_x_min": 1, "wclose_max": 0.5}}]}); assert time.time() - t < 2.0
print("ok2")
