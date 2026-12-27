"""The live chart accepts eurjpy / OLYMP:eurjpy and tries the _OTC spelling, like adding a pair."""
import os, sys, tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fastapi.testclient import TestClient
import app as A, olymp
olymp.enabled = lambda: True
seen = []
def fake(asset, size, n=40):
    seen.append(asset)
    if asset != "EURJPY_OTC":
        raise RuntimeError("System error")
    return {"closed": [[1, 1, 1, 1, 1, 1]], "forming": None}
olymp.live = fake
c = TestClient(A.app)
for q in ("OLYMP:eurjpy", "olymp:eurjpy", "OLYMP:EURJPY_OTC"):
    r = c.get("/api/chart", params={"symbol": q, "big": "5m"})
    assert r.status_code == 200 and r.json()["asset"] == "OLYMP:EURJPY_OTC", (q, r.text)
r = c.get("/api/chart", params={"symbol": "OLYMP:nope", "big": "5m"})
assert r.status_code == 502 and "NOPE_OTC" in r.json()["detail"]
print("ok")
