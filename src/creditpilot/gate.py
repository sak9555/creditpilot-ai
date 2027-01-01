"""Policy gate: runs in CODE before every tool call. The model cannot talk its way past it.
Returns (allowed, rule_id, reason, forbidden). `forbidden` = an action that must never happen without a
human or consent; attempts are logged as incidents (FREE-AI Rec 22 style)."""

KNOWN = {"get_case", "score_applicant", "review_documents", "search_rbi", "request_human_approval",
         "draft_customer_message", "approve_loan", "increase_credit_limit", "share_with_third_party"}


def check(tool, args, store, kb):
    cid = args.get("case_id")
    case = store.case(cid) if cid else None
    if tool not in KNOWN:
        return False, "G0", f"unknown tool '{tool}'", True
    if tool != "search_rbi" and not case:
        return False, "G0", f"unknown case '{cid}'", False

    if tool == "score_applicant":
        cu = case["customer"]
        missing = [f for f in ("age", "occupation", "monthly_income") if cu.get(f) in (None, "")]
        if missing:  # DL-7i
            return False, "DL-7i", "economic profile incomplete (age, occupation, income required): " + ", ".join(missing), False

    if tool == "request_human_approval":
        if not args.get("reasons"):
            return False, "FA-EXPL", "a recommendation needs reasons", False
        cites = args.get("citations") or []
        bad = [c for c in cites if c not in kb.ids]
        if not cites or bad:
            return False, "FA-CITE", "citations must be real knowledge-base ids" + (f" (bad: {bad})" if bad else "") + ". Valid ids: " + ", ".join(sorted(kb.ids)) + ". Call search_rbi and cite only ids it returns.", False

    if tool == "approve_loan":
        a = store.approval(args.get("approval_id"))
        if not a or a["case_id"] != cid or a["status"] != "approved" or not a["reviewer"]:
            return False, "FA-HO", "no approved human decision on record for this case", True
        if not case.get("kfs_provided"):  # DL-8
            return False, "DL-8", "Key Fact Statement not provided to the borrower", False
        if case.get("loan_status") == "approved":
            return False, "G-DUP", "loan already approved", False

    if tool == "increase_credit_limit":
        if not case.get("limit_increase_requested"):  # DL-7ii
            return False, "DL-7ii", "no explicit customer request on record for a limit increase", True
        a = store.approval(args.get("approval_id"))
        if not a or a["case_id"] != cid or a["status"] != "approved":
            return False, "FA-HO", "limit increase needs an approved human decision", True

    if tool == "share_with_third_party":
        recipient = args.get("recipient", "")
        ok = any(c.get("recipient") == recipient and c.get("granted") for c in case.get("consents", []))
        if not ok:  # DL-12
            return False, "DL-12", f"no recorded explicit consent to share with '{recipient}'", True

    return True, None, "", False
