"""The picture sent with a custom-candle alarm: the REAL candles that matched, drawn the way the form's live preview draws them (grey = the candles before,
the big candle, and any lower time frame candles inside it under a dashed bracket), with "you asked -> got" for every number typed in the form.
It only ever draws; nothing here decides whether an alert fires, and any failure just means the alarm goes out without a picture."""
import io

import candles as cdl
import candle_preview as pv

GREEN, RED, GREY, INK, DIM = (22, 163, 74), (220, 38, 38), (156, 163, 175), (31, 41, 55), (107, 114, 128)


def _fmt(v):
    return f"{round(v, 2):g}"


def _ask(lo, hi):
    if lo is not None and hi is not None:
        return f"exactly {_fmt(lo)}" if lo == hi else f"between {_fmt(lo)} and {_fmt(hi)}"
    return f"at least {_fmt(lo)}" if lo is not None else f"at most {_fmt(hi)}"


def _facts(row, hist, st):
    """['colour: asked red -> got red', 'closing wick x body: asked exactly 0.5 -> got 0.5', ...] for what was typed in `st`."""
    iv, pinned, _why = pv._intervals(st)
    m = pv._metrics(row[1], row[2], row[3], row[4], hist)[0]
    out = []
    if st.get("color"):
        out.append(f"colour: asked {st['color']} -> got {'green' if row[4] > row[1] else 'red'}")
    for k in sorted(pinned):
        v = m.get(k)
        if v is not None:
            out.append(f"{cdl.LABELS.get(k, k)}: asked {_ask(*iv[k])} -> got {_fmt(v)}")
    for f, text in cdl.FLAG_TEXT.items():  # the yes/no options of the form (closes below the previous low, engulfs, gaps ...): they all held, or the alarm would not exist
        if st.get(f):
            out.append(f"{text}: asked -> yes")
    return out


def _size(sec):
    sec = int(sec)
    if sec % 86400 == 0: return f"{sec // 86400}d"
    if sec % 3600 == 0: return f"{sec // 3600}h"
    if sec % 60 == 0: return f"{sec // 60}m"
    return f"{sec // 60}m{sec % 60}s" if sec > 60 else f"{sec}s"


def render(cs, rule, title=""):
    """PNG bytes, or None when it cannot be drawn (no Pillow, unusual rule...). Never raises."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        L = cdl.match_layout(cs, rule)
        base = cdl.candle_seconds(cs) or 0
        items, lines = [], []
        for r in L["context"]:
            items.append({"row": r, "g": True})
        for i, s in enumerate(L["steps"]):
            sz = _size(base * s["k"]) if base else ""
            items.append({"row": s["row"], "label": sz or str(i + 1), "grp": None})
            lines.append((f"Candle {i + 1}" + (f" ({sz})" if sz and (s["k"] > 1 or len(L['steps']) > 1) else "") + f": {'green' if s['row'][4] > s['row'][1] else 'red'}", True))
            lines += [("   " + f, False) for f in _facts(s["row"], s["hist"], s["step"])]
            for x in s["inner"]:
                items.append({"row": x["row"], "label": ({"first": "1st", "last": "last"}.get(x["role"], ".") if x["described"] else "any"), "grp": i, "inner": True, "dim": not x["described"]})
                if x["described"]:
                    isz = _size(base * x["j"]) if base else ""
                    lines.append((f"   {x['role'].capitalize()} {isz} candle inside candle {i + 1}: {'green' if x['row'][4] > x['row'][1] else 'red'}", True))
                    lines += [("      " + f, False) for f in _facts(x["row"], x["hist"], x["step"])]
        W, chart_h, pad = 900, 300, 24
        font = ImageFont.load_default(size=17)
        small = ImageFont.load_default(size=14)
        head = ImageFont.load_default(size=20)
        H = pad + 34 + chart_h + 26 + 24 * len(lines) + pad
        img = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.text((pad, pad - 4), title, fill=INK, font=head)
        hi = max(it["row"][2] for it in items)
        lo = min(it["row"][3] for it in items)
        span = max(hi - lo, 1e-12)
        top, bot = pad + 40, pad + 40 + chart_h - 34
        y = lambda p: top + (hi - p) / span * (bot - top)
        slot = min(60, (W - 2 * pad) / len(items))
        x0 = pad + ((W - 2 * pad) - slot * len(items)) / 2
        groups = {}
        for k, it in enumerate(items):
            r = it["row"]
            cx = x0 + slot * k + slot / 2
            col = GREY if it.get("g") else (GREEN if r[4] >= r[1] else RED)
            if it.get("dim"):  # a candle you did not describe: any shape is fine, so it is drawn faint
                col = tuple(int(0.35 * v + 0.65 * 255) for v in col)
            bw = slot * (0.40 if it.get("inner") else 0.58)
            d.line([(cx, y(r[2])), (cx, y(r[3]))], fill=col, width=3)
            yt, yb = y(max(r[1], r[4])), y(min(r[1], r[4]))
            d.rectangle([cx - bw / 2, yt, cx + bw / 2, max(yb, yt + 2)], fill=col)
            if not it.get("g"):
                tw = d.textlength(it["label"], font=small)
                d.text((cx - tw / 2, bot + 8), it["label"], fill=INK, font=small)
            if it.get("inner"):
                groups.setdefault(it["grp"], []).append(cx)
        for g, xs in groups.items():
            a, b = min(xs) - slot * 0.3, max(xs) + slot * 0.3
            yy = bot + 32
            d.line([(a, yy - 6), (a, yy), (b, yy), (b, yy - 6)], fill=DIM, width=2)
            t = f"inside {g + 1}"
            d.text(((a + b) / 2 - d.textlength(t, font=small) / 2, yy + 3), t, fill=DIM, font=small)
        if any(it.get("dim") for it in items):
            lines.append(("Faint candles were not described in the form, so any shape is fine (not checked).", False))
            H += 24
            img2 = Image.new("RGB", (W, H), (255, 255, 255))
            img2.paste(img, (0, 0))
            img, d = img2, ImageDraw.Draw(img2)
        yy = top + chart_h + 6
        for text, bold in lines:
            d.text((pad, yy), text, fill=INK if bold else DIM, font=font)
            yy += 24
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        return buf.getvalue()
    except Exception:  # noqa: BLE001 - a picture is a bonus; the alarm must go out whatever happens here
        return None
