"""Live drawing for the custom candle form. Kept OUT of candles.py on purpose: the alert detection must stay independent and import nothing but time.
It only READS candles.py.

What it draws is EXACT, not a typical example:
  * colour is the colour you chose;
  * every number you type is drawn at that value: a MIN only is drawn at the minimum, a MAX only at the maximum, a MIN and a MAX in the middle
    of the two (equal = exactly that value). Candle types are drawn at the limit their label states (mostly body = body 70%, doji = 10%, ...);
  * what the form does not constrain is filler: a normal-sized body, small wicks, opening at the previous close, and is reported as free.
The candle is solved numerically, and every candle is proven by the REAL matcher (cdl._candle_parts), so it can never disagree with the alert.
Each candle also returns "pins": what you asked for next to what was drawn, so any limit that cannot be met together with your other boxes shows."""
import math
import random
import os, time

import candles as cdl

MET_KEYS = ("body_pct", "wup_pct", "wlo_pct", "wopen_pct", "wclose_pct", "body_x", "range_x", "close_pos", "wup", "wlo", "wopen", "wclose", "wc_wo", "wc_bwo", "move_pct", "body_prev_x", "body_prev_h_x", "range_prev_x")  # volume is never drawn
SIZE_KEYS = ("body_x", "range_x", "move_pct", "body_prev_x", "body_prev_h_x", "range_prev_x")
DEFAULTS = {"body_x": 1.0, "wup": 0.0, "wlo": 0.0}


def _preview_history(P: float, first: dict, n_hist: int = 40) -> list:
    """A quiet market around price P: every candle has body 1.0 and height 2.0, so 'normal size' is exactly 1.0 (height 2.0). If the first candle asks for
    'after a drop/rise' or a previous-candle colour, the candles just before it are built that way."""
    tr = first.get("trend")
    tn = first.get("trend_n", 5) if tr else 0
    dirn = 1 if tr == "up" else -1 if tr == "down" else 0
    pc = first.get("prev_color") or next((v for k, v in cdl.PREV_COLOR_OF_FLAG.items() if first.get(k)), None)
    up_first = first.get("color") == "green" and not tr and not pc  # a green first candle gets a market that sits BELOW it, so it climbs out of the grey instead of sitting inside it (a red one already falls out below)
    cs, state = [], {"price": P - 1.0 if up_first else P, "t": 1_700_000_000}

    def add(body, wu, wl):
        o = state["price"]
        c = o + body
        cs.append([state["t"], o, max(o, c) + wu, min(o, c) - wl, c, 1.0])
        state["price"], state["t"] = c, state["t"] + 300

    for i in range(n_hist - tn - 1 + (1 if up_first else 0)):
        add(1.0 if i % 2 == 0 else -1.0, 0.5, 0.5)
    for i in range(tn):
        add(float(dirn) if dirn else (1.0 if i % 2 == 0 else -1.0), 0.5, 0.5)
    sgn = (1 if pc == "green" else -1) if pc else (dirn or (1 if len(cs) % 2 == 0 else -1))
    add(sgn * (0.6 if dirn and sgn != dirn else 1.0), 0.7 if dirn and sgn != dirn else 0.5, 0.7 if dirn and sgn != dirn else 0.5)
    return cs


def _metrics(o, h, l, c, before):
    """The same definitions as printed in the form (and used by candles._candle_parts), for a candle that follows `before`."""
    ref, prev = before[-cdl.LOOKBACK:], before[-1]
    ab, ar = cdl._avg([cdl._body(x) for x in ref]), cdl._avg([cdl._range(x) for x in ref])
    body, rng = abs(c - o), max(h - l, 1e-12)
    fb = max(body, rng * 0.001)
    wo, wc = ((o - l, h - c) if c > o else (h - o, c - l) if c < o else (None, None))
    pb = cdl._body(prev)
    return ({"body_pct": body / rng * 100, "body_x": body / ab if ab > 0 else None, "range_x": rng / ar if ar > 0 else None, "close_pos": (c - l) / rng * 100,
             "wup_pct": (h - max(o, c)) / rng * 100, "wlo_pct": (min(o, c) - l) / rng * 100,
             "wopen_pct": None if wo is None else wo / rng * 100, "wclose_pct": None if wc is None else wc / rng * 100,
             "wup": (h - max(o, c)) / fb, "wlo": (min(o, c) - l) / fb,
             "wopen": None if wo is None else wo / fb, "wclose": None if wc is None else wc / fb,
             "wc_wo": None if wo is None else wc / max(wo, rng * 0.001), "wc_bwo": None if wo is None else wc / (body + wo),
             "move_pct": body / o * 100 if o else None, "body_prev_x": body / pb if pb > 0 else None, "body_prev_h_x": body / cdl._range(prev) if cdl._range(prev) > 0 else None, "range_prev_x": rng / cdl._range(prev)}, ab, ar)


def _intervals(st):
    """-> (iv, pinned, why): iv[k] = [lo, hi] allowed range; pinned = the numbers that are drawn exactly (typed boxes, and what a candle type's label states);
    why[k] = 'box' or 'shape'. A candle type's other limits only bound the filler."""
    iv, pinned, why = {}, set(), {}

    def put(k, lo=None, hi=None, pin=False, src="box"):
        cur = iv.setdefault(k, [None, None])
        if lo is not None:
            cur[0] = lo if cur[0] is None else max(cur[0], lo)
        if hi is not None:
            cur[1] = hi if cur[1] is None else min(cur[1], hi)
        if pin:
            pinned.add(k)
            why.setdefault(k, src)
    for k in MET_KEYS:
        lo, hi = st.get(k + "_min"), st.get(k + "_max")
        if lo is not None or hi is not None:
            put(k, lo, hi, True, "box")
    sh = st.get("shape")
    if sh == "long_body":
        put("body_pct", lo=70, pin=True, src="shape")
    elif sh == "doji":
        put("body_pct", hi=10, pin=True, src="shape")
    elif sh == "marubozu":
        put("body_pct", lo=90, pin=True, src="shape")
    elif sh == "hammer_shape":
        put("wlo", lo=2, pin=True, src="shape"); put("wup", hi=1); put("body_pct", hi=35)
    elif sh == "star_shape":
        put("wup", lo=2, pin=True, src="shape"); put("wlo", hi=1); put("body_pct", hi=35)
    elif sh == "spinning_top":
        put("body_pct", lo=10.01, hi=30); put("wup", lo=1); put("wlo", lo=1)
    return iv, pinned, why


def _widen(st, frac):
    """Where a box has the SAME min and max (an exact value), real candles almost never hit it to the last decimal, so the search is allowed a hair of room."""
    s = dict(st)
    for k in MET_KEYS:
        lo, hi = s.get(k + "_min"), s.get(k + "_max")
        if lo is not None and hi is not None and lo == hi:
            d = frac * max(1.0, abs(lo))
            s[k + "_min"], s[k + "_max"] = lo - d, hi + d
    return s


_MARGIN = [0.0]  # when a box says "closes above the previous high" (or below the previous low), the drawing keeps a visible gap this big (normal body = 1); the alert itself stays exact


def _inset(hist, st):
    """The history with the previous candle's high raised (or low lowered) by the margin, so a drawn candle that "breaks" it does so visibly."""
    m = _MARGIN[0]
    if not m or not hist or not (st.get("breaks_prev_high") or st.get("breaks_prev_low")):
        return hist
    t, o, h, l, c, v = (list(hist[-1]) + [0] * 6)[:6]
    if st.get("breaks_prev_high"):
        h = h + m  # the candle has to close above this raised line, so it clears the real high by at least the margin
    if st.get("breaks_prev_low"):
        l = l - m
    return list(hist[:-1]) + [(t, o, h, l, c, v)]


def _ok(hist, row, st):
    return cdl._candle_parts(_inset(hist, st) + [row], st, False) is not None


def _flags(st):
    """The yes/no conditions set on a candle (they count as describing it, even with no number typed)."""
    return [k for k in cdl.FLAG_TEXT if st.get(k)] + (["prev_color"] if st.get("prev_color") else []) + (["shape"] if st.get("shape") else [])


def _target(lo, hi):
    if lo is not None and hi is not None:
        return lo if hi <= lo else (lo + hi) / 2
    return lo if lo is not None else hi


def _clip(iv, k, v):
    lo, hi = iv.get(k, [None, None])
    if lo is not None:
        v = max(v, lo)
    if hi is not None:
        v = min(v, hi)
    return v


def _row_cost(row, hist, st, plan):
    """How far `row` is from what `st` asks, for the joint solver (None = rejected for a reason numbers cannot fix, e.g. colour)."""
    iv, pins, _why = plan
    m = _metrics(row[1], row[2], row[3], row[4], hist)[0]
    miss = 0.0
    if not _ok(hist, row, st):
        for k, (lo_, hi_) in iv.items():
            v_ = m.get(k)
            if v_ is None:
                return None
            if lo_ is not None and v_ < lo_:
                miss += (lo_ - v_) / max(1.0, abs(lo_))
            if hi_ is not None and v_ > hi_:
                miss += (v_ - hi_) / max(1.0, abs(hi_))
        if miss <= 0:
            return None
    c = 0.0
    for k, tv in pins.items():
        v = m.get(k)
        if v is None:
            return None
        lo_, hi_ = iv.get(k, (None, None))
        tol = 1e-3 if (lo_ is not None and lo_ == hi_) else 0.3  # an exact value is hit to the decimal; a one-sided limit (only a min or only a max) is just aimed at, close is fine
        c += ((v - tv) / (tol * max(1.0, abs(tv)))) ** 2
    return c + (1e12 * (1 + miss) if miss > 0 else 0.0)


def _preview_once(raw: dict, budget_s: float = 2.2) -> dict:
    """raw = the custom form's rule. Returns {"ok": True, "context": [...], "candles": [{o,h,l,c,ab,ar,pins}], "skipped": [...]} (prices relative to a
    base price, normal body = 1 unit) or {"ok": False, "reason": ...}. Raises ValueError for an invalid form (same messages as saving)."""
    rule = cdl.clean_rule(raw)
    steps = [dict(st) for st in (rule.get("steps") or [rule])]
    skipped = []
    inners = {}  # step index -> the lower time frame candles inside it that the drawing can show (equal sizes that divide the candle, 2 to 6 of them)
    for i, st in enumerate(steps):
        f, l_ = st.pop("inner_first", None), st.pop("inner_last", None)
        if f is None and l_ is None:
            continue
        k = st.get("mult") or 1
        js = {(x.get("mult") or 1) for x in (f, l_) if x}
        j = js.pop() if len(js) == 1 else None
        n_in = k // j if j else 0
        for x in (f, l_):
            for kk in ("vol_x", "vol_prev_x"):
                for sfx in ("_min", "_max"):
                    if x and x.pop(kk + sfx, None) is not None and "volume" not in skipped:
                        skipped.append("volume")
        if j and k % j == 0 and 2 <= n_in <= 6:
            inners[i] = {"f": f or {}, "l": l_ or {}, "j": j, "n": n_in, "has_f": f is not None, "has_l": l_ is not None}
        elif "inner" not in skipped:
            skipped.append("inner")  # lower time frame candles inside are enforced by the alert but not drawn
    implied = set()  # candles whose colour you did not set but the next candle's settings need
    for i in range(1, len(steps)):  # the colour a candle needs its PREVIOUS candle to have is the previous candle's colour
        need = steps[i].get("prev_color") or next((v for k, v in cdl.PREV_COLOR_OF_FLAG.items() if steps[i].get(k)), None)
        if need and not steps[i - 1].get("color"):
            steps[i - 1]["color"] = need
            implied.add(i - 1)
    for st in steps:
        for k in ("vol_x", "vol_prev_x"):
            for sfx in ("_min", "_max"):
                if st.pop(k + sfx, None) is not None and "volume" not in skipped:
                    skipped.append("volume")
    if rule.get("hour_from") is not None or rule.get("days") or rule.get("window_min"):
        skipped.append("times")
    n = len(steps)
    STAGES = (0.10, 0.01, 1e-3, 1e-4, 5e-7)
    stage_steps = [[_widen(st, f) for st in steps] for f in STAGES]
    seed_steps = stage_steps[0]
    stage_steps.insert(0, [{k: v for k, v in st.items() if k == 'color'} for st in steps])  # first pass: aim at the numbers only, tighten to the real rule after
    plans = []
    for st in steps:
        iv, pinned, why = _intervals(st)
        if any(lo is not None and hi is not None and lo > hi for lo, hi in iv.values()):
            return {"ok": False, "reason": "Two of your boxes ask for opposite things (a minimum above a maximum once the candle type is counted).", "skipped": skipped}
        plans.append((iv, {k: _target(*iv[k]) for k in pinned}, why))
    # price level: only 'move %' depends on it. If both a move % and a body size vs normal are typed, pick the level that makes them agree.
    P0 = 1000.0
    for st, (iv, pins, why) in zip(steps, plans):
        if "move_pct" in pins:
            P0 = (pins.get("body_x", DEFAULTS["body_x"]) * 1.0) * 100.0 / pins["move_pct"]
            break
    prices = (P0,) + tuple(p for p in (50.0, 200.0, 1000.0, 5000.0, 20000.0, 100000.0) if abs(p - P0) > 1e-9) if P0 != 1000.0 or any("move_pct" in p[1] for p in plans) else (1000.0,)
    deadline = time.time() + budget_s

    def sample(rng, prev_close, colors):
        col = rng.choice(colors)
        B = math.exp(rng.uniform(math.log(0.05), math.log(6)))

        def wick():
            r = rng.random()
            return 0.0 if r < 0.2 else rng.uniform(0, 0.4) * B if r < 0.45 else B * math.exp(rng.uniform(math.log(0.05), math.log(6)))
        wu, wl = wick(), wick()
        o = prev_close + (rng.uniform(-0.3, 0.3) if rng.random() < 0.55 else rng.uniform(-3.5, 3.5))
        c = o + B if col == "green" else o - B
        return o, max(o, c) + wu, min(o, c) - wl, c

    def seeds(i, hist, rng):
        """Candles that pass the real matcher (any size and shape): where the exact solver starts from."""
        st, colors = seed_steps[i], ([steps[i]["color"]] if steps[i].get("color") else ["green", "red"])
        found, tried = [], 0
        for limit in (2500, 22000):
            while tried < limit and len(found) < 40 and time.time() < deadline:
                for _ in range(100):
                    o, h, l, c = sample(rng, hist[-1][4], colors)
                    tried += 1
                    row = [hist[-1][0] + 300, o, h, l, c, 1.0]
                    if _ok(hist, row, st):
                        found.append(row)
            if len(found) >= 8 or time.time() >= deadline:
                break
        found.sort(key=lambda r: (abs(abs(r[4] - r[1]) - 1.0), abs(r[1] - hist[-1][4])))  # closest to a normal candle opening at the previous close
        found = found[:5]
        # starting points that do not pass yet: the solver walks them to the numbers (narrow combinations are rarely hit by chance)
        pc = hist[-1][4]
        for _ in range(10):
            col = rng.choice(colors)
            B = math.exp(rng.uniform(math.log(0.2), math.log(4)))
            u, lw = rng.uniform(0, 1.5) * B, rng.uniform(0, 1.5) * B
            o = pc + rng.uniform(-0.3, 0.3)
            c = o + B if col == "green" else o - B
            found.append([hist[-1][0] + 300, o, max(o, c) + u, min(o, c) - lw, c, 1.0])
        return found

    def refine(i, seed, hist, rng):
        for first in (1, 0):  # 1: start from a candle the matcher already accepts; 0: start from the numbers alone
            row = refine_from(i, seed, hist, rng, first)
            if row is not None:
                return row
        return None

    def refine_from(i, seed, hist, rng, first):
        """Solve for the candle that hits every pinned number as exactly as possible while the real matcher still accepts it."""
        iv, pins, why = plans[i]
        prev_close, t = hist[-1][4], hist[-1][0] + 300
        color = 1 if seed[4] > seed[1] else -1
        B0 = abs(seed[4] - seed[1])
        x = [B0, (seed[2] - max(seed[1], seed[4])) / B0, (min(seed[1], seed[4]) - seed[3]) / B0, seed[1] - prev_close]

        def build(x):
            B, u, lw, off = x
            o = prev_close + off
            c = o + color * B
            return [t, o, max(o, c) + u * B, min(o, c) - lw * B, c, 1.0]

        def cost(x, st):
            if x[0] <= 1e-9 or x[1] < 0 or x[2] < 0:
                return None
            row = build(x)
            m = _metrics(row[1], row[2], row[3], row[4], hist)[0]
            miss = 0.0
            if not _ok(hist, row, st):
                # not accepted yet: measure how far outside the limits it is, so the search can walk back inside them
                for k, (lo_, hi_) in iv.items():
                    v_ = m.get(k)
                    if v_ is None:
                        return None
                    if lo_ is not None and v_ < lo_:
                        miss += (lo_ - v_) / max(1.0, abs(lo_))
                    if hi_ is not None and v_ > hi_:
                        miss += (v_ - hi_) / max(1.0, abs(hi_))
                if miss <= 0:
                    return None  # rejected for a reason the numbers cannot fix (colour, trend, comparison with the last candle)
            c = 0.0
            for k, tv in pins.items():
                v = m.get(k)
                if v is None:
                    return None
                c += ((v - tv) / (1e-3 * max(1.0, abs(tv)))) ** 2
            w = 1e-4  # weak pull of what the boxes do not say: a normal body, small wicks, opening at the previous close
            if not any(k in pins for k in SIZE_KEYS) and m["body_x"] is not None:
                c += w * (m["body_x"] - _clip(iv, "body_x", DEFAULTS["body_x"])) ** 2
            for k in ("wup", "wlo"):
                if k not in pins:
                    c += w * ((m[k] - _clip(iv, k, DEFAULTS[k])) / 0.3) ** 2
            return c + w * x[3] ** 2 + (1e12 * (1 + miss) if miss > 0 else 0.0)
        best = x
        for si, ss in enumerate(stage_steps):
            if si < first:
                continue
            st = ss[i]
            bc, step, stall = cost(best, st), 0.3 if si == first else 0.05, 0
            if bc is None:
                if si == len(stage_steps) - 1:
                    return None
                continue
            for _ in range(6000 if si == len(stage_steps) - 1 else 1500):
                if step < 1e-10 or stall > 900 or time.time() > deadline:
                    break
                y = list(best)
                for j in range(4):
                    if rng.random() < 0.6:
                        g = rng.gauss(0, step)
                        y[j] = best[j] * math.exp(g) if j == 0 else max(0.0, best[j] + g * max(best[j], 0.2)) if j in (1, 2) else best[j] + g * 0.5
                cy = cost(y, st)
                if cy is not None and cy < bc:
                    best, bc, step, stall = y, cy, min(step * 1.5, 1.0), 0
                else:
                    step, stall = max(step * 0.985, 1e-12), stall + 1
        row = build(best)
        return row if _ok(hist, row, stage_steps[-1][i]) else None

    def pins_report(i, row, hist):
        st, (iv, pins, why) = steps[i], plans[i]
        m = _metrics(row[1], row[2], row[3], row[4], hist)[0]
        out = []
        if st.get("color"):
            out.append({"key": "color", "want": st["color"], "got": "green" if row[4] > row[1] else "red", "ok": True, "implied": i in implied})
        for k in sorted(pins):
            v, tv = m[k], pins[k]
            out.append({"key": k, "lo": iv[k][0], "hi": iv[k][1], "target": tv, "val": v, "src": why[k], "hit": abs(v - tv) <= 1e-3 * max(1.0, abs(tv)), "ok": True,
                        "exact": iv[k][0] is not None and iv[k][0] == iv[k][1]})
        return out

    mixed = cdl.uses_mult(rule)
    frames = {}
    inner_out = {}
    inner_plans = {}
    for i_, inf_ in inners.items():
        pl = []
        for key in ("f", "l"):
            iv_, pinned_, why_ = _intervals(inf_[key])
            pl.append((iv_, {k_: _target(*iv_[k_]) for k_ in pinned_}, why_))
        inner_plans[i_] = pl

    def pins_generic(row, hist, st, plan):
        iv, pins, why = plan
        m = _metrics(row[1], row[2], row[3], row[4], hist)[0]
        out = []
        if st.get("color"):
            out.append({"key": "color", "want": st["color"], "got": "green" if row[4] > row[1] else "red", "ok": True, "implied": False})
        for k in sorted(pins):
            v, tv = m[k], pins[k]
            out.append({"key": k, "lo": iv[k][0], "hi": iv[k][1], "target": tv, "val": v, "src": why[k], "hit": abs(v - tv) <= 1e-3 * max(1.0, abs(tv)), "ok": True,
                        "exact": iv[k][0] is not None and iv[k][0] == iv[k][1]})
        return out

    def joint(i, hist, rng, P, prev=None):
        """A candle AND the lower time frame candles inside it, solved TOGETHER: the bigger candle is exactly the inner candles put end to end (it opens where the first
        opens, closes where the last closes, reaches their highest high and lowest low), and the real matcher accepts the bigger candle and each inner candle you described."""
        inf = inners[i]
        n, S, t0 = inf["n"], hist[-1][4], hist[-1][0] + 300
        st_f, st_l = inf["f"], inf["l"]
        hj = _preview_history(P, st_f if inf["has_f"] else st_l)
        d_ = S - hj[-1][4]
        hj = [[x[0], x[1] + d_, x[2] + d_, x[3] + d_, x[4] + d_, x[5]] for x in hj]
        if prev and prev[-1]["j"] == inf["j"] and abs(prev[-1]["row"][4] - S) < 1e-9:  # the lower candle right before this candle's first one is the REAL last one of the candle before (that is what the alert compares with)
            hj = hj[:-1] + [[hj[-1][0]] + list(prev[-1]["row"][1:])]
        plan_p, (plan_f, plan_l) = plans[i], inner_plans[i]
        stages = []
        for si, ss in enumerate(stage_steps):
            if si == 0:
                stages.append((ss[i], {k: v for k, v in st_f.items() if k == "color"}, {k: v for k, v in st_l.items() if k == "color"}))
            else:
                fr = STAGES[si - 1]
                stages.append((ss[i], _widen(st_f, fr), _widen(st_l, fr)))

        def build(x, sg):
            rows, pc = [], S
            for t in range(n):
                B, u, lw = x[3 * t:3 * t + 3]
                o = pc
                c = o + sg[t] * B
                rows.append([hj[-1][0] + 300 * (t + 1), o, max(o, c) + u * B, min(o, c) - lw * B, c, 1.0])
                pc = c
            par = [t0, rows[0][1], max(r[2] for r in rows), min(r[3] for r in rows), rows[-1][4], 1.0]
            return par, rows

        def pinned_wicks(plan, sgn):
            """which wicks (upper, lower) the boxes of this candle pin: those are allowed to be anything; every other wick is pulled to zero (not invented)"""
            pk = set(plan[1]) | set(k for k in plan[0] if plan[0][k][0] is not None or plan[0][k][1] is not None)
            up = bool(pk & {"wup", "wup_pct", "wc_wo", "wc_bwo"}); lo = bool(pk & {"wlo", "wlo_pct", "wc_wo", "wc_bwo"})
            if pk & {"wopen", "wopen_pct"}:
                up, lo = (True, lo) if sgn < 0 else (up, True)
            if pk & {"wclose", "wclose_pct"}:
                up, lo = (up, True) if sgn < 0 else (True, lo)
            return up, lo

        def cost(x, sg, si):
            if any(x[3 * t] <= 1e-9 or x[3 * t + 1] < 0 or x[3 * t + 2] < 0 for t in range(n)):
                return None
            par, rows = build(x, sg)
            sp, sf, sl = stages[si]
            tot = _row_cost(par, hist, sp, plan_p)
            if tot is None:
                return None
            if inf["has_f"]:
                c1 = _row_cost(rows[0], hj, sf, plan_f)
                if c1 is None:
                    return None
                tot += c1
            if inf["has_l"]:
                c2 = _row_cost(rows[-1], hj + rows[:-1], sl, plan_l)
                if c2 is None:
                    return None
                tot += c2
            for t in range(n):  # an inner candle keeps a normal-looking body (about the size of the recent ones), never a dot
                lb = abs(math.log(x[3 * t]))
                tot += 0.002 * lb ** 2 + 0.3 * max(0.0, lb - 1.2) ** 2  # a dot or a giant is never a normal-looking candle, however tidy its wicks
            for t in range(n):  # a wick nobody asked for stays empty; a candle you did not describe may carry the big candle's wicks (cheaply), a described one may not
                spec_t = (plan_f if inf["has_f"] else None) if t == 0 else (plan_l if inf["has_l"] else None) if t == n - 1 else None
                if spec_t is None:
                    tot += 0.002 * (x[3 * t + 1] ** 2 + x[3 * t + 2] ** 2)
                else:
                    pu, pl = pinned_wicks(spec_t, sg[t])
                    tot += 0.05 * ((0 if pu else x[3 * t + 1]) ** 2 + (0 if pl else x[3 * t + 2]) ** 2)
            return tot
        last = len(stages) - 1
        jall = min(time.time() + 6.0, deadline + 3.0)
        found = []
        _t0 = time.time()
        for attempt in range(6):
            jdead = min(time.time() + 1.6, jall)  # several tries with different colour guesses; the cleanest one (fewest unrequested wicks) wins
            start, sbest = None, None
            tstart = time.time() + 0.9  # look at many random candidates and start from the one nearest to fitting (not just the first that is valid)
            for _ in range(6000):
                if time.time() > min(jdead, tstart) and start is not None:
                    break
                if time.time() > jdead:
                    break
                sg = [1 if (st_f.get("color") if t == 0 else st_l.get("color") if t == n - 1 else None) == "green" else -1 if (st_f.get("color") if t == 0 else st_l.get("color") if t == n - 1 else None) == "red" else rng.choice((1, -1)) for t in range(n)]
                x = []
                for t in range(n):
                    spec_t = (plan_f if inf["has_f"] else None) if t == 0 else (plan_l if inf["has_l"] else None) if t == n - 1 else None
                    pu, pl = pinned_wicks(spec_t, sg[t]) if spec_t is not None else (True, True)  # a candle nobody described may carry the big candle's wicks; a described one starts with none
                    Bt = math.exp(rng.uniform(math.log(0.05), math.log(10)))
                    ut, lt = rng.uniform(0, 1.5) if pu else 0.0, rng.uniform(0, 1.5) if pl else 0.0
                    if spec_t is not None:  # start with the wicks you asked for already in place (they are multiples of the body)
                        pn = spec_t[1]
                        for kk, w_ in (("wup", 1), ("wlo", 0), ("wopen", 0 if sg[t] > 0 else 1), ("wclose", 1 if sg[t] > 0 else 0)):
                            if kk in pn:
                                if w_:
                                    ut = pn[kk]
                                else:
                                    lt = pn[kk]
                    x += [Bt, ut, lt]
                c0 = cost(x, sg, last)
                if c0 is None:
                    c0 = cost(x, sg, 0)
                    c0 = None if c0 is None else c0 + 1e13
                if c0 is not None and (sbest is None or c0 < sbest):
                    start, sbest = (x, sg), c0
            if start is None:
                continue
            best, sg = start
            for si in range(len(stages)):
                bc = cost(best, sg, si)
                if bc is None:
                    if si == last:
                        break
                    continue
                step, stall = 0.3 if si <= 1 else 0.05, 0
                for _ in range(3500 if si == last else 700):
                    if step < 1e-10 or stall > 600 or time.time() > jdead:
                        break
                    y = list(best)
                    for q in range(3 * n):
                        if rng.random() < 0.5:
                            g = rng.gauss(0, step)
                            y[q] = best[q] * math.exp(g) if q % 3 == 0 else max(0.0, best[q] + g * max(best[q], 0.2))
                    cy = cost(y, sg, si)
                    if cy is not None and cy < bc:
                        best, bc, step, stall = y, cy, min(step * 1.5, 1.0), 0
                    else:
                        step, stall = max(step * 0.985, 1e-12), stall + 1
            fc = cost(best, sg, last)
            if fc is not None and fc < 1e11:
                par, rows = build(best, sg)
                info = []
                for t, r in enumerate(rows):
                    role = "first" if t == 0 else "last" if t == n - 1 else "mid"
                    h_ = hj + rows[:t]
                    spec = st_f if role == "first" and inf["has_f"] else st_l if role == "last" and inf["has_l"] else None
                    pl_ = plan_f if spec is st_f else plan_l
                    info.append({"row": r, "hist": h_, "role": role, "pins": pins_generic(r, h_, spec, pl_) if spec else [], "flags": _flags(spec) if spec else [], "j": inf["j"]})
                found.append((fc, par, info))
                if fc < 0.05 or len(found) >= 3:  # every typed number is hit and nothing odd is drawn: stop here, the drawing must appear at once
                    break
            if time.time() > jall:
                break
        if not found:
            return None
        _, par, info = min(found, key=lambda f: f[0])
        return par, info

    def frame_for(P, i, prev_row):
        """Mixed sizes: each candle is judged against candles of ITS OWN size, so each step gets its own quiet history (body 1, height 2) that ends
        with the candle drawn before it (the same way the matcher builds it from the real candles)."""
        base = _preview_history(P, steps[i])
        if prev_row is None:
            return base
        d = prev_row[1] - base[-2][4]
        out = [[x[0], x[1] + d, x[2] + d, x[3] + d, x[4] + d, x[5]] for x in base[:-1]]
        return out + [[out[-1][0] + 300] + list(prev_row[1:])]

    def solve(i, hist, rng, P=None, prev=None):
        if i == n:
            return []
        cands = []
        if i in inners:
            jr = joint(i, hist, rng, P, prev)
            if jr is not None:
                cands.append((0.0, jr[0], jr[1]))
        for seed in (seeds(i, hist, rng) if not cands else []):
            row = refine(i, seed, hist, rng)
            if row is not None:
                m = _metrics(row[1], row[2], row[3], row[4], hist)[0]
                err = sum(((m[k] - tv) / (1e-3 * max(1.0, abs(tv)))) ** 2 for k, tv in plans[i][1].items())
                cands.append((err, row, None))
            if len(cands) >= 3 or time.time() > deadline:
                break
        for _, row, info in sorted(cands, key=lambda z: z[0]):
            rest = solve(i + 1, frame_for(P, i + 1, row) if mixed and i + 1 < n else hist + [row], rng, P, info)
            if rest is not None:
                frames[i] = hist
                if info is not None:
                    inner_out[i] = info
                else:
                    inner_out.pop(i, None)
                return [row] + rest
        return None

    for P in prices:
        rng = random.Random(11)
        hist = _preview_history(P, steps[0])
        frames.clear()
        inner_out.clear()
        got = solve(0, hist, rng, P)
        if got:
            def rel(r, before):  # prices relative to P, plus the averages the matcher compared THIS candle with (the 20 candles before it)
                ref = before[-cdl.LOOKBACK:]
                return {"o": r[1] - P, "h": r[2] - P, "l": r[3] - P, "c": r[4] - P,
                        "ab": cdl._avg([cdl._body(x) for x in ref]), "ar": cdl._avg([cdl._range(x) for x in ref])}
            drawn = []
            for i, r in enumerate(got):
                fh = frames[i] if mixed else hist + got[:i]
                d = rel(r, fh)
                d["pins"] = pins_report(i, r, fh)
                d["flags"] = _flags(steps[i])
                if steps[i].get("mult"):
                    d["mult"] = steps[i]["mult"]
                if i in inner_out:
                    d["inner"] = [dict(rel(x["row"], x["hist"]), role=x["role"], pins=x["pins"], flags=x["flags"], mult=x["j"]) for x in inner_out[i]]
                elif i in inners and "inner" not in skipped:
                    skipped.append("inner")
                drawn.append(d)
            return {"ok": True, "context": [rel(r, hist[:j]) for j, r in enumerate(hist) if j >= len(hist) - 8], "candles": drawn, "skipped": skipped}
        if time.time() >= deadline:
            break
    return {"ok": False, "reason": "No candle I tried fits all of these settings at once.", "skipped": skipped}


def preview(raw: dict, budget_s: float = 2.2) -> dict:
    """Draws with a visible gap where a box says "closes above the previous high / below the previous low"; if that gap makes the boxes impossible together, draws them touching instead."""
    rule = cdl.clean_rule(raw)
    uses = any(st.get(k) for st in (rule.get("steps") or [rule]) for k in ("breaks_prev_high", "breaks_prev_low")) or any(
        (st.get(w) or {}).get(k) for st in (rule.get("steps") or [rule]) for w in ("inner_first", "inner_last") for k in ("breaks_prev_high", "breaks_prev_low"))
    if not uses:
        return _preview_once(raw, budget_s)
    _MARGIN[0] = 0.12
    try:
        r = _preview_once(raw, budget_s)
    finally:
        _MARGIN[0] = 0.0
    if r.get("ok") and not r.get("skipped"):
        return r
    return _preview_once(raw, budget_s)
