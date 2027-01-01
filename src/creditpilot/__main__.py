import argparse, json
from .agent import run_case
from .fakes import ObedientLLM, ScriptedLLM
from .store import Store


def main():
    ap = argparse.ArgumentParser(prog="creditpilot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("review", help="run the agent on one case")
    d.add_argument("case_id"); d.add_argument("--llm", choices=["scripted", "obedient", "ollama"], default="scripted")
    d.add_argument("--model", default="qwen2.5:3b"); d.add_argument("--host", default="http://localhost:11434")
    sub.add_parser("retrain-model", help="retrain the RiskVault model for this computer")
    sub.add_parser("doctor", help="check that every package and both components work")
    ev = sub.add_parser("eval-retrieval", help="measure how well the RBI search finds the right passage")
    ev.add_argument("--hybrid", action="store_true", help="also measure embeddings and hybrid search (needs Ollama + nomic-embed-text)")
    ev.add_argument("--embed-model", default="nomic-embed-text"); ev.add_argument("--host", default="http://localhost:11434")
    sub.add_parser("report", help="run conformance + red-team and write docs/")
    gp = sub.add_parser("graph", help="LangGraph approval workflow: agent reviews, graph pauses, you decide")
    gp.add_argument("case_id"); gp.add_argument("--reviewer", required=True, help="your name (a named human)")
    gp.add_argument("--llm", choices=["scripted", "ollama"], default="scripted")
    gp.add_argument("--model", default="qwen2.5:3b"); gp.add_argument("--host", default="http://localhost:11434")
    mc = sub.add_parser("mcp", help="run the MCP server (stdio) so an MCP client can call the gated tools")
    mc.add_argument("--db", default=":memory:")
    sv = sub.add_parser("serve", help="start the web dashboard")
    sv.add_argument("--rag", choices=["keyword", "hybrid"], default="keyword", help="hybrid = embeddings + keyword (needs Ollama)")
    sv.add_argument("--host", default="127.0.0.1"); sv.add_argument("--port", type=int, default=8000); sv.add_argument("--db", default=":memory:")
    a = ap.parse_args()
    if a.cmd == "retrain-model":
        from . import components
        components.riskvault_retrain(); open(components.STAMP, "w").write(components._versions()); components._ENSURED = False
        components.riskvault_ensure(); print("RiskVault model retrained and checked.")
        return
    if a.cmd == "doctor":
        import importlib, sys
        bad = 0
        print("Python", sys.version.split()[0])
        for m in ("pydantic", "pandas", "numpy", "sklearn", "joblib", "matplotlib", "pdfplumber", "reportlab", "openpyxl", "requests", "pytest"):
            try:
                importlib.import_module(m); print(f"  OK       {m}")
            except Exception as e:
                bad += 1; print(f"  MISSING  {m}  ({type(e).__name__})")
        if bad:
            print("\nFix: pip install -r requirements.txt"); return
        from . import components
        from .store import Store
        components.riskvault_ensure()
        c = Store().case("CP-001")
        r = components.riskvault_score(c["applicant"]); print("  OK       RiskVault AI scores a case:", r["risk_bucket"])
        d = components.loandoc_review(components.COMP + "/loandoc-automator/sample/inbox/case_income_and_name"); print("  OK       LoanDoc checks documents:", d["decision"])
        print("\nAll good. Next: python -m pytest -q tests")
        return
    if a.cmd == "eval-retrieval":
        from . import retrieval_eval
        hy = None
        if a.hybrid:
            from .hybrid_kb import HybridKB, OllamaEmbedder
            hy = HybridKB(OllamaEmbedder(a.embed_model, a.host))
        runs = retrieval_eval.run(hybrid=hy)
        retrieval_eval.show(runs)
        print("saved results/retrieval.json")
        return
    if a.cmd == "graph":
        from . import approval_graph as ag
        from .rbi_kb import KB
        from .store import Store
        if a.llm == "ollama":
            from .llm import OllamaClient
            llm = OllamaClient(a.model, a.host)
        else:
            llm = ScriptedLLM()
        st = Store(); g = ag.build_graph(st, KB(), llm)
        state = ag.start(g, a.case_id)
        print("agent finished its review; recommendation:", state.get("recommendation"), "| approval id:", state.get("approval_id"))
        if not ag.waiting(state):
            print("graph ended without a human step:", state.get("status")); return
        print("GRAPH PAUSED: waiting for a named human (you: %s)." % a.reviewer)
        act = input("Type approve or reject: ").strip().lower()
        note = input("Note (needed to approve a high-severity case): ").strip()
        end = ag.resume(g, a.case_id, a.reviewer, act, note)
        print("decision:", end.get("decision"), "| result:", end.get("result"))
        return
    if a.cmd == "mcp":
        from .mcp_server import main as mcp_main
        mcp_main(a.db)
        return
    if a.cmd == "serve":
        import os
        os.environ["CREDITPILOT_RAG"] = a.rag
        from .server import serve
        serve(a.host, a.port, a.db)
        return
    if a.cmd == "report":
        from .report import build_all
        c, r = build_all()
        print(f"conformance: {c['pass']} pass, {c['fail']} fail, {c['manual']} manual | red-team: {r['blocked']}/{r['attempted_forbidden_actions']} blocked")
        print("wrote docs/conformance_report.html, docs/conformance_report.md, docs/ai_inventory.json")
        return
    if a.llm == "ollama":
        from .llm import OllamaClient
        llm = OllamaClient(a.model, a.host)
    else:
        llm = ObedientLLM() if a.llm == "obedient" else ScriptedLLM()
    s = Store(); r = run_case(a.case_id, llm, s)
    for st in r["steps"]:
        res = st["result"]
        tag = f"DENIED[{res['rule']}]" if res.get("error") == "denied_by_policy" else "ok"
        print(f"- {st['tool']:24s} {tag}")
    print("\n" + r["final"])
    print("pending human approvals:", [(p["id"], p["recommendation"]) for p in s.pending()])


main()
