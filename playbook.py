"""Playbook: learns WHICH setups keep working, trades only by those, and drops them when they stop.

Every finished confirmed trade is a pretend trade with a known result, so the history is a table of (what the setup looked like) ->
(did price CONTINUE the way the signal pointed). From it we mine RULES: one condition ("trend into the signal over 10 candles = against it")
or two conditions together ("... AND confirmation case 1"; this is how two candle characteristics are paired). Each rule also has a direction:
trade WITH the signal or AGAINST it, whichever way the history leans.

A rule is only ACTIVE when it passes every one of these (the point is to refuse luck):
  1. enough trades: at least MIN_N matching trades;
  2. significant: on the older 70% of the history its win rate's 95% range, widened for how many groups were tested, is above 50%;
  3. out of sample: on the newest 30% (never used to pick the rule or its direction) it still wins more than half, and over the whole
     history it beats the break-even rate;
  4. persistent: each third of the history with 5+ trades wins more than half, and so do its latest RECENT matches.
An ACTIVE rule is RETIRED when its latest matches fall below DECAY, or its whole-history win rate drops under break-even. A retired
rule can only come back by passing everything above again. The data window is the newest WINDOW trades, so old behaviour ages out and a
new pattern that passes the same tests is learned automatically. replay() runs this whole learn/trade/retire process over your history
one step at a time, each time using only the past, so you can see whether adapting would really have helped before trusting it.
"""
import json, math, os, time
from statistics import NormalDist

import adapt
import paper

WINDOW = int(os.getenv("PLAYBOOK_WINDOW", "600"))  # newest decided confirmed trades used for learning
MIN_N = int(os.getenv("PLAYBOOK_MIN_N", "30"))  # trades a rule must match
RECENT, RECENT_MIN, DECAY = 20, 10, 0.45
MAX_RULES = 12
MAX_CONDS = 120  # single conditions considered when pairing
REFRESH = 300  # seconds between re-learning passes
MODES = ("off", "direction", "only")
PROBATION = int(os.getenv("PLAYBOOK_PROBATION", "20"))  # a newly learned rule must win its next N matches on paper before it counts (0 = no probation)
FX_BREAKEVEN = float(os.getenv("PLAYBOOK_FX_BREAKEVEN", "0.52"))  # forex: no payout, a small allowance for the spread
MARKETS = {"olymp": {"table": "paper", "sfx": ""}, "fx": {"table": "fx_trades", "sfx": "_fx"}}
_wilson = adapt._wilson
LEVELS = ("strict", "balanced", "relaxed")  # how hard a rule must prove itself on the older part of the history


def _tail(w: int, n: int) -> float:
    """Two-sided chance of a result at least this lopsided from a fair coin (exact binomial)."""
    k = max(w, n - w)
    p = sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n
    return min(1.0, 2 * p)


def _be() -> float:
    return paper.BREAKEVEN


def payout(db) -> float:
    """The payout Olymp really gave on your recent demo trades (average of the last 60 replies), else the PAPER_PAYOUT setting."""
    try:
        with db() as c:
            v = [r[0] for r in c.execute("SELECT payout FROM trades WHERE payout IS NOT NULL AND payout>0 ORDER BY id DESC LIMIT 60")]
    except Exception:  # noqa
        v = []
    v = [x / 100 if x > 3 else x for x in v]
    return sum(v) / len(v) if v else paper.PAYOUT


def be(db, mk: str = "olymp") -> float:
    """Break-even win rate: Olymp 1/(1+payout) from the real payouts; forex a flat allowance for the spread."""
    return FX_BREAKEVEN if mk == "fx" else 1 / (1 + payout(db))


def asset_payouts(db) -> list:
    """Average real payout per asset from your demo trades (break-even differs: 80% needs about 56% wins, 90% about 53%)."""
    try:
        with db() as c:
            rows = c.execute("SELECT asset, AVG(payout) p, COUNT(*) n FROM trades WHERE payout IS NOT NULL AND payout>0 GROUP BY asset ORDER BY n DESC LIMIT 12").fetchall()
    except Exception:  # noqa
        return []
    return [{"asset": r["asset"], "payout": round(100 * (r["p"] / 100 if r["p"] > 3 else r["p"])), "n": r["n"],
             "breakeven": round(100 / (1 + (r["p"] / 100 if r["p"] > 3 else r["p"])))} for r in rows]


SIZE_KEY = "candle size"  # old rules may still carry this condition; it is ignored (and stripped once at start-up)
IGNORED = {SIZE_KEY} | adapt.SIGNAL_FEATURES  # conditions a rule may still carry from before: never matched on, stripped once at start-up


# ------------------------------------------------------------------ the data
def load(db, limit: int = WINDOW, mk: str = "olymp") -> list:
    """Newest `limit` decided confirmed trades, oldest first: {"t", "f" (features in the signal's frame), "cont" (price went the signal's way)}."""
    with db() as c:
        raw = [dict(r) for r in c.execute(
            f"SELECT symbol, signal, direction, sig_dir, entry_time, entry_price, results, ctx, hist FROM {MARKETS[mk]['table']} "
            "WHERE settled=1 AND signal LIKE '%confirmation case%' ORDER BY entry_time DESC LIMIT ?", (limit * 2,))]
    out = []
    for r in reversed(raw):
        f = adapt._features(r)
        size = (f or {}).pop(SIZE_KEY, None)  # ONE playbook for every timeframe: the candle size is not a rule condition any more
        try:
            ex = list(json.loads(r["results"] or "{}").values())[0]["exit"]
        except Exception:  # noqa
            continue
        if not f or ex == r["entry_price"]:
            continue
        f["confirmation case"] = r["signal"].split("confirmation ")[-1]
        s = 1 if (r["sig_dir"] or r["direction"]) == "up" else -1
        out.append({"t": r["entry_time"], "f": f, "cont": s * (ex - r["entry_price"]) > 0, "size": size})
    return out[-limit:]


# ------------------------------------------------------------------ mining
def _key(conds, direction) -> str:
    return " & ".join(f"{k}={v}" for k, v in sorted(conds)) + " => " + direction


def words(conds, direction) -> str:
    when = " AND ".join(f"{k}: {v}" for k, v in sorted(conds))
    return f"When {when} -> trade {'WITH' if direction == 'with' else 'AGAINST'} the signal"


def _masks(rows):
    n = len(rows)
    idx, cont = {}, 0
    for i, r in enumerate(rows):
        if r["cont"]:
            cont |= 1 << i
        for k, v in r["f"].items():
            idx[(k, v)] = idx.get((k, v), 0) | (1 << i)
    full = (1 << n) - 1
    cut = int(n * 0.7)
    tr = (1 << cut) - 1
    thirds = [((1 << (n * (j + 1) // 3)) - 1) ^ ((1 << (n * j // 3)) - 1) for j in range(3)]
    return idx, cont, full, tr, full ^ tr, thirds


def _stats(mask, direction, cont, tr, te, thirds, rows, z):
    n = mask.bit_count()
    up = (mask & cont).bit_count()
    wins = up if direction == "with" else n - up
    ntr, utr = (mask & tr).bit_count(), (mask & tr & cont).bit_count()
    nte, ute = (mask & te).bit_count(), (mask & te & cont).bit_count()
    wtr = utr if direction == "with" else ntr - utr
    wte = ute if direction == "with" else nte - ute
    chunks = []
    for t in thirds:
        k, u = (mask & t).bit_count(), (mask & t & cont).bit_count()
        chunks.append((k, u if direction == "with" else k - u))
    idx = [i for i in range(len(rows)) if mask >> i & 1][-RECENT:]
    rn = len(idx)
    rw = sum((rows[i]["cont"] if direction == "with" else not rows[i]["cont"]) for i in idx)
    return {"n": n, "wins": wins, "rate": wins / n if n else 0, "ntr": ntr, "wtr": wtr, "nte": nte, "wte": wte,
            "tr_low": _wilson(wtr, ntr, z)[0] if ntr else 0, "all_low": _wilson(wins, n, 1.96)[0] if n else 0,
            "all_high": _wilson(wins, n, 1.96)[1] if n else 0, "chunks": chunks, "rn": rn, "rw": rw}


def _verdict(s, be) -> list:
    """The reasons a rule is NOT active yet (empty list = passes everything)."""
    why = []
    if s["n"] < MIN_N:
        why.append(f"only {s['n']} matching trades (needs {MIN_N})")
    if s["ntr"] < 20 or s["nte"] < 8:
        why.append("not enough trades in the older/newer parts of the history to test it out of sample")
    elif not s["tr_ok"]:
        why.append("not significant after allowing for how many groups were tested")
    elif s["nte"] and s["wte"] / s["nte"] <= 0.5:
        why.append("did not hold on the newest 30% of trades")
    if s["n"] and s["rate"] <= be:
        why.append(f"win rate {round(100 * s['rate'])}% is not above break-even {round(100 * be)}%")
    big = [(k, w) for k, w in s["chunks"] if k >= 5]
    if len(big) < 2 or any(w / k <= 0.5 for k, w in big):
        why.append("not consistent across the three parts of the history")
    if s["rn"] >= RECENT_MIN and s["rw"] / s["rn"] <= 0.5:
        why.append("its latest trades are losing")
    return why


def mine(rows: list, level: str = "balanced", be: float = None) -> dict:
    """All rules with 1 or 2 conditions. Returns {"passed": [...best first, non-overlapping...], "watch": [...close but not passing...], "tested": N, "z": z}."""
    n, be = len(rows), (_be() if be is None else be)
    if n < MIN_N:
        return {"passed": [], "watch": [], "tested": 0, "z": 1.96, "n": n}
    idx, cont, full, tr, te, thirds = _masks(rows)
    conds = sorted(((k, m) for k, m in idx.items() if m.bit_count() >= MIN_N), key=lambda kv: -kv[1].bit_count())[:MAX_CONDS]
    groups = [([k], m) for k, m in conds]
    for i in range(len(conds)):
        for j in range(i + 1, len(conds)):
            (k1, m1), (k2, m2) = conds[i], conds[j]
            if k1[0] == k2[0]:
                continue
            m = m1 & m2
            if m.bit_count() >= MIN_N:
                groups.append(([k1, k2], m))
    z = max(1.96, NormalDist().inv_cdf(1 - 0.025 / max(len(groups), 1))) if level == "strict" else 1.96
    found = []
    for cs, m in groups:
        ntr, utr = (m & tr).bit_count(), (m & tr & cont).bit_count()
        direction = "with" if utr * 2 >= ntr else "against"  # chosen on the OLDER part only
        s = _stats(m, direction, cont, tr, te, thirds, rows, z)
        s["p"] = _tail(s["wtr"], ntr) if ntr else 1.0
        s["tr_ok"] = s["tr_low"] > 0.5
        found.append({"conds": cs, "dir": direction, "mask": m, "stats": s})
    if level == "balanced":  # Benjamini-Hochberg: keep the share of false discoveries among the groups that pass near 10%
        order = sorted(range(len(found)), key=lambda i: found[i]["stats"]["p"])
        cut = max([r for r, i in enumerate(order, 1) if found[i]["stats"]["p"] <= 0.10 * r / len(found)] or [0])
        for r, i in enumerate(order, 1):
            found[i]["stats"]["tr_ok"] = r <= cut
    for g in found:
        g["why"] = _verdict(g["stats"], be)
    ok = sorted((g for g in found if not g["why"]), key=lambda g: -g["stats"]["all_low"])
    kept = []
    for g in ok:
        if any(h["dir"] == g["dir"] and (g["mask"] & h["mask"]).bit_count() > 0.8 * min(g["mask"].bit_count(), h["mask"].bit_count()) for h in kept):
            continue  # nearly the same trades as a better rule already kept
        kept.append(g)
        if len(kept) >= MAX_RULES:
            break
    watch = sorted((g for g in found if g["why"]), key=lambda g: -abs(g["stats"]["rate"] - 0.5) * math.sqrt(g["stats"]["n"]))[:10]
    return {"passed": kept, "watch": watch, "tested": len(groups), "z": z, "n": n}


def _public(g) -> dict:
    s = g["stats"]
    return {"key": _key(g["conds"], g["dir"]), "conds": [list(c) for c in g["conds"]], "dir": g["dir"], "text": words(g["conds"], g["dir"]),
            "n": s["n"], "wins": s["wins"], "rate": round(100 * s["rate"]), "low": round(100 * s["all_low"]), "high": round(100 * s["all_high"]),
            "test_n": s["nte"], "test_rate": round(100 * s["wte"] / s["nte"]) if s["nte"] else None,
            "recent_n": s["rn"], "recent_rate": round(100 * s["rw"] / s["rn"]) if s["rn"] else None,
            "thirds": [round(100 * w / k) if k else None for k, w in s["chunks"]], "why": g.get("why", [])}


def evaluate(rule: dict, rows: list) -> dict:
    """Current stats of a stored rule (conds + dir) on `rows`, without re-selecting anything."""
    if not rows:
        return {"n": 0, "rate": 0, "rn": 0, "rw": 0}
    idx, cont, full, tr, te, thirds = _masks(rows)
    m = full
    for k, v in rule["conds"]:
        if k not in IGNORED:
            m &= idx.get((k, v), 0)
    return _stats(m, rule["dir"], cont, tr, te, thirds, rows, 1.96)


SPEEDS = {  # how fast to judge. careful = the original fixed test; fast/fastest = fewer trades per decision, so MORE false rules get through (and more get dropped quickly)
    "careful": {"min_n": 30, "sprt": None},
    "fast": {"min_n": 20, "sprt": {"alpha": 0.15, "beta": 0.20, "delta": 0.12, "min": 8, "cap": 40}},
    "fastest": {"min_n": 15, "sprt": {"alpha": 0.20, "beta": 0.20, "delta": 0.15, "min": 6, "cap": 25}},
}
_BASE_MIN_N = MIN_N
_speed = "fast"
MIN_N = SPEEDS[_speed]["min_n"]


def speed(db) -> str:
    v = _get(db, "playbook_speed", "fast")
    return v if v in SPEEDS else "fast"


def set_speed(db, v: str):
    if v not in SPEEDS:
        raise ValueError("speed must be careful, fast or fastest")
    _set(db, "playbook_speed", v)
    log(db, "speed", f"Judging speed set to {v}")
    apply_speed(db)


def apply_speed(db):
    """Load the saved speed into the module settings used by mining and probation."""
    global MIN_N, _speed
    _speed = speed(db)
    MIN_N = SPEEDS[_speed]["min_n"] if _speed != "careful" else _BASE_MIN_N


def _probation(rule: dict, rows: list, be: float):
    """How a rule on probation did on trades AFTER it was learned (it never saw them when it was picked): ("wait"|"graduate"|"drop", n, wins).
    careful: it must win its next PROBATION matches at above break-even. fast/fastest: a sequential test (SPRT) after every match: it graduates as soon as the
    evidence for 'real edge' is strong enough, is dropped as soon as the evidence for 'no edge' is, and is dropped if still undecided at the cap."""
    sp = SPEEDS[_speed]["sprt"]
    n = w = 0
    llr = 0.0
    if sp:
        p0 = be
        p1 = min(be + sp["delta"], 0.95)
        up, dn = math.log(p1 / p0), math.log((1 - p1) / (1 - p0))
        hi, lo = math.log((1 - sp["beta"]) / sp["alpha"]), math.log(sp["beta"] / (1 - sp["alpha"]))
    for r in rows:
        if r["t"] > rule.get("since_t", 0) and _matches(rule, r["f"]):
            win = bool(r["cont"] if rule["dir"] == "with" else (not r["cont"]))
            n += 1
            w += win
            if sp:
                llr += up if win else dn
                if n >= sp["min"] and llr >= hi:
                    return "graduate", n, w
                if n >= sp["min"] and llr <= lo:
                    return "drop", n, w
                if n >= sp["cap"]:
                    return "drop", n, w
    if sp:
        return "wait", n, w
    if n < PROBATION:
        return "wait", n, w
    return ("graduate" if w / n > be else "drop"), n, w


def probation_len() -> int:
    sp = SPEEDS[_speed]["sprt"]
    return sp["cap"] if sp else PROBATION


def evolve(active: dict, rows: list, level: str = "balanced", be: float = None):
    """One learning pass. `active` is {key: rule}. Returns (new_active, events, mined). Events: ("learned"|"graduated"|"dropped"|"retired", text).
    A new rule starts on PROBATION (shown, tracked, never used for trading) and goes live only after it wins its next PROBATION matches."""
    be = _be() if be is None else be
    mined = mine(rows, level, be)
    new, events = {}, []
    last_t = rows[-1]["t"] if rows else 0
    for g in mined["passed"]:
        p = _public(g)
        old = active.get(p["key"])
        if old:
            st, since_t = old.get("status", "live"), old.get("since_t", 0)
        else:
            st, since_t = ("probation" if PROBATION > 0 else "live"), last_t
            events.append(("learned", p["text"] + f" ({p['rate']}% of {p['n']} trades)" + (f", on probation for up to its next {probation_len()} matches" if PROBATION > 0 else "")))
        new[p["key"]] = {**p, "since": (old or {}).get("since", time.time()), "status": st, "since_t": since_t}
    for key, r in active.items():
        if key in new:
            continue
        s = evaluate(r, rows)
        decayed = s["rn"] >= RECENT_MIN and s["rw"] / s["rn"] < DECAY
        below = s["n"] >= MIN_N and s["rate"] < be
        if decayed or below:
            why = (f"its latest {s['rn']} trades won only {round(100 * s['rw'] / s['rn'])}%" if decayed
                   else f"its win rate fell to {round(100 * s['rate'])}% (break-even {round(100 * be)}%)")
            events.append(("retired", r["text"] + " - " + why))
        else:
            new[key] = {**r, "n": s["n"], "rate": round(100 * s["rate"]), "recent_n": s["rn"],
                        "recent_rate": round(100 * s["rw"] / s["rn"]) if s["rn"] else None}  # no longer top-ranked, still healthy: stays
    for key in list(new):
        r = new[key]
        if r.get("status") != "probation":
            continue
        verdict, n, w = _probation(r, rows, be)
        r["fwd_n"], r["fwd_w"] = n, w
        if verdict == "graduate":
            r["status"] = "live"
            r["live_t"] = last_t
            events.append(("graduated", r["text"] + f" - won {w} of its next {n} trades, now live"))
        elif verdict == "drop":
            events.append(("dropped", r["text"] + f" - won only {w} of its next {n} trades on probation"))
            del new[key]
    return new, events, mined


# ------------------------------------------------------------------ using it
def _matches(rule: dict, f: dict) -> bool:
    return all(f.get(k) == v for k, v in rule["conds"] if k not in IGNORED)


def decide_with(active: dict, f: dict) -> dict:
    """{"action": "none"|"match"|"conflict", "dir": "with"|"against"|None, "rules": [text...]}"""
    hit = [r for r in active.values() if r.get("status", "live") == "live" and _matches(r, f)]
    if not hit:
        return {"action": "none", "dir": None, "rules": []}
    dirs = {r["dir"] for r in hit}
    if len(dirs) > 1:
        return {"action": "conflict", "dir": None, "rules": [r["text"] for r in hit]}
    return {"action": "match", "dir": dirs.pop(), "rules": [r["text"] for r in hit]}


def replay(rows: list, level: str = "balanced", step: int = 10, warm: int = 80, be: float = None) -> dict:
    """Walk through the history in order. Before each block of `step` trades, re-learn from the window of trades BEFORE it only, then see what the
    playbook would have done with the block. Compares: every confirmed trade traded its case default, vs only the trades a rule matched, traded as the rule says."""
    be = _be() if be is None else be
    active, events = {}, []
    base = [0, 0]  # wins, losses of every trade by its case's default direction
    book = [0, 0]  # the playbook's trades
    same = [0, 0]  # the default direction on those SAME trades
    skipped = 0
    for i in range(warm, len(rows), step):
        active, ev, _ = evolve(active, rows[max(0, i - WINDOW):i], level, be)
        events += [(i, k, t) for k, t in ev]
        for r in rows[i:i + step]:
            case = r["f"].get("confirmation case")
            dflt = "with" if case == "case 1" else "against"
            bw = r["cont"] if dflt == "with" else not r["cont"]
            base[0 if bw else 1] += 1
            d = decide_with(active, r["f"])
            if d["action"] != "match":
                skipped += 1
                continue
            pw = r["cont"] if d["dir"] == "with" else not r["cont"]
            book[0 if pw else 1] += 1
            same[0 if bw else 1] += 1

    def row(c):
        n = c[0] + c[1]
        lo, hi = _wilson(c[0], n) if n else (0, 0)
        return {"trades": n, "wins": c[0], "rate": round(100 * c[0] / n) if n else None, "low": round(100 * lo), "high": round(100 * hi),
                "net": round(c[0] * (1 / be - 1) - c[1], 1)}
    b, p, s = row(base), row(book), row(same)
    if p["trades"] < 20:
        verdict = "Too few playbook trades in this history to judge (need 20+): keep collecting trades."
    elif p["low"] / 100 > be:
        verdict = "Adapting would have worked on this history: the playbook's win rate is above break-even with 95% confidence."
    elif p["rate"] / 100 > be:
        verdict = "Promising but not proven: the playbook beat break-even, but the range still includes it."
    else:
        verdict = "Adapting would NOT have helped on this history. Do not rely on it."
    return {"trades": len(rows), "start": warm, "all_default": b, "playbook": p, "default_on_same_trades": s, "skipped": skipped,
            "events": [{"at": i, "kind": k, "text": t} for i, k, t in events][-30:], "verdict": verdict, "breakeven": round(100 * be)}


# ------------------------------------------------------------------ storage and the loop
def init(db):
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS playbook_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, kind TEXT, text TEXT)")
        if "mk" not in {r[1] for r in c.execute("PRAGMA table_info(playbook_log)")}:
            c.execute("ALTER TABLE playbook_log ADD COLUMN mk TEXT")
    share_sizes(db)


def share_sizes(db):
    """One time: rules that were learned for one candle size (for example the 15-minute span = 5m candles) lose their 'candle size' condition,
    so the playbook learned there now applies to EVERY timeframe. Rules that become identical are merged (a live one wins over probation, then the one
    with more trades). Their statistics are refreshed on the next learning pass, which also retires any that do not hold on the other timeframes."""
    if _get(db, "playbook_shared_sizes") == "1":
        return
    for mk in MARKETS:
        k = "playbook_active" + MARKETS[mk]["sfx"]
        try:
            act = json.loads(_get(db, k, "{}") or "{}")
        except ValueError:
            act = {}
        out = {}
        for r in act.values():
            conds = [c for c in r.get("conds", []) if c[0] != SIZE_KEY]
            if not conds:
                continue
            key = _key([tuple(c) for c in conds], r["dir"])
            r = {**r, "conds": conds, "key": key, "text": words([tuple(c) for c in conds], r["dir"])}
            old = out.get(key)
            rank = lambda x: (x.get("status", "live") == "live", x.get("n", 0))
            if old is None or rank(r) > rank(old):
                out[key] = r
        _set(db, k, json.dumps(out))
    _set(db, "playbook_shared_sizes", "1")


def _get(db, key, default=None):
    with db() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r[0] if r else default


def _set(db, key, value):
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def mode(db) -> str:
    m = _get(db, "playbook_mode", "off")
    return m if m in MODES else "off"


def set_mode(db, m: str):
    if m not in MODES:
        raise ValueError("mode must be off, direction or only")
    _set(db, "playbook_mode", m)
    log(db, "mode", f"Playbook mode set to {m}")


def level(db) -> str:
    v = _get(db, "playbook_level", "balanced")
    return v if v in LEVELS else "balanced"


def set_level(db, v: str):
    if v not in LEVELS:
        raise ValueError("level must be strict, balanced or relaxed")
    _set(db, "playbook_level", v)
    log(db, "level", f"Strictness set to {v}")


def active(db, mk: str = "olymp") -> dict:
    try:
        return json.loads(_get(db, "playbook_active" + MARKETS[mk]["sfx"], "{}") or "{}")
    except ValueError:
        return {}


def log(db, kind, text, mk: str = "olymp"):
    with db() as c:
        c.execute("INSERT INTO playbook_log(ts,kind,text,mk) VALUES(?,?,?,?)", (time.time(), kind, text, mk))
        c.execute("DELETE FROM playbook_log WHERE id < (SELECT MAX(id) FROM playbook_log) - 400")


def refresh(db, notify=None, mk: str = "olymp") -> dict:
    """Learn from the history now; store the rules and what was learned, graduated, dropped or retired; tell the phone about changes."""
    apply_speed(db)
    sfx = MARKETS[mk]["sfx"]
    rows = load(db, WINDOW, mk)
    new, events, mined = evolve(active(db, mk), rows, level(db), be(db, mk))
    _set(db, "playbook_active" + sfx, json.dumps(new))
    _set(db, "playbook_watch" + sfx, json.dumps({"at": time.time(), "n": len(rows), "tested": mined["tested"], "z": round(mined["z"], 2),
                                                 "watch": [_public(g) for g in mined["watch"]]}))
    for kind, text in events:
        log(db, kind, text, mk)
    if notify and events:  # ONE quiet message per learning pass, not one per rule
        by = {k: [t for kk, t in events if kk == k] for k in ("learned", "graduated", "dropped", "retired")}
        body = " ".join(f"{k.capitalize()} {len(v)}." for k, v in by.items() if v) + " " + " | ".join([t for v in by.values() for t in v][:2])
        try:
            notify(("Forex playbook" if mk == "fx" else "Playbook") + " changed", body[:300], "books", False)
        except Exception:  # noqa
            pass
    return {"rows": len(rows), "events": events}


_last = {}


def step(db, notify=None, mk: str = "olymp"):
    """Background loop: re-learn at most every REFRESH seconds, and only when there are new finished trades."""
    if time.time() - _last.get(mk, 0.0) < REFRESH:
        return
    _last[mk] = time.time()
    t = MARKETS[mk]["table"]
    try:
        with db() as c:
            r = c.execute(f"SELECT COUNT(*), MAX(entry_time) FROM {t} WHERE settled=1 AND signal LIKE '%confirmation case%'").fetchone()
    except Exception:  # noqa
        return  # the table does not exist yet
    key = f"{r[0]}:{r[1]}:{round(payout(db), 3) if mk == 'olymp' else ''}"
    if _get(db, "playbook_key" + MARKETS[mk]["sfx"]) == key:
        return
    refresh(db, notify, mk)
    _set(db, "playbook_key" + MARKETS[mk]["sfx"], key)


def decide(db, features: dict) -> dict:
    """What the playbook says about a live setup. Only meaningful when the mode is not off."""
    if mode(db) == "off":
        return {"action": "off", "dir": None, "rules": []}
    return decide_with(active(db), features)


def apply(db, sig_dir: str, default_dir: str, features: dict):
    """The trader's hook. Returns (direction to trade or None for no trade, note).
    direction mode: a matching LIVE rule decides the direction; otherwise the usual (adapted) default stands.
    only mode: trade only when a live rule matches; no match or a conflict means no trade."""
    m = mode(db)
    if m == "off":
        return default_dir, ""
    d = decide_with(active(db), features)
    if d["action"] == "match":
        want = sig_dir if d["dir"] == "with" else ("down" if sig_dir == "up" else "up")
        return want, "playbook: " + "; ".join(d["rules"][:2])
    if m == "only":
        return None, "playbook: no live rule matches this setup" if d["action"] == "none" else "playbook: live rules disagree on this setup"
    return default_dir, ""


def signals_on(db) -> bool:
    return _get(db, "playbook_signals", "1") == "1"


def set_signals(db, on: bool):
    _set(db, "playbook_signals", "1" if on else "0")


def signal(db, sig_dir: str, features: dict, mk: str = "olymp"):
    """An ENTRY SIGNAL for a person trading by hand: the direction to enter ("up"/"down") when live rules match and agree, else None.
    Independent of the mode and of the auto-trade switch, so it works as a pure alert."""
    if not signals_on(db):
        return None
    d = decide_with(active(db, mk), features)
    if d["action"] != "match":
        return None
    return {"dir": sig_dir if d["dir"] == "with" else ("down" if sig_dir == "up" else "up"), "rules": d["rules"]}


CONF_KEYS = {"confirmation candle colour", "ending wick vs (body + starting wick)", "confirmation body size", "where the confirmation closed",
             "confirmation size vs signal candle", "confirmation close vs signal candle", "confirmation case"}


def heads_up(db, sig_dir: str, features: dict, mk: str = "olymp"):
    """Right after the SIGNAL candle closes the confirmation candle is still unknown. A live rule is still POSSIBLE when every condition on the
    signal side holds (conditions on the confirmation candle stay open). Returns {"dir": "up"|"down"|None (rules disagree), "rules": [...]} or None."""
    if not signals_on(db):
        return None
    poss = [r for r in active(db, mk).values() if r.get("status", "live") == "live"
            and all(k in CONF_KEYS or k in IGNORED or features.get(k) == v for k, v in r["conds"])]
    if not poss:
        return None
    flip = {"up": "down", "down": "up"}
    dirs = {sig_dir if r["dir"] == "with" else flip[sig_dir] for r in poss}
    return {"dir": dirs.pop() if len(dirs) == 1 else None, "rules": [r["text"] for r in poss]}


def by_size(db, mk: str = "olymp") -> list:
    """The ONE playbook, checked on each timeframe separately: how many finished confirmed trades each timeframe has, and how the live rules did on them
    (a rule learned mostly on one timeframe only deserves trust on the others if its win rate holds there too)."""
    live = [r for r in active(db, mk).values() if r.get("status", "live") == "live"]
    out = {}
    for r in load(db, WINDOW, mk):
        s = r.get("size")
        if not s:
            continue
        o = out.setdefault(s, {"size": s, "trades": 0, "matched": 0, "wins": 0})
        o["trades"] += 1
        hit = [x for x in live if _matches(x, r["f"])]
        if hit and len({x["dir"] for x in hit}) == 1:
            o["matched"] += 1
            o["wins"] += r["cont"] if hit[0]["dir"] == "with" else (not r["cont"])
    res = []
    for s, o in sorted(out.items(), key=lambda kv: int(kv[0].rstrip("m") or 0)):
        try:
            span = 3 * int(s.rstrip("m"))
        except ValueError:
            span = 0
        res.append({**o, "span": f"{span}m" if span < 60 else f"{span / 60:g}h", "rate": round(100 * o["wins"] / o["matched"]) if o["matched"] else None})
    return res


def _wilson(w: int, n: int):
    if not n:
        return None
    z, p = 1.96, w / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return [round(100 * (c - m) / d), round(100 * (c + m) / d)]


def forward(db, mk: str = "olymp") -> dict:
    """Forward-only evidence: every live rule judged ONLY on trades made after it was learned (it never saw them), so nothing here is in-sample.
    Rules that went live through probation count from when they were learned; the combined line uses each rule only after its own start."""
    live = [r for r in active(db, mk).values() if r.get("status", "live") == "live"]
    rows = load(db, WINDOW, mk)
    b = be(db, mk)
    per, n, w = {}, 0, 0
    for r in rows:
        hit = [x for x in live if r["t"] > x.get("since_t", 0) and _matches(x, r["f"])]
        for x in hit:
            o = per.setdefault(x["key"], [0, 0])
            o[0] += 1
            o[1] += r["cont"] if x["dir"] == "with" else (not r["cont"])
        if hit and len({x["dir"] for x in hit}) == 1:
            n += 1
            w += r["cont"] if hit[0]["dir"] == "with" else (not r["cont"])
    rules = [{"text": x["text"], "n": per.get(x["key"], [0, 0])[0], "wins": int(per.get(x["key"], [0, 0])[1])} for x in live]
    return {"n": n, "wins": int(w), "rate": round(100 * w / n) if n else None, "range": _wilson(int(w), n), "breakeven": round(100 * b),
            "beats": bool(n and _wilson(int(w), n)[0] > 100 * b), "rules": rules}


def needed_trades(rate: float, b: float) -> int:
    """Matching trades needed to tell a true win rate `rate` from break-even `b` (one-sided 95%, 80% power)."""
    if rate <= b:
        return 0
    return int(((1.645 * (b * (1 - b)) ** 0.5 + 0.84 * (rate * (1 - rate)) ** 0.5) / (rate - b)) ** 2) + 1


def feasibility(db, mk: str = "olymp") -> dict:
    """How fast do patterns fade, and is that faster than we can test them? Uses this app's own log: how long past rules lived (learned -> retired/dropped),
    how many matches a rule gets per day, and how many matches it takes to prove an edge of the size we keep finding."""
    import re
    with db() as c:
        ev = [dict(r) for r in c.execute("SELECT ts, kind, text FROM playbook_log WHERE (mk=? OR (mk IS NULL AND ?='olymp')) ORDER BY id", (mk, mk))]
    born, life, alive = {}, [], 0
    for e in ev:
        if e["kind"] == "learned":
            m = re.match(r"^(.*?) \(\d+% of \d+ trades\)", e["text"])
            if m:
                born[m.group(1)] = e["ts"]
        elif e["kind"] in ("retired", "dropped"):
            for k in list(born):
                if e["text"].startswith(k):
                    life.append((e["ts"] - born.pop(k)) / 86400)
                    break
    alive = len(born)
    rows = load(db, WINDOW, mk)
    days = max((rows[-1]["t"] - rows[0]["t"]) / 86400, 1e-9) if len(rows) > 1 else 0
    rules = [r for r in active(db, mk).values()]
    per_day = sorted((r.get("n", 0) / days) for r in rules) if days else []
    b = be(db, mk)
    rates = [r["rate"] / 100 for r in rules if r.get("rate")]
    rate = sorted(rates)[len(rates) // 2] if rates else None
    # honest rule of thumb: in-sample rates are inflated, so also size for a smaller true edge (half the excess)
    true_rate = b + (rate - b) / 2 if rate else None
    need = needed_trades(true_rate, b) if true_rate else None
    med_life = sorted(life)[len(life) // 2] if life else None
    med_pd = per_day[len(per_day) // 2] if per_day else None
    can = round(med_life * med_pd) if (med_life is not None and med_pd) else None
    if need is None or can is None:
        verdict = "Not enough history yet to say how fast rules fade."
    elif can < need:
        verdict = (f"Rules have lasted about {med_life:.1f} days and match about {med_pd:.1f} trades a day, so a typical rule only gets ~{can} matches before it fades, "
                   f"but proving an edge of the size we usually see needs ~{need}. A fixed-size test would nearly always arrive too late: trust only fast evidence (probation / forward check) and size stakes small.")
    else:
        verdict = f"A typical rule lives long enough (~{can} matches) to be tested (~{need} needed), so a fixed-size test is workable."
    return {"finished_rules": len(life), "alive": alive, "median_life_days": round(med_life, 1) if med_life is not None else None,
            "matches_per_day": round(med_pd, 2) if med_pd else None, "needed": need, "typical_matches_in_life": can, "verdict": verdict}


def overview(db, mk: str = "olymp") -> dict:
    sfx, t = MARKETS[mk]["sfx"], MARKETS[mk]["table"]
    allr = sorted(active(db, mk).values(), key=lambda r: -r.get("low", 0))
    try:
        w = json.loads(_get(db, "playbook_watch" + sfx, "{}") or "{}")
    except ValueError:
        w = {}
    with db() as c:
        ev = [dict(r) for r in c.execute("SELECT ts, kind, text FROM playbook_log WHERE (mk=? OR (mk IS NULL AND ?='olymp')) AND kind!='mode' ORDER BY id DESC LIMIT 15", (mk, mk))]
        try:
            n = c.execute(f"SELECT COUNT(*) FROM {t} WHERE settled=1 AND signal LIKE '%confirmation case%'").fetchone()[0]
        except Exception:  # noqa
            n = 0
    b = be(db, mk)
    return {"feasibility": feasibility(db, mk), "forward": forward(db, mk), "by_size": by_size(db, mk), "market": mk, "mode": mode(db), "level": level(db), "signals": signals_on(db), "min_n": MIN_N, "window": WINDOW, "probation": probation_len(), "speed": speed(db),
            "breakeven": round(100 * b), "payout": round(100 * payout(db)) if mk == "olymp" else None, "asset_payouts": asset_payouts(db) if mk == "olymp" else [],
            "decided_trades": n, "active": [r for r in allr if r.get("status", "live") == "live"], "probation_rules": [r for r in allr if r.get("status") == "probation"],
            "watch": w.get("watch", []), "tested": w.get("tested"), "z": w.get("z"), "learned_at": w.get("at"), "used": w.get("n"), "events": ev,
            "note": (f"Only {n} finished confirmed trades so far: a rule needs {MIN_N}+ matching trades, so expect nothing to qualify until there are "
                     "a few hundred." if n < 200 else "")}
