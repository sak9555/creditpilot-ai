"""Adapters that call the two earlier projects (RiskVault AI, LoanDoc Automator) as tools.
Each runs in its own subprocess because both projects use a top-level `src` package
and would clash if imported into one interpreter."""
import json, os, subprocess, sys, threading

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COMP = os.path.join(ROOT, "components")

_RUN = r"""
import sys, json
sys.path.insert(0, ".")
args = json.load(sys.stdin)
{code}
"""


def _run(component, code, **args):
    cwd = os.path.join(COMP, component)
    p = subprocess.run([sys.executable, "-c", _RUN.replace("{code}", code)], cwd=cwd,
                       input=json.dumps(args), capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        lines = [l for l in p.stderr.strip().splitlines() if l.strip()]
        reason = lines[-1] if lines else "unknown error"
        hint = " -> run: pip install -r requirements.txt" if "ModuleNotFoundError" in reason else ""
        raise RuntimeError(f"{component} failed: {reason}{hint}")
    return json.loads(p.stdout.strip().splitlines()[-1])


# ---- the saved RiskVault model must match the installed scikit-learn/pandas/numpy, otherwise scores can be silently wrong
STAMP = os.path.join(COMP, "riskvault-ai", "artifacts", ".trained_with")
_LOCK, _ENSURED = threading.Lock(), False
LOW_RISK = dict(person_age=40, person_income=2400000, person_emp_length=10, person_home_ownership="OWN", loan_intent="PERSONAL",
                loan_grade="A", loan_amnt=100000, loan_int_rate=7.0, cb_person_default_on_file="N", cb_person_cred_hist_length=15)
HIGH_RISK = dict(person_age=22, person_income=300000, person_emp_length=0, person_home_ownership="RENT", loan_intent="MEDICAL",
                 loan_grade="G", loan_amnt=250000, loan_int_rate=25.0, cb_person_default_on_file="Y", cb_person_cred_hist_length=1)


def _versions():
    import numpy, pandas, sklearn
    return f"sklearn={sklearn.__version__} pandas={pandas.__version__} numpy={numpy.__version__}"


def riskvault_retrain():
    env = dict(os.environ, MPLBACKEND="Agg")
    p = subprocess.run([sys.executable, "-m", "src.train"], cwd=os.path.join(COMP, "riskvault-ai"), env=env,
                       capture_output=True, text=True, timeout=1200)
    if p.returncode != 0:
        lines = [l for l in p.stderr.strip().splitlines() if l.strip()]
        raise RuntimeError(f"RiskVault training failed: {lines[-1] if lines else 'unknown'} -> run: pip install -r requirements.txt")


def riskvault_ensure(log=print):
    """Retrain once if the saved model was built with different library versions; then run a sanity check."""
    global _ENSURED
    with _LOCK:
        if _ENSURED:
            return
        cur = _versions()
        old = open(STAMP).read().strip() if os.path.exists(STAMP) else None
        if old != cur:
            log(f"[setup] The saved risk model was built with different library versions ({old or 'unknown'} vs {cur}). "
                "Retraining it for this computer (one time, about 30 to 60 seconds)...")
            riskvault_retrain()
            open(STAMP, "w").write(cur)
            log("[setup] Risk model ready.")
        lo = _run("riskvault-ai", "from src.score import score_one\nprint(json.dumps(score_one(args['a'])))", a=LOW_RISK)
        hi = _run("riskvault-ai", "from src.score import score_one\nprint(json.dumps(score_one(args['a'])))", a=HIGH_RISK)
        if not (lo["default_probability"] < 0.20 and hi["default_probability"] > 0.35 and lo["default_probability"] < hi["default_probability"]):
            raise RuntimeError(f"RiskVault model failed its sanity check (safe applicant {lo['default_probability']}, risky applicant "
                               f"{hi['default_probability']}). Run: python -m creditpilot retrain-model")
        _ENSURED = True


def riskvault_score(applicant: dict) -> dict:
    """RiskVault AI: default probability, risk bucket, decision at the profit-optimal cutoff, reason codes."""
    riskvault_ensure()
    return _run("riskvault-ai",
                "from src.score import score_one\nprint(json.dumps(score_one(args['a'])))", a=applicant)


def riskvault_fairness() -> list:
    """Rows of RiskVault's own fairness audit (disparate impact by group)."""
    import csv
    path = os.path.join(COMP, "riskvault-ai", "artifacts", "fairness.csv")
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def riskvault_info() -> dict:
    path = os.path.join(COMP, "riskvault-ai", "artifacts", "metrics.json")
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    return {"best_model": m.get("best_model"), "test_auc": m.get("test_AUC"), "cutoff": m.get("cutoff")}


def loandoc_review(packet_dir: str) -> dict:
    """LoanDoc Automator: cross-document checks. Rules decide; findings carry a severity."""
    return _run("loandoc-automator",
                "from src.pipeline import process_packet\n"
                "r = process_packet(args['p'])\n"
                "print(json.dumps({k: r[k] for k in ('case_id','decision','findings','extracted','extractor')}, default=str))",
                p=packet_dir)
