"""Describe a candle in plain words, let an AI turn it into the form's values.

Two ways, both ending in the same place (the custom candle form):
  1. built in: if the server has ANTHROPIC_API_KEY set, POST /api/describe sends the person's words to Claude and returns the filled rule;
  2. no key needed: the page offers a ready-made instruction the person pastes into ANY AI chat together with their words; the chat
     answers with a small block of JSON, which the person pastes back (POST /api/describe/import).
Whatever the AI says is never trusted: it goes through candles.clean_rule like anything typed by hand, and the person sees it in the form
(and in the live drawing) before anything is saved."""
import json
import os
import re

import candles as cdl

# the sizes the alert's candle-size box offers, in seconds
TF_SECONDS = {5: "5s", 10: "10s", 15: "15s", 30: "30s", 60: "1m", 120: "2m", 180: "3m", 240: "4m", 300: "5m", 600: "10m", 900: "15m",
              1200: "20m", 1800: "30m", 3600: "1h", 7200: "2h", 14400: "4h", 86400: "1d"}

_META = """
Each candle in "candles" is an object. Leave out anything the person did not describe. Never invent conditions.

"minutes": the candle's time frame in minutes (10 = a 10 minute candle, 0.5 = 30 seconds, 60 = 1 hour). Always give it when the person says or implies a time frame.
"color": "green" (price went up) or "red" (price went down).
"inner_first" / "inner_last": a LOWER time frame candle inside this candle, the first one or the last one. It has its own "minutes" (smaller than its parent, and the parent must hold a whole number of them) and the same conditions as any candle (but no further inner candles).

Numeric conditions come as <key>_min and <key>_max (use only the side the person gave; "exactly 0.5" = both with 0.5; "at most 2" = only _max; "more than the body" = _min 1):
"""

_MEANING = {
    "body_pct": "body as % of the candle's whole height (0-100; wicks included in the height)",
    "wup_pct": "top wick as % of the whole height", "wlo_pct": "bottom wick as % of the whole height",
    "wopen_pct": "wick on the OPENING side as % of the whole height (bottom wick on a green candle, top wick on a red one)",
    "wclose_pct": "wick on the CLOSING side as % of the whole height (top wick on green, bottom wick on red)",
    "body_x": "body compared with the recent average body (times)", "range_x": "whole height compared with the recent average height (times)",
    "close_pos": "where it closes: 0 = at the very bottom of the candle, 100 = at the very top",
    "wup": "top wick as a multiple of ITS OWN BODY (1 = as long as the body)", "wlo": "bottom wick as a multiple of its own body",
    "wopen": "OPENING-side wick as a multiple of its own body (\"0.5 opening wick\" or \"long opening wick\" usually means this)",
    "wclose": "CLOSING-side wick as a multiple of its own body (\"0.2 closing wick compared to its body\" means this)",
    "wc_wo": "closing wick divided by opening wick", "wc_bwo": "closing wick divided by (body + opening wick)",
    "vol_x": "volume compared with the recent average (times)", "move_pct": "open-to-close move in % of price",
    "body_prev_x": "body compared with the PREVIOUS candle's body (times; for a first/last inner candle the previous candle is the one before it at the same lower time frame)",
    "body_prev_h_x": "body compared with the previous candle's WHOLE height, wicks included (times). \"body at most half of the previous candle's height\" = _max 0.5",
    "range_prev_x": "whole height (wicks included) compared with the previous candle's whole height (times). \"twice as long as the previous\" = _min 2",
    "vol_prev_x": "volume compared with the previous candle's volume (times)",
}

_FLAGS_HELP = "Yes/no conditions against the previous candle; use true only when the person asked for it:"
_OTHER = """Other optional fields on a candle:
"shape": one of %s
"trend": "up" or "down" = what price had been doing BEFORE this candle (with "trend_n" = how many candles, 2-18, default 5).
"prev_color": "green" or "red" = the colour the previous candle must have.
Whole-pattern fields at the top level (optional): "window_min" (only the first N minutes of each time window), "hour_from" / "hour_to" (0-23, hours of the day), "days" (list of 0-6, 0 = Monday).
""" % ", ".join('"%s" (%s)' % (k, v) for k, v in cdl.SHAPES.items())


def build_prompt(words: str = "") -> str:
    metrics = "\n".join(f'- "{k}": {_MEANING.get(k, v)}' for k, v in cdl.LABELS.items())
    flags = "\n".join(f'- "{k}": {v}' for k, v in cdl.FLAG_TEXT.items())
    return (
        "You turn a trader's plain-words description of candlestick candles into a JSON block for a price-alert form.\n"
        "Reply with ONLY one JSON object, no explanation, in this shape:\n"
        '{"candles": [ {candle 1}, {candle 2}, ... ]}   (candles in a row, oldest first; the alert fires when the last one closes; 1 to 5 candles)\n'
        + _META + metrics + "\n\n" + _FLAGS_HELP + "\n" + flags + "\n\n" + _OTHER +
        "\nRules: use the person's exact numbers; a wick \"compared to its body\" is the wick x body key; a wick \"compared to the whole candle\" is the % key; "
        "\"first\"/\"last\" candle inside a bigger candle goes in inner_first/inner_last; if something is ambiguous pick the most natural reading and add a short "
        '"notes" string at the top level (a list of your assumptions). If you are not sure a condition exists, leave it out and mention it in "notes".\n\n'
        "Example. Words: \"a 10 minute red candle with a 0.5 opening wick, whose last 5 minute candle has a 0.2 closing wick\". Answer:\n"
        '{"candles":[{"minutes":10,"color":"red","wopen_min":0.5,"wopen_max":0.5,"inner_last":{"minutes":5,"wclose_min":0.2,"wclose_max":0.2}}],"notes":[]}\n\n'
        "My description:\n" + (words.strip() or "<<< write what the candles look like here >>>")
    )


def _json_from(text: str) -> dict:
    """Pull the JSON object out of an AI answer (it may be wrapped in a code fence or have a sentence around it)."""
    t = (text or "").strip()
    t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", t)
    try:
        o = json.loads(t)
    except ValueError:
        a, b = t.find("{"), t.rfind("}")
        if a < 0 or b <= a:
            raise ValueError("I could not find the JSON block in that answer. Paste the whole answer from the AI, starting at the first { and ending at the last }.")
        try:
            o = json.loads(t[a:b + 1])
        except ValueError:
            raise ValueError("That block is cut short or damaged. Ask the AI to give the JSON again and paste all of it.")
    if not isinstance(o, dict):
        raise ValueError("The answer should be one JSON object that starts with {\"candles\": [...]}.")
    return o


def _secs(v, where):
    try:
        s = round(float(v) * 60)
    except (TypeError, ValueError):
        raise ValueError(f"{where}: the time frame must be a number of minutes")
    if s < 5:
        raise ValueError(f"{where}: the time frame is too small")
    return s


def to_rule(obj: dict) -> dict:
    """The AI's JSON (candle sizes in minutes) -> {"timeframe", "rule", "notes"} in the form's terms (sizes as multiples of the alert's candle size)."""
    if "candles" not in obj:
        obj = {"candles": [obj]}
    cl = obj["candles"]
    if not isinstance(cl, list) or not 1 <= len(cl) <= cdl.MAX_STEPS:
        raise ValueError(f"The description must hold 1 to {cdl.MAX_STEPS} candles in a row")
    sizes = []

    def grab(c, where, top):
        if not isinstance(c, dict):
            raise ValueError(f"{where} is not a candle description")
        s = _secs(c["minutes"], where) if c.get("minutes") not in (None, "") else None
        if s:
            sizes.append(s)
        for w, nm in (("inner_first", "first"), ("inner_last", "last")):
            if isinstance(c.get(w), dict):
                if not top:
                    raise ValueError(f"{where}: a lower time frame candle cannot hold another one")
                grab(c[w], f"{where}, the {nm} candle inside", False)

    for i, c in enumerate(cl):
        grab(c, f"Candle {i + 1}", True)
    base = 0
    for s in sorted(TF_SECONDS, reverse=True):  # the biggest standard size that every stated size is a whole multiple of
        if all(x % s == 0 for x in sizes) and (not sizes or s <= min(sizes)):
            base = s
            break
    if not sizes:
        base = 0
    notes = [str(n) for n in (obj.get("notes") or []) if n][:8] if isinstance(obj.get("notes"), list) else []
    if sizes and not base:
        raise ValueError("None of the standard candle sizes fits all the time frames given (" + ", ".join(f"{x / 60:g} min" for x in sizes) + "). Use sizes that divide into each other, like 5 and 10 minutes.")

    def conv(c, top=True):
        d = {k: v for k, v in c.items() if k not in ("minutes", "inner_first", "inner_last")}
        if c.get("minutes") not in (None, "") and base:
            d["mult"] = _secs(c["minutes"], "") // base
        for w in ("inner_first", "inner_last"):
            if top and isinstance(c.get(w), dict):
                d[w] = conv(c[w], False)
        return d

    steps = [conv(c) for c in cl]
    raw = {k: obj[k] for k in ("window_min", "hour_from", "hour_to", "days") if k in obj}
    raw["steps"] = steps
    rule = cdl.clean_rule(raw)
    if not any(k not in ("name",) and v not in ({}, [], None, "") for k, v in rule.items() if k != "steps") and not any(st for st in rule.get("steps", [])):
        raise ValueError("That answer does not describe any candle. Ask the AI again and give it more detail.")
    if not base:  # no time frame was mentioned: the form keeps whatever the alert's box says
        return {"timeframe": None, "rule": rule, "notes": notes}
    return {"timeframe": TF_SECONDS[base], "rule": rule, "notes": notes}


def ask_claude(words: str, key: str = None, model: str = None, post=None) -> dict:
    """Send the words to Claude (needs ANTHROPIC_API_KEY on the server) and return to_rule's result. `post` is for tests."""
    key = key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        raise PermissionError("no key")
    model = model or os.environ.get("DESCRIBE_MODEL", "claude-sonnet-5-5")
    body = {"model": model, "max_tokens": 2000, "messages": [{"role": "user", "content": build_prompt(words)}]}
    if post is None:
        import httpx

        def post(url, headers, js):
            r = httpx.post(url, headers=headers, json=js, timeout=60)
            if r.status_code != 200:
                raise RuntimeError(f"AI service answered {r.status_code}")
            return r.json()
    res = post("https://api.anthropic.com/v1/messages", {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}, body)
    text = "".join(b.get("text", "") for b in res.get("content", []) if isinstance(b, dict))
    return to_rule(_json_from(text))


def import_text(text: str) -> dict:
    return to_rule(_json_from(text))
