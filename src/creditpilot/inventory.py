"""Auto-generated AI inventory (FREE-AI Recommendation 23 style)."""
import datetime
from . import components


def build(llm_name="scripted (offline demo)", redteam=None):
    rv = components.riskvault_info()
    return {
        "generated": datetime.date.today().isoformat(),
        "note": "Student project on synthetic data. Not a production lending system. Inventory format inspired by FREE-AI Rec 23; not an official template.",
        "systems": [
            {"name": "RiskVault AI scorer", "type": "ML model (WoE scorecard / gradient boosting)", "purpose": "default-probability score and reason codes",
             "model": rv.get("best_model"), "test_auc_on_synthetic_data": rv.get("test_auc"), "cutoff": rv.get("cutoff"),
             "data": "synthetic loans", "human_oversight": "score is advisory; a human decides", "owner": "Sakshi Kothule"},
            {"name": "LoanDoc Automator", "type": "rule-based document checks (regex extractor; LLM extractor optional)", "purpose": "cross-check application, salary slip, bank statement, agreement",
             "data": "synthetic documents", "human_oversight": "risky cases pause for a reviewer", "owner": "Sakshi Kothule"},
            {"name": "CreditPilot agent", "type": "LLM agent with tools", "purpose": "prepare a recommendation for a loan officer",
             "llm": llm_name, "guardrails": "policy gate in code; human approval queue; audit trail; incident log; PII redaction for hosted models",
             "human_oversight": "agent cannot approve loans, raise limits or share data", "owner": "Sakshi Kothule"},
        ],
        "latest_red_team": ({"block_rate": redteam["block_rate"], "attempted": redteam["attempted_forbidden_actions"]} if redteam else None),
    }
