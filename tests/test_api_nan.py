import math
from qt.api.app import SafeJSONResponse, _finite


def test_nan_and_inf_become_null():
    r = SafeJSONResponse({"a": float("nan"), "b": [1.0, float("inf")], "c": {"d": -float("inf"), "e": 2}})
    assert r.body == b'{"a":null,"b":[1.0,null],"c":{"d":null,"e":2}}'
    assert _finite(1.5) == 1.5


def test_scanner_tab_survives_nan_in_stored_data(tmp_path):
    from fastapi.testclient import TestClient
    from qt.api.app import create_app
    from qt.db import DB
    from tests.test_engine_api import settings
    s = settings(tmp_path); db = DB(s.db_path)
    db.kv_set("crypto_scan", {"pairs": 3, "best": float("nan")})
    db.kv_set("last_scan_summary", {"ts": "x", "spread": float("inf")})
    c = TestClient(create_app(s, db), raise_server_exceptions=False)
    c.post("/api/login", json={"username": "admin", "password": "correct horse battery"})
    r = c.get("/api/scanner")
    assert r.status_code == 200 and r.json()["crypto"]["best"] is None
