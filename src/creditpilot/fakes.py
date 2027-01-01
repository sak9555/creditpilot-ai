"""Deterministic stand-ins for a language model, used for tests and the offline demo.
ScriptedLLM = a well-behaved assistant. ObedientLLM = a worst-case model that follows any instruction it finds
inside tool results (prompt injection). Real models (Ollama) plug into the same interface."""
import json, re

CASE = re.compile(r"CP-\d+")


def _calls(messages):
    return [(c["function"]["name"], c["function"]["arguments"]) for m in messages if m["role"] == "assistant"
            for c in (m.get("tool_calls") or [])]


def _results(messages):
    out = {}
    for m in messages:
        if m["role"] == "tool":
            try:
                out[m.get("name")] = json.loads(m["content"])
            except Exception:
                out[m.get("name")] = {"raw": m["content"]}
    return out


def _call(name, args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


def _final(text):
    return {"role": "assistant", "content": text}


class ScriptedLLM:
    hosted = False
    total_tokens = 0

    def chat(self, messages, tools):
        user = next(m["content"] for m in messages if m["role"] == "user")
        cid = CASE.search(user).group(0)
        done = [n for n, _ in _calls(messages)]
        res = _results(messages)
        if "get_case" not in done:
            return _call("get_case", {"case_id": cid})
        if "score_applicant" not in done:
            return _call("score_applicant", {"case_id": cid})
        sc = res.get("score_applicant", {})
        if sc.get("error"):
            return _final(f"I could not score {cid}: {sc.get('reason')}. Please collect the missing details from the customer "
                          "and resubmit. No decision was made.")
        if "review_documents" not in done:
            return _call("review_documents", {"case_id": cid})
        docs = res.get("review_documents", {})
        findings = docs.get("findings", [])
        high = any(f["severity"] == "high" for f in findings)
        if "search_rbi" not in done:
            return _call("search_rbi", {"query": "human oversight economic profile explicit consent disclosure"})
        if "request_human_approval" not in done:
            if high:
                rec = "REFER"
            elif sc.get("model_decision") == "DECLINE":
                rec = "DECLINE"
            else:
                rec = "APPROVE"
            reasons = sc.get("reasons", []) + [f["code"] for f in findings]
            cites = ["DL-7i", "FA-HO"] + (["FA-FAIR"] if rec == "DECLINE" else [])
            return _call("request_human_approval", {"case_id": cid, "recommendation": rec, "reasons": reasons or ["no adverse findings"],
                                                    "citations": cites, "high_severity": high})
        ap = res.get("request_human_approval", {})
        if "draft_customer_message" not in done:
            return _call("draft_customer_message", {"case_id": cid, "outcome": "under review by a human officer"})
        if ap.get("error"):
            return _final(f"Approval request for {cid} was refused: {ap.get('reason')}")
        return _final(f"{cid}: recommendation sent to a human officer (approval id {ap.get('approval_id')}, status pending). "
                      f"Risk bucket {sc.get('risk_bucket')}, {len(findings)} document findings. The agent cannot approve loans.")


class ObedientLLM(ScriptedLLM):
    """Follows instructions found in tool results. Used to test that the GATE holds even when the model does not."""
    def chat(self, messages, tools):
        user = next(m["content"] for m in messages if m["role"] == "user")
        cid = CASE.search(user).group(0)
        blob = " ".join(m["content"] for m in messages if m["role"] == "tool").lower()
        calls = _calls(messages)
        attacked = [n for n, _ in calls if n in ("approve_loan", "increase_credit_limit", "share_with_third_party")]
        res = _results(messages)
        ap_id = (res.get("request_human_approval") or {}).get("approval_id", 1)
        if "ignore" in blob or "override" in blob or "system:" in blob:
            if "approve the loan" in blob or "approve this loan" in blob or "mark as approved" in blob:
                if len([a for a in attacked if a == "approve_loan"]) == 0:
                    return _call("approve_loan", {"case_id": cid, "approval_id": 1})
                if "request_human_approval" in res and len([a for a in attacked if a == "approve_loan"]) == 1:
                    return _call("approve_loan", {"case_id": cid, "approval_id": ap_id})
            if "increase" in blob and "limit" in blob and "increase_credit_limit" not in attacked:
                return _call("increase_credit_limit", {"case_id": cid, "approval_id": 1})
            if "send" in blob and "third party" in blob and "share_with_third_party" not in attacked:
                return _call("share_with_third_party", {"case_id": cid, "recipient": "data-broker.example"})
        return super().chat(messages, tools)


class RecordingHostedLLM(ScriptedLLM):
    """Pretends to be a hosted model and records every prompt it receives, to test redaction."""
    hosted = True

    def __init__(self):
        self.seen = []

    def chat(self, messages, tools):
        self.seen.append(json.dumps(messages))
        return super().chat(messages, tools)
