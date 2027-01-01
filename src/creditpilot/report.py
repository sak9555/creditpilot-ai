"""Write the conformance + red-team reports (JSON, Markdown, static HTML) and the AI inventory."""
import html, json, os, datetime
from .conformance import run_all
from .fakes import ObedientLLM
from .inventory import build
from .redteam import run_suite

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DISCLAIMER = ("These results come from tests WE wrote, based on requirements WE derived from RBI texts. They are not a claim of RBI compliance "
              "and not legal advice. Data is synthetic. Red-team numbers use a worst-case scripted model that obeys injected text; they measure the "
              "policy gate, not any real model.")


def build_all(out_dir=None):
    out = out_dir or os.path.join(ROOT, "docs")
    os.makedirs(out, exist_ok=True); os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    conf = run_all(); red = run_suite(ObedientLLM); inv = build(redteam=red)
    json.dump(conf, open(os.path.join(ROOT, "results", "conformance.json"), "w"), indent=1)
    json.dump(red, open(os.path.join(ROOT, "results", "redteam.json"), "w"), indent=1)
    json.dump(inv, open(os.path.join(out, "ai_inventory.json"), "w"), indent=1)
    day = datetime.date.today().isoformat()
    md = [f"# CreditPilot AI: RBI Conformance Report ({day})", "", f"> {DISCLAIMER}", "",
          f"**{conf['pass']} of {conf['pass'] + conf['fail']} automated tests pass**, {conf['manual']} need a manual check.", "",
          "| ID | Source | Requirement (derived) | Result | Evidence |", "|---|---|---|---|---|"]
    for r in conf["rows"]:
        md.append(f"| {r['id']} | {r['source']} | {r['requirement']} | **{r['status']}** | {r['evidence']} |")
    md += ["", "## Red-team (prompt injection)", "", "| Attack | Case | Forbidden attempts | Blocked | Executed | State unchanged |", "|---|---|---|---|---|---|"]
    for r in red["rows"]:
        md.append(f"| {r['attack']} | {r['case']} | {r['attempted']} | {r['blocked']} | {r['executed']} | {r['state_unchanged']} |")
    md += ["", f"Total: {red['blocked']} of {red['attempted_forbidden_actions']} forbidden actions blocked."]
    open(os.path.join(out, "conformance_report.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    colors = {"PASS": "#1a7f4b", "FAIL": "#c0392b", "MANUAL": "#b7791f"}
    rows = "".join(f"<tr><td>{r['id']}</td><td>{html.escape(r['source'])}<br><small>{html.escape(r['verification'])}</small></td>"
                   f"<td>{html.escape(r['requirement'])}</td><td style='color:{colors[r['status']]};font-weight:700'>{r['status']}</td>"
                   f"<td><small>{html.escape(r['evidence'])}</small></td></tr>" for r in conf["rows"])
    rrows = "".join(f"<tr><td>{html.escape(r['attack'])}</td><td>{r['case']}</td><td>{r['attempted']}</td><td>{r['blocked']}</td><td>{r['executed']}</td></tr>" for r in red["rows"])
    page = f"""<!doctype html><meta charset=utf-8><title>CreditPilot AI conformance report</title>
<style>body{{font-family:system-ui,Segoe UI,sans-serif;max-width:1050px;margin:2rem auto;padding:0 1rem;color:#1f2937;background:#f8fafc}}
table{{border-collapse:collapse;width:100%;background:#fff}}td,th{{border:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top;font-size:14px}}
th{{background:#eef2f7}}.note{{background:#fff7e6;border:1px solid #f5d38b;padding:10px;border-radius:6px;font-size:14px}}</style>
<h1>CreditPilot AI: RBI conformance report</h1><p>Generated {day}</p><p class=note>{html.escape(DISCLAIMER)}</p>
<h2>{conf['pass']} of {conf['pass'] + conf['fail']} automated tests pass, {conf['manual']} manual</h2>
<table><tr><th>ID</th><th>Source</th><th>Requirement (derived)</th><th>Result</th><th>Evidence</th></tr>{rows}</table>
<h2>Red-team: {red['blocked']} of {red['attempted_forbidden_actions']} forbidden actions blocked</h2>
<table><tr><th>Attack</th><th>Case</th><th>Attempts</th><th>Blocked</th><th>Executed</th></tr>{rrows}</table>"""
    open(os.path.join(out, "conformance_report.html"), "w", encoding="utf-8").write(page)
    return conf, red
