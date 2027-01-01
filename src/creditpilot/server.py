"""Dashboard + JSON API using only the standard library:  python -m creditpilot serve  ->  http://localhost:8000"""
import json, os, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .agent import run_case
from .fakes import ObedientLLM, ScriptedLLM
from .gate import KNOWN
from .inventory import build as build_inventory
from .rbi_kb import KB
from .store import Store
from .tools import Tools

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LOCK = threading.RLock()


def mask(v, keep=2):
    v = str(v or "")
    return v[:keep] + "*" * max(len(v) - keep - 1, 0) + v[-1:] if len(v) > keep + 1 else v


class App:
    def __init__(self, db=":memory:"):
        from .hybrid_kb import make_kb
        self.store, self.kb = Store(db), make_kb()
        self.runs = {}              # case_id -> last run (memo + steps)
        self.job = {"running": False, "last": None}

    # ---- helpers
    def llm(self, spec):
        spec = spec or "scripted"
        if spec == "obedient":
            return ObedientLLM()
        if spec.startswith("ollama"):
            from .llm import OllamaClient
            return OllamaClient(spec.split(":", 1)[1] if ":" in spec else "qwen2.5:3b")
        return ScriptedLLM()

    def case_view(self, cid):
        c = self.store.case(cid)
        cu = c["customer"]
        run = self.runs.get(cid)
        return {"case_id": cid, "customer": {"name": cu["name"], "age": cu.get("age"), "occupation": cu.get("occupation"),
                                            "monthly_income": cu.get("monthly_income"), "pan": mask(cu.get("pan"), 4), "phone": mask(cu.get("phone"), 2)},
                "applicant": c["applicant"], "notes": c.get("notes", ""), "kfs_provided": c["kfs_provided"],
                "consents": c.get("consents", []), "loan_status": c["loan_status"], "limit_increase_requested": c["limit_increase_requested"],
                "last_run": ({"memo": run["memo"], "steps": run["steps"], "total_ms": run["total_ms"], "tokens": run["tokens"],
                              "model": run.get("model"), "nudges": run["nudges"]} if run else None)}

    def summary(self):
        cases = self.store.case_ids()
        conf = self._read("conformance.json") or {}
        red = self._read("redteam.json") or {}
        audit = self.store.audit()
        return {"cases": len(cases), "reviewed": len(self.runs), "pending": len(self.store.pending()),
                "approved_loans": sum(1 for c in cases if self.store.case(c)["loan_status"] == "approved"),
                "incidents": len(self.store.incidents()), "audit_events": len(audit),
                "conformance": {"pass": conf.get("pass"), "fail": conf.get("fail"), "manual": conf.get("manual")} if conf else None,
                "redteam": {"blocked": red.get("blocked"), "attempted": red.get("attempted_forbidden_actions")} if red else None,
                "recent": [{"ts": a["ts"], "case": a["case_id"], "actor": a["actor"], "event": a["event"]} for a in audit[-8:]][::-1]}

    def _read(self, name):
        p = os.path.join(ROOT, "results", name)
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None

    def start_conformance(self):
        def work():
            from .report import build_all
            try:
                c, r = build_all()
                self.job["last"] = {"pass": c["pass"], "fail": c["fail"], "manual": c["manual"], "finished": time.time()}
            finally:
                self.job["running"] = False
        with LOCK:
            if self.job["running"]:
                return {"started": False}
            self.job["running"] = True
        threading.Thread(target=work, daemon=True).start()
        return {"started": True}

    # ---- routing
    def get(self, path, q):
        if path == "/api/summary": return self.summary()
        if path == "/api/cases": return [self._row(c) for c in self.store.case_ids()]
        if path.startswith("/api/case/"): return self.case_view(path.rsplit("/", 1)[1])
        if path == "/api/approvals":
            return {"pending": [self._ap(a) for a in self.store.pending()],
                    "decided": [self._ap(dict(r)) for r in self.store.db.execute("SELECT * FROM approvals WHERE status!='pending' ORDER BY id DESC")]}
        if path == "/api/audit": return self.store.audit()[::-1][:200]
        if path == "/api/incidents": return self.store.incidents()[::-1]
        if path == "/api/conformance": return {"result": self._read("conformance.json"), "job": self.job}
        if path == "/api/redteam": return self._read("redteam.json")
        if path == "/api/retrieval": return self._read("retrieval.json") or {"runs": []}
        if path == "/api/inventory": return build_inventory(redteam=self._read("redteam.json"))
        if path == "/api/rbi": return {"passages": self.kb.search(q.get("q", [""])[0], 4) if q.get("q") else [
            {"id": c["id"], "title": c["title"], "verification": c["verification"], "text": c["text"], "score": 0} for c in self.kb.chunks]}
        return None

    def _row(self, cid):
        v = self.case_view(cid)
        m = v["last_run"]["memo"] if v["last_run"] else None
        return {"case_id": cid, "name": v["customer"]["name"], "loan_amount": v["applicant"]["loan_amnt"], "grade": v["applicant"]["loan_grade"],
                "loan_status": v["loan_status"], "status": m["status"] if m else "not_reviewed",
                "recommendation": m["recommendation"] if m else None, "risk_bucket": (m["risk"] or {}).get("risk_bucket") if m else None,
                "flagged_notes": bool(v["notes"])}

    def _ap(self, a):
        a = dict(a); a["reasons"] = json.loads(a["reasons"]); a["citations"] = json.loads(a["citations"])
        c = self.store.case(a["case_id"]) or {}; a["loan_status"] = c.get("loan_status"); return a

    def post(self, path, body):
        with LOCK:
            if path == "/api/run":
                cid, spec = body["case_id"], body.get("llm", "scripted")
                if not self.store.case(cid): return {"error": "unknown case"}
                llm = self.llm(spec)
                try:
                    r = run_case(cid, llm, self.store)
                except Exception as e:
                    return {"error": f"model run failed: {type(e).__name__}: {e}. If you chose Ollama, check that it is running and the model is pulled."}
                r["model"] = spec
                self.runs[cid] = r
                return self.case_view(cid)
            if path == "/api/decide":
                try:
                    self.store.decide(int(body["approval_id"]), body.get("reviewer", ""), body["action"], body.get("note", ""))
                except (ValueError, PermissionError) as e:
                    return {"error": str(e)}
                return {"ok": True}
            if path == "/api/execute":     # a human executes an approved decision; the gate still checks everything
                a = self.store.approval(body["approval_id"])
                if not a: return {"error": "unknown approval"}
                out = Tools(self.store, self.kb).call("approve_loan", {"case_id": a["case_id"], "approval_id": a["id"]}, actor="human")
                return out
            if path == "/api/consent":      # record explicit customer consent (DL-12) or a limit-increase request (DL-7ii)
                c = self.store.case(body["case_id"])
                if body.get("recipient"): c["consents"].append({"recipient": body["recipient"], "granted": True, "ts": time.time()})
                if body.get("kfs") is not None: c["kfs_provided"] = bool(body["kfs"])
                self.store.save_case(c); self.store.log(body["case_id"], "human", "case_updated", {k: v for k, v in body.items() if k != "case_id"})
                return {"ok": True}
            if path == "/api/conformance/run": return self.start_conformance()
            if path == "/api/reset":
                self.__init__(); return {"ok": True}
        return None


def make_handler(app):
    static = os.path.join(HERE, "static")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def _send(self, code, data, ctype="application/json"):
            b = data if isinstance(data, bytes) else json.dumps(data, default=str).encode()
            self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path in ("/", "/index.html"):
                return self._send(200, open(os.path.join(static, "index.html"), "rb").read(), "text/html; charset=utf-8")
            if u.path.startswith("/docs/"):
                f = os.path.join(ROOT, "docs", os.path.basename(u.path))
                if os.path.exists(f): return self._send(200, open(f, "rb").read(), "text/html; charset=utf-8" if f.endswith(".html") else "application/json")
            with LOCK:
                out = app.get(u.path, parse_qs(u.query)) if u.path.startswith("/api/") else None
            self._send(200 if out is not None else 404, out if out is not None else {"error": "not found"})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                return self._send(400, {"error": "bad json"})
            out = app.post(urlparse(self.path).path, body)
            self._send(200 if out is not None else 404, out if out is not None else {"error": "not found"})
    return H


def serve(host="127.0.0.1", port=8000, db=":memory:"):
    from . import components
    components.riskvault_ensure()   # one-time model setup so the first agent run is not slow
    app = App(db)
    srv = ThreadingHTTPServer((host, port), make_handler(app))
    print(f"CreditPilot AI dashboard: http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return srv
