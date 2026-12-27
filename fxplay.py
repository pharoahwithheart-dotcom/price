"""Forex pattern check and adaptiveness: the same learn / probation / retire cycle as the Olymp playbook, on real forex pairs.

Any FOREX candle alert (a single pair or "all forex pairs") now also does this, with no bot and no order sent anywhere:
  signal candle closes -> wait for the NEXT candle -> judge it with candles.confirm (case 1 / 2 / 3) -> a pretend trade is saved in the
  direction that case defaults to, entered at the confirmation candle's close and judged at the close of the trading candle.
Each finished pretend trade teaches playbook.py (market "fx"), which learns rules, puts them on probation, retires them when they stop working,
and sends you GET READY / 30-second / ENTER messages when a live rule matches, so you can place the trade yourself (buy = UP, sell = DOWN, exit at the
time shown). Forex has no binary payout: a "win" is that the trading candle closed on the traded side of where it opened; break-even is set
slightly above 50% (PLAYBOOK_FX_BREAKEVEN, default 52%) for the spread. It only ever READS prices.
"""
import json, time

import adapt
import candles as cdl
import paper
import playbook

MAX_LATE = 90  # forex data can lag; a confirmation candle read later than this after its close is not traded
SIDE = {"up": "BUY / UP", "down": "SELL / DOWN"}


def init(db):
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS fx_trades(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, alert_id INTEGER, symbol TEXT, signal TEXT,
            direction TEXT, sig_dir TEXT, entry_time REAL, entry_price REAL, results TEXT, ctx TEXT, hist TEXT, sec INTEGER, tf TEXT, settled INTEGER DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS fx_pending(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, symbol TEXT, pattern TEXT, sig_dir TEXT,
            sec INTEGER, tf TEXT, conf_open REAL, status TEXT, warned INTEGER DEFAULT 0, alert_id INTEGER)""")


def enabled(db) -> bool:
    return playbook._get(db, "fx_check", "1") == "1"


def set_enabled(db, on: bool):
    playbook._set(db, "fx_check", "1" if on else "0")


def on_signal(c, a, sym: str, candle, sec: int):
    """Called with the open DB connection when a candle alert fires on a FOREX pair: remember it and wait for the confirmation candle."""
    r = c.execute("SELECT value FROM settings WHERE key='fx_check'").fetchone()
    if r and r[0] == "0":
        return
    d = paper.direction(a["pattern"], candle)
    if d is None or sec % 60:
        return
    if c.execute("SELECT 1 FROM fx_pending WHERE symbol=? AND conf_open=? AND pattern=?", (sym, candle[0] + sec, a["pattern"])).fetchone():
        return
    c.execute("INSERT INTO fx_pending(ts,symbol,pattern,sig_dir,sec,tf,conf_open,status,alert_id) VALUES(?,?,?,?,?,?,?,'waiting',?)",
              (time.time(), sym, a["pattern"], d, sec, a["timeframe"], candle[0] + sec, a["id"]))


def _features(p, full, hist, close, name):
    f = adapt._features({"ctx": paper.make_ctx(p["sec"], full[-3:], 1, name[1]), "hist": json.dumps(hist), "sig_dir": p["sig_dir"],
                         "direction": p["sig_dir"], "entry_time": close, "symbol": p["symbol"], "signal": name[0]}) or {}
    return f


def _hist(full, sec):
    h = [paper._ohlc(x) for x in full[-41:-1]]
    return h if len(h) >= 25 and full and abs(h[-1][0] - (full[-1][0] - sec)) < 1 else []


def _headsup(db, p, close, now, notify, fetch):
    w = p.get("warned") or 0
    if w < 0 or w >= 2 or not playbook.signals_on(db):
        return

    def mark(v):
        with db() as c:
            c.execute("UPDATE fx_pending SET warned=? WHERE id=?", (v, p["id"]))
    at = time.strftime("%H:%M:%S", time.gmtime(close))
    if w == 0:
        try:
            cs = fetch(p["symbol"], p["tf"])
        except Exception:  # noqa
            return
        full = [x for x in cs if x[0] < p["conf_open"] - 0.5]
        if not full or abs(full[-1][0] - (p["conf_open"] - p["sec"])) >= 1:
            return
        h = playbook.heads_up(db, p["sig_dir"], _features(p, full, _hist(full, p["sec"]), close, (p["pattern"], None)), "fx")
        if not h:
            return mark(-1)
        mark(1)
        way = SIDE[h["dir"]] if h["dir"] else "UP or DOWN (decided by the confirmation candle)"
        try:
            notify(f"GET READY {p['symbol']} (forex)",
                   f"{p['symbol']}: a setup is forming. Possible {way} at {at} UTC, when the {p['sec'] // 60} min confirmation candle closes (in about {max(int(close - now), 0)} s). "
                   f"A final ENTER message follows only if it qualifies. Rule: {h['rules'][0]}", "hourglass_flowing_sand", False)
        except Exception:  # noqa
            pass
    elif w == 1 and close - now <= 30:
        mark(2)
        try:
            notify(f"{p['symbol']}: 30 seconds", f"{p['symbol']}: the confirmation candle closes at {at} UTC. If it qualifies you will get ENTER right then.", "alarm_clock", False)
        except Exception:  # noqa
            pass


def step(db, notify, fetch):
    """Judge confirmation candles that have closed; save the pretend trade; send the entry signal. `fetch(symbol, tf)` returns closed candles."""
    now = time.time()
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM fx_pending WHERE status='waiting'")]
        c.execute("DELETE FROM fx_pending WHERE ts<?", (now - 7 * 86400,))
    for p in rows:
        def upd(s):
            with db() as c:
                c.execute("UPDATE fx_pending SET status=? WHERE id=?", (s, p["id"]))
        sec, close = p["sec"], p["conf_open"] + p["sec"]
        if now < close + 1:
            try:
                _headsup(db, p, close, now, notify, fetch)
            except Exception:  # noqa
                pass
            continue
        if now - close > MAX_LATE:
            upd("no trade: the confirmation candle was not read in time")
            continue
        try:
            cs = fetch(p["symbol"], p["tf"])
        except Exception:  # noqa
            continue
        cand = next((x for x in cs if abs(x[0] - p["conf_open"]) < 1), None)
        if cand is None:
            continue  # the candle is not out yet: try again until the time limit
        res = cdl.confirm(cand, p["sig_dir"])
        if res is None:
            upd("no trade: the next candle did not match case 1, 2 or 3: " + cdl.confirm_why(cand, p["sig_dir"])[:200])
            continue
        case, d, why = res
        name = f"{p['pattern']} + confirmation {case}"
        full = [x for x in cs if x[0] < p["conf_open"] - 0.5]
        hist = _hist(full, sec)
        ctx = paper.make_ctx(sec, full[-3:], 1, cand)
        feats = _features(p, full, hist, close, (name, cand))
        feats["confirmation case"] = case
        sg = playbook.signal(db, p["sig_dir"], feats, "fx")
        upd(f"confirmed ({case}): default {d}" + (f", playbook says {sg['dir']}" if sg else ""))
        with db() as c:
            if not c.execute("SELECT 1 FROM fx_trades WHERE symbol=? AND entry_time=? AND signal=?", (p["symbol"], close, name)).fetchone():
                c.execute("INSERT INTO fx_trades(ts,alert_id,symbol,signal,direction,sig_dir,entry_time,entry_price,ctx,hist,sec,tf,settled) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
                          (now, p["alert_id"], p["symbol"], name, d, p["sig_dir"], close, cand[4], ctx, json.dumps(hist), sec, p["tf"]))
        if sg:
            end = time.strftime("%H:%M:%S", time.gmtime(close + sec))
            try:
                notify(f"ENTER {p['symbol']} {SIDE[sg['dir']]} now",
                       f"{p['symbol']} (forex): {SIDE[sg['dir']]} NOW at about {cand[4]:.5g}, exit at {end} UTC (the end of this {sec // 60} min candle). "
                       f"Setup: {name}. Why: {sg['rules'][0]}. Skip it if you are late or the spread is wide.", "rotating_light", False)
                playbook.log(db, "signal", f"{p['symbol']} {sg['dir'].upper()} until {end} UTC ({name})", "fx")
            except Exception:  # noqa
                pass


def settle(db, fetch):
    """Judge the finished trading candles: win when it closed on the traded side of its own open."""
    now = time.time()
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM fx_trades WHERE settled=0")]
    for r in rows:
        if now < r["entry_time"] + r["sec"] + 20:
            continue
        try:
            cs = fetch(r["symbol"], r["tf"])
        except Exception:  # noqa
            continue
        cand = next((x for x in cs if abs(x[0] - r["entry_time"]) < 1), None)
        if cand is None:
            if now > r["entry_time"] + r["sec"] + 6 * 3600:
                with db() as c:
                    c.execute("UPDATE fx_trades SET settled=1, results='{}' WHERE id=?", (r["id"],))  # too old to read: excluded from learning
            continue
        ex = cand[4]
        move = ex - r["entry_price"]
        res = "draw" if move == 0 else "win" if (move > 0) == (r["direction"] == "up") else "loss"
        with db() as c:
            c.execute("UPDATE fx_trades SET settled=1, results=? WHERE id=?",
                      (json.dumps({str(r["sec"] // 60): {"r": res, "exit": ex, "pips": round(move / (0.01 if "JPY" in r["symbol"] else 0.0001), 1)}}), r["id"]))


def overview(db) -> dict:
    with db() as c:
        pend = [dict(r) for r in c.execute("SELECT ts,symbol,pattern,sig_dir,status FROM fx_pending ORDER BY id DESC LIMIT 6")]
        n, open_ = c.execute("SELECT COUNT(*), SUM(settled=0) FROM fx_trades").fetchone()
    return {"fx_enabled": enabled(db), "fx_trades": n, "fx_open": open_ or 0, "fx_pending": pend}
