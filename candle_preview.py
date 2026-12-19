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
import time

import candles as cdl

MET_KEYS = ("body_pct", "wup_pct", "wlo_pct", "wopen_pct", "wclose_pct", "body_x", "range_x", "close_pos", "wup", "wlo", "wopen", "wclose", "wc_wo", "wc_bwo", "move_pct", "body_prev_x", "range_prev_x")  # volume is never drawn
SIZE_KEYS = ("body_x", "range_x", "move_pct", "body_prev_x", "range_prev_x")
DEFAULTS = {"body_x": 1.0, "wup": 0.0, "wlo": 0.0}


def _preview_history(P: float, first: dict, n_hist: int = 40) -> list:
    """A quiet market around price P: every candle has body 1.0 and height 2.0, so 'normal size' is exactly 1.0 (height 2.0). If the first candle asks for
    'after a drop/rise' or a previous-candle colour, the candles just before it are built that way."""
    tr = first.get("trend")
    tn = first.get("trend_n", 5) if tr else 0
    dirn = 1 if tr == "up" else -1 if tr == "down" else 0
    pc = first.get("prev_color")
    cs, state = [], {"price": P, "t": 1_700_000_000}

    def add(body, wu, wl):
        o = state["price"]
        c = o + body
        cs.append([state["t"], o, max(o, c) + wu, min(o, c) - wl, c, 1.0])
        state["price"], state["t"] = c, state["t"] + 300

    for i in range(n_hist - tn - 1):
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
             "move_pct": body / o * 100 if o else None, "body_prev_x": body / pb if pb > 0 else None, "range_prev_x": rng / cdl._range(prev)}, ab, ar)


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


def preview(raw: dict, budget_s: float = 2.2) -> dict:
    """raw = the custom form's rule. Returns {"ok": True, "context": [...], "candles": [{o,h,l,c,ab,ar,pins}], "skipped": [...]} (prices relative to a
    base price, normal body = 1 unit) or {"ok": False, "reason": ...}. Raises ValueError for an invalid form (same messages as saving)."""
    rule = cdl.clean_rule(raw)
    steps = [dict(st) for st in (rule.get("steps") or [rule])]
    skipped = []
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
                    if cdl._candle_parts(hist + [row], st, False) is not None:
                        found.append(row)
            if len(found) >= 8 or time.time() >= deadline:
                break
        found.sort(key=lambda r: (abs(abs(r[4] - r[1]) - 1.0), abs(r[1] - hist[-1][4])))  # closest to a normal candle opening at the previous close
        if not found:  # nothing random passed: start from a plain candle and let the solver walk to the numbers
            pc = hist[-1][4]
            col = colors[0]
            found = [[hist[-1][0] + 300, pc, pc + (1.3 if col == "green" else 0.3), pc - (0.3 if col == "green" else 1.3), pc + (1 if col == "green" else -1), 1.0]]
        return found[:5]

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
            if cdl._candle_parts(hist + [row], st, False) is None:
                return None
            m = _metrics(row[1], row[2], row[3], row[4], hist)[0]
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
            return c + w * x[3] ** 2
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
        return build(best)

    def pins_report(i, row, hist):
        st, (iv, pins, why) = steps[i], plans[i]
        m = _metrics(row[1], row[2], row[3], row[4], hist)[0]
        out = []
        if st.get("color"):
            out.append({"key": "color", "want": st["color"], "got": "green" if row[4] > row[1] else "red", "ok": True})
        for k in sorted(pins):
            v, tv = m[k], pins[k]
            out.append({"key": k, "lo": iv[k][0], "hi": iv[k][1], "target": tv, "val": v, "src": why[k], "hit": abs(v - tv) <= 1e-3 * max(1.0, abs(tv)), "ok": True,
                        "exact": iv[k][0] is not None and iv[k][0] == iv[k][1]})
        return out

    def solve(i, hist, rng):
        if i == n:
            return []
        cands = []
        for seed in seeds(i, hist, rng):
            row = refine(i, seed, hist, rng)
            if row is not None:
                m = _metrics(row[1], row[2], row[3], row[4], hist)[0]
                err = sum(((m[k] - tv) / (1e-3 * max(1.0, abs(tv)))) ** 2 for k, tv in plans[i][1].items())
                cands.append((err, row))
            if len(cands) >= 3 or time.time() > deadline:
                break
        for _, row in sorted(cands, key=lambda z: z[0]):
            rest = solve(i + 1, hist + [row], rng)
            if rest is not None:
                return [row] + rest
        return None

    for P in prices:
        rng = random.Random(11)
        hist = _preview_history(P, steps[0])
        got = solve(0, hist, rng)
        if got:
            def rel(r, before):  # prices relative to P, plus the averages the matcher compared THIS candle with (the 20 candles before it)
                ref = before[-cdl.LOOKBACK:]
                return {"o": r[1] - P, "h": r[2] - P, "l": r[3] - P, "c": r[4] - P,
                        "ab": cdl._avg([cdl._body(x) for x in ref]), "ar": cdl._avg([cdl._range(x) for x in ref])}
            drawn = []
            for i, r in enumerate(got):
                d = rel(r, hist + got[:i])
                d["pins"] = pins_report(i, r, hist + got[:i])
                drawn.append(d)
            return {"ok": True, "context": [rel(r, hist[:j]) for j, r in enumerate(hist) if j >= len(hist) - 8], "candles": drawn, "skipped": skipped}
        if time.time() >= deadline:
            break
    return {"ok": False, "reason": "No candle I tried fits all of these settings at once.", "skipped": skipped}
