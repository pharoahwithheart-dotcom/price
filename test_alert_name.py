"""A named alert: the name is the first line of the notification, in bold (Pushover html, ntfy markdown); unnamed alerts are untouched."""
import os, sys, tempfile, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["PUSHOVER_TOKEN"] = "t"; os.environ["PUSHOVER_USER"] = "u"
import app as A

sent = []
class R:
    status_code = 200; text = ""
def fake_post(url, **kw):
    sent.append((url, kw)); return R()
A.httpx.post = fake_post

# Pushover: name first, bold, html on, the rest unchanged and escaped
A.PUSHOVER_TOKEN, A.PUSHOVER_USER = "t", "u"
assert A.notify("EURUSD alert", "EURUSD is 1.1 <x> & more", name="Hammer <b>after</b> drop")
d = sent[-1][1]["data"]
assert d["html"] == 1 and d["message"] == "<b>Hammer &lt;b&gt;after&lt;/b&gt; drop</b>\nEURUSD is 1.1 &lt;x&gt; &amp; more", d["message"]
assert d["title"] == "EURUSD alert"
# unnamed: exactly as before (no html flag, body untouched)
A.notify("EURUSD alert", "EURUSD is 1.1 <x>")
d = sent[-1][1]["data"]; assert "html" not in d and d["message"] == "EURUSD is 1.1 <x>"
# with a picture: still named
A.notify("t", "b", image=b"png", name="N"); d = sent[-1][1]["data"]; assert d["message"].startswith("<b>N</b>\n") and d["html"] == 1
# ntfy fallback: markdown, name in bold first
A.PUSHOVER_TOKEN = ""; A.NTFY_TOPIC = "topic"
A.notify("t", "body line", name="My *name*")
kw = sent[-1][1]; assert kw["headers"]["Markdown"] == "yes" and kw["content"].decode().startswith("**My name**\n\nbody line"), kw
A.notify("t", "body line"); kw = sent[-1][1]; assert "Markdown" not in kw["headers"] and kw["content"] == b"body line"

# which name an alert uses: its own, else the one typed inside a custom candle, else none
assert A.alert_name({"name": " Mine ", "rule": None}) == {"name": "Mine"}
assert A.alert_name({"name": "", "rule": json.dumps({"name": "In rule"})}) == {"name": "In rule"}
assert A.alert_name({"name": "", "rule": None}) == {} and A.alert_name({"rule": None}) == {}

# saved and returned by the API, and editable
from fastapi.testclient import TestClient
cl = TestClient(A.app)
r = cl.post("/api/alerts", json={"symbol": "BTCUSDT", "kind": "above", "target": 1, "name": "Big move"}); assert r.status_code == 200, r.text
row = [x for x in cl.get("/api/alerts").json() if x["symbol"] == "BTCUSDT"][0]; assert row["name"] == "Big move"
r = cl.put(f"/api/alerts/{row['id']}", json={"symbol": "BTCUSDT", "kind": "above", "target": 1, "name": "Renamed"}); assert r.status_code == 200, r.text
assert [x for x in cl.get("/api/alerts").json() if x["id"] == row["id"]][0]["name"] == "Renamed"
assert cl.post("/api/alerts", json={"symbol": "BTCUSDT", "kind": "above", "target": 1, "name": "x" * 61}).status_code == 422
print("ok")
