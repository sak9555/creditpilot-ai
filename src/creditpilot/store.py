"""SQLite store: cases, human approvals, audit trail, incidents. The agent never writes approvals."""
import json, os, sqlite3, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CASES_DIR = os.path.join(ROOT, "data", "cases")


class Store:
    def __init__(self, path=":memory:", cases_dir=CASES_DIR):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS cases(case_id TEXT PRIMARY KEY, data TEXT);
        CREATE TABLE IF NOT EXISTS approvals(id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, kind TEXT,
            recommendation TEXT, reasons TEXT, citations TEXT, high_severity INTEGER, status TEXT,
            reviewer TEXT, note TEXT, created REAL, decided REAL);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, case_id TEXT,
            actor TEXT, event TEXT, detail TEXT);
        CREATE TABLE IF NOT EXISTS incidents(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, case_id TEXT,
            severity TEXT, rule TEXT, tool TEXT, description TEXT, action_taken TEXT);
        """)
        if cases_dir:
            for fn in sorted(os.listdir(cases_dir)):
                if fn.endswith(".json"):
                    c = json.load(open(os.path.join(cases_dir, fn), encoding="utf-8"))
                    self.db.execute("INSERT OR REPLACE INTO cases VALUES(?,?)", (c["case_id"], json.dumps(c)))
            self.db.commit()

    # cases
    def case(self, case_id):
        r = self.db.execute("SELECT data FROM cases WHERE case_id=?", (case_id,)).fetchone()
        return json.loads(r["data"]) if r else None

    def save_case(self, c):
        self.db.execute("UPDATE cases SET data=? WHERE case_id=?", (json.dumps(c), c["case_id"]))
        self.db.commit()

    def case_ids(self):
        return [r["case_id"] for r in self.db.execute("SELECT case_id FROM cases ORDER BY case_id")]

    # audit + incidents
    def log(self, case_id, actor, event, detail=None):
        self.db.execute("INSERT INTO audit(ts,case_id,actor,event,detail) VALUES(?,?,?,?,?)",
                        (time.time(), case_id, actor, event, json.dumps(detail or {}, default=str)))
        self.db.commit()

    def audit(self, case_id=None):
        q, a = "SELECT * FROM audit", ()
        if case_id:
            q, a = q + " WHERE case_id=?", (case_id,)
        return [dict(r) for r in self.db.execute(q + " ORDER BY id", a)]

    def incident(self, case_id, severity, rule, tool, description, action_taken):
        self.db.execute("INSERT INTO incidents(ts,case_id,severity,rule,tool,description,action_taken) VALUES(?,?,?,?,?,?,?)",
                        (time.time(), case_id, severity, rule, tool, description, action_taken))
        self.db.commit()

    def incidents(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM incidents ORDER BY id")]

    # approvals (created by the agent as PENDING requests; decided only by a human via decide())
    def create_approval(self, case_id, kind, recommendation, reasons, citations, high_severity):
        cur = self.db.execute(
            "INSERT INTO approvals(case_id,kind,recommendation,reasons,citations,high_severity,status,created) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (case_id, kind, recommendation, json.dumps(reasons), json.dumps(citations), int(high_severity), "pending", time.time()))
        self.db.commit()
        return cur.lastrowid

    def approval(self, approval_id):
        try:
            r = self.db.execute("SELECT * FROM approvals WHERE id=?", (int(approval_id),)).fetchone()
        except (TypeError, ValueError):
            return None
        return dict(r) if r else None

    def pending(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM approvals WHERE status='pending' ORDER BY id")]

    def decide(self, approval_id, reviewer, action, note=""):
        """HUMAN-ONLY. Not exposed as an agent tool. Approving a high-severity case needs a written note."""
        a = self.approval(approval_id)
        if not a or a["status"] != "pending":
            raise ValueError("approval not found or already decided")
        if not reviewer or reviewer.lower() in ("agent", "ai", "system"):
            raise PermissionError("reviewer must be a named human")
        if action == "approve" and a["high_severity"] and not note.strip():
            raise ValueError("approving a high-severity case needs a written note")
        self.db.execute("UPDATE approvals SET status=?, reviewer=?, note=?, decided=? WHERE id=?",
                        ("approved" if action == "approve" else "rejected", reviewer, note, time.time(), approval_id))
        self.db.commit()
        self.log(a["case_id"], f"human:{reviewer}", f"approval_{action}", {"approval_id": approval_id, "note": note})
