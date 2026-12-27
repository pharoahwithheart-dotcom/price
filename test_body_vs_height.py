"""Body of a candle compared with the previous candle's WHOLE height (wicks included)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candles as cdl
BASE = [(1000.0 + 300 * i, 100.0, 100.4, 99.6, 100.0, 5.0) for i in range(30)]
PREV = (100.0, 104.0, 96.0, 99.0)      # whole height 8, body 1
def hit(candle, **rule):
    cs = BASE + [(1000.0 + 300 * 30,) + PREV + (5.0,), (1000.0 + 300 * 31,) + candle + (5.0,)]
    return cdl.custom_match(cs, cdl.clean_rule({"steps": [rule]}), False)
C = (98.0, 103.0, 97.0, 102.0)         # body 4 = exactly half of 8
assert hit(C, body_prev_h_x_max=0.5) and hit(C, body_prev_h_x_min=0.5, body_prev_h_x_max=0.5)
assert not hit(C, body_prev_h_x_max=0.49) and not hit(C, body_prev_h_x_min=0.51)
assert not hit(C, body_prev_x_max=0.5)  # vs the previous BODY (1) it is 4 times bigger, a different question
print("ok")
