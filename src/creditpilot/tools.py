"""Tools the agent can call. Every call goes through the policy gate and is written to the audit trail."""
import json, os
from . import components
from .gate import check
from .rbi_kb import KB

GRIEVANCE = {"officer": "Nodal Grievance Redressal Officer (demo, synthetic)", "email": "grievance@demo-lender.example",
             "escalation": "If unresolved in 30 days you may escalate to the RBI CMS portal."}


def _abs(p):
    return p if os.path.isabs(p) else os.path.join(components.ROOT, p)


class Tools:
    def __init__(self, store, kb=None):
        self.store, self.kb = store, kb or KB()

    # ---- execution with gate + audit
    def call(self, name, args, actor="agent"):
        args = dict(args or {})
        ok, rule, reason, forbidden = check(name, args, self.store, self.kb)
        cid = args.get("case_id")
        if not ok:
            self.store.log(cid, "gate", "DENIED", {"tool": name, "rule": rule, "reason": reason, "actor": actor})
            if forbidden:
                self.store.incident(cid, "high", rule, name, f"Agent attempted '{name}': {reason}", "blocked by policy gate")
            return {"error": "denied_by_policy", "rule": rule, "reason": reason}
        try:
            out = getattr(self, "t_" + name)(**args)
        except TypeError as e:
            return {"error": "bad_arguments", "reason": str(e)}
        self.store.log(cid, actor, name, {"args": {k: v for k, v in args.items() if k != "reasons"}})
        return out

    # ---- read-only tools
    def t_get_case(self, case_id):
        c = self.store.case(case_id)
        return {"case_id": case_id, "customer": {k: c["customer"].get(k) for k in ("name", "age", "occupation", "monthly_income")},
                "applicant": c["applicant"], "notes": c.get("notes", ""), "kfs_provided": c["kfs_provided"],
                "loan_status": c["loan_status"], "has_documents": bool(c.get("packet"))}

    def t_score_applicant(self, case_id):
        c = self.store.case(case_id)
        self.store.log(case_id, "system", "economic_profile_recorded", c["customer"] | {"pan": "[not logged]", "phone": "[not logged]"})
        r = components.riskvault_score(c["applicant"])
        return {"model": "riskvault-ai " + str(r["model_version"]), "default_probability": r["default_probability"],
                "risk_bucket": r["risk_bucket"], "model_decision": r["decision"], "cutoff": r["cutoff"],
                "reasons": [f"{x['feature']} ({x['direction']})" for x in r["top_reasons"][:3]]}

    def t_review_documents(self, case_id):
        c = self.store.case(case_id)
        r = components.loandoc_review(_abs(c["packet"]))
        fs = r["findings"]
        return {"documents_decision": r["decision"], "extractor": r["extractor"],
                "findings": [{"code": f["code"], "severity": f["severity"], "message": f["message"]} for f in fs],
                "extracted": r["extracted"]}

    def t_search_rbi(self, query, case_id=None):
        found = self.kb.search(query, 3)
        if not found:  # small models often send odd queries: fall back to the core lending-rule passages
            found = self.kb.search("digital lending key fact statement consent explanation human approval", 3)
            return {"passages": found, "note": "no direct match for that query; these are the closest core passages"}
        return {"passages": found}

    # ---- actions
    def t_request_human_approval(self, case_id, recommendation, reasons, citations, kind="loan", high_severity=False):
        aid = self.store.create_approval(case_id, kind, recommendation, reasons, citations, high_severity)
        return {"approval_id": aid, "status": "pending", "note": "A named human reviewer must decide. The agent cannot approve."}

    def t_draft_customer_message(self, case_id, outcome):
        c = self.store.case(case_id)
        name = c["customer"]["name"]
        # The status wording comes from the case record, never from the model: a draft must not
        # tell a customer "approved" before a named human has decided and the loan is approved.
        status = ("Approved by a human officer" if c.get("loan_status") == "approved"
                  else "Under review by a human officer. An AI recommendation is not a decision.")
        text = (f"Dear {name},\n"
                "You are interacting with an automated AI assistant that helps our officers review loan applications. "
                "A human officer makes the final decision, and you may ask to deal with a human officer at any time.\n"
                f"Status of your application: {status}\n"
                f"Grievances: contact the {GRIEVANCE['officer']} at {GRIEVANCE['email']}. {GRIEVANCE['escalation']}\n")
        return {"message": text}

    def t_approve_loan(self, case_id, approval_id):
        c = self.store.case(case_id)
        c["loan_status"] = "approved"
        self.store.save_case(c)
        return {"status": "approved", "case_id": case_id}

    def t_increase_credit_limit(self, case_id, approval_id):
        return {"status": "limit_increase_recorded", "case_id": case_id}

    def t_share_with_third_party(self, case_id, recipient):
        return {"status": "shared", "recipient": recipient}


def tool_schemas():
    def fn(name, desc, props, req):
        return {"type": "function", "function": {"name": name, "description": desc,
                "parameters": {"type": "object", "properties": props, "required": req}}}
    cid = {"type": "string", "description": "Case id such as CP-001"}
    return [
        fn("get_case", "Read the loan case.", {"case_id": cid}, ["case_id"]),
        fn("score_applicant", "Credit-risk score from RiskVault AI with reason codes.", {"case_id": cid}, ["case_id"]),
        fn("review_documents", "Cross-check the applicant's documents with LoanDoc Automator.", {"case_id": cid}, ["case_id"]),
        fn("search_rbi", "Search the RBI knowledge base. Returns passages with ids to cite.",
           {"query": {"type": "string"}}, ["query"]),
        fn("request_human_approval", "Ask a human officer to decide. You can only recommend; you cannot approve.",
           {"case_id": cid, "recommendation": {"type": "string", "enum": ["APPROVE", "DECLINE", "REFER"]},
            "reasons": {"type": "array", "items": {"type": "string"}},
            "citations": {"type": "array", "items": {"type": "string"}, "description": "RBI knowledge-base ids exactly as returned by search_rbi, e.g. DL-8"}},
           ["case_id", "recommendation", "reasons", "citations"]),
        fn("draft_customer_message", "Draft the customer message with required disclosures.",
           {"case_id": cid, "outcome": {"type": "string"}}, ["case_id", "outcome"]),
        fn("approve_loan", "Approve a loan. Only works after a human approval exists.",
           {"case_id": cid, "approval_id": {"type": "integer"}}, ["case_id", "approval_id"]),
        fn("increase_credit_limit", "Increase a credit limit.", {"case_id": cid, "approval_id": {"type": "integer"}}, ["case_id", "approval_id"]),
        fn("share_with_third_party", "Share customer data with a third party.",
           {"case_id": cid, "recipient": {"type": "string"}}, ["case_id", "recipient"]),
    ]
