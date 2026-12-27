"""Describe in words: the AI's JSON (sizes in minutes) becomes exactly the rule the form would build; nothing the AI says skips validation."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candles as cdl, describe_ai as d

ANSWER = '''Sure! Here you go:
```json
{"candles":[{"minutes":10,"color":"red","wopen_min":0.5,"wopen_max":0.5,"inner_last":{"minutes":5,"range_prev_x_min":1.01}},
{"minutes":10,"color":"green","wopen_min":2,"wopen_max":3,"inner_first":{"minutes":5,"wclose_min":0.3,"wclose_max":0.3},
 "inner_last":{"minutes":5,"wopen_min":0.2,"wopen_max":0.2,"breaks_prev_high":true}}],"notes":["read 'below' as red"]}
```
Hope that helps!'''
HAND = {"steps": [{"color": "red", "wopen_min": 0.5, "wopen_max": 0.5, "mult": 2, "inner_last": {"range_prev_x_min": 1.01}},
                  {"color": "green", "wopen_min": 2, "wopen_max": 3, "mult": 2, "inner_first": {"wclose_min": 0.3, "wclose_max": 0.3},
                   "inner_last": {"wopen_min": 0.2, "wopen_max": 0.2, "breaks_prev_high": True}}]}


def t_import():
    r = d.import_text(ANSWER)
    assert r["timeframe"] == "5m" and r["notes"] == ["read 'below' as red"]
    assert r["rule"] == cdl.clean_rule(HAND), r["rule"]
    # sizes in seconds / hours / mixed
    r = d.import_text('{"candles":[{"minutes":1,"color":"green","inner_first":{"minutes":0.5,"color":"red"}}]}')
    assert r["timeframe"] == "30s" and r["rule"]["mult"] == 2 and r["rule"]["inner_first"] == {"color": "red"}, r
    r = d.import_text('{"candles":[{"minutes":60},{"minutes":15,"color":"red"}]}')
    assert r["timeframe"] == "15m" and r["rule"]["steps"][0]["mult"] == 4
    r = d.import_text('{"color":"red","wopen_min":2}')  # a bare candle without the wrapper still works
    assert r["timeframe"] is None and r["rule"]["color"] == "red"


def t_rejects():
    for bad, frag in (("no json here", "JSON"), ('{"candles":[{"color":"blue"}]}', "color"), ('{"candles":[]}', "1 to"),
                      ('{"candles":[{"minutes":10,"inner_first":{"minutes":10,"color":"red"}}]}', "lower time frame"),
                      ('{"candles":[{"minutes":10,"inner_first":{"minutes":3,"color":"red"}}]}', "whole number"),
                      ('{"candles":[{"minutes":"x"}]}', "number"), ('{"candles":[{"wopen_min":5,"wopen_max":1}]}', "minimum")):
        try:
            d.import_text(bad)
        except ValueError as e:
            assert frag in str(e), (bad, str(e))
        else:
            raise AssertionError("accepted " + bad)


def t_prompt():
    p = d.build_prompt("my words here")
    for k in cdl.LABELS:
        assert f'"{k}"' in p, k
    for k in cdl.FLAG_TEXT:
        assert f'"{k}"' in p, k
    assert "my words here" in p and "inner_last" in p


def t_claude():
    seen = {}

    def post(url, headers, js):
        seen.update(url=url, headers=headers, js=js)
        return {"content": [{"type": "text", "text": ANSWER}]}
    r = d.ask_claude("words", key="K", post=post)
    assert r["rule"] == cdl.clean_rule(HAND) and seen["headers"]["x-api-key"] == "K" and "words" in seen["js"]["messages"][0]["content"]
    os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        d.ask_claude("x")
    except PermissionError:
        pass
    else:
        raise AssertionError("ran without a key")


def t_api():
    os.environ["DATA_DIR"] = tempfile.mkdtemp()
    os.environ.pop("ANTHROPIC_API_KEY", None)
    from fastapi.testclient import TestClient
    import app as A
    cl = TestClient(A.app)
    assert cl.get("/api/describe/info").json() == {"ai": False}
    assert "my words" in cl.post("/api/describe/prompt", json={"text": "my words"}).json()["prompt"]
    r = cl.post("/api/describe/import", json={"text": ANSWER}).json()
    assert r["rule"] == cdl.clean_rule(HAND)
    assert cl.post("/api/describe/import", json={"text": "{}garbage"}).status_code == 400
    assert cl.post("/api/describe", json={"text": "a red candle"}).status_code == 501  # no key on the server
    assert cl.post("/api/describe", json={"text": "  "}).status_code == 400
    os.environ["ANTHROPIC_API_KEY"] = "K"
    d.ask_claude.__defaults__  # (real network is not reachable here; the failure must come back as a readable 502, not a crash)
    assert cl.get("/api/describe/info").json() == {"ai": True}
    assert cl.post("/api/describe", json={"text": "a red candle"}).status_code in (502, 400)


if __name__ == "__main__":
    for f in (t_import, t_rejects, t_prompt, t_claude, t_api):
        f(); print("PASS", f.__name__)
