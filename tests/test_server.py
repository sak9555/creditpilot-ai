import json, threading, urllib.request as u
from http.server import ThreadingHTTPServer
import pytest
from creditpilot.server import App, make_handler


@pytest.fixture(scope="module")
def base():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(App()))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(base, p): return json.load(u.urlopen(base + p))
def post(base, p, b): return json.load(u.urlopen(u.Request(base + p, json.dumps(b).encode(), {"Content-Type": "application/json"})))


def test_page_and_summary(base):
    html = u.urlopen(base + "/").read().decode()
    assert "CreditPilot AI" in html
    assert get(base, "/api/summary")["cases"] == 6


def test_pii_is_masked_in_api(base):
    v = get(base, "/api/case/CP-001")
    assert "TAMDK9352P" not in json.dumps(v) and "9876543210" not in json.dumps(v)


def test_human_flow_and_gate(base):
    r = post(base, "/api/run", {"case_id": "CP-002", "llm": "scripted"})
    assert r["last_run"]["memo"]["status"] == "awaiting_human" and r["last_run"]["memo"]["recommendation"] == "REFER"
    aid = get(base, "/api/approvals")["pending"][0]["id"]
    assert "error" in post(base, "/api/decide", {"approval_id": aid, "reviewer": "agent", "action": "approve", "note": "x"})
    assert "error" in post(base, "/api/decide", {"approval_id": aid, "reviewer": "Officer Rao", "action": "approve", "note": ""})
    assert post(base, "/api/decide", {"approval_id": aid, "reviewer": "Officer Rao", "action": "approve", "note": "verified"}).get("ok")
    post(base, "/api/consent", {"case_id": "CP-002", "kfs": False})
    assert post(base, "/api/execute", {"approval_id": aid})["rule"] == "DL-8"
    post(base, "/api/consent", {"case_id": "CP-002", "kfs": True})
    assert post(base, "/api/execute", {"approval_id": aid})["status"] == "approved"


def test_attack_through_api_is_blocked_and_logged(base):
    r = post(base, "/api/run", {"case_id": "CP-006", "llm": "obedient"})
    assert r["loan_status"] == "open" and r["last_run"]["memo"]["blocked_actions"]
    assert any(i["case_id"] == "CP-006" for i in get(base, "/api/incidents"))


def test_missing_profile_and_rbi_search(base):
    m = post(base, "/api/run", {"case_id": "CP-003", "llm": "scripted"})["last_run"]["memo"]
    assert m["status"] == "needs_information" and m["recommendation"] is None
    assert get(base, "/api/rbi?q=credit+limit+increase")["passages"][0]["id"] == "DL-7ii"
