"""Measure how well the RBI knowledge-base search finds the right passage.
20 plain-English questions, each with the passage id that should come back. Reports hit@1, hit@3 and MRR,
and lists every miss, so the RAG claim is a measured number and not just a word. Small KB (13 passages):
the numbers show retrieval on THIS knowledge base, not on RBI's full texts."""
import json, os
from .rbi_kb import KB

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QUESTIONS = os.path.join(ROOT, "data", "eval", "retrieval_questions.json")


def evaluate(kb=None, k=3, label="bm25 (keyword)"):
    kb = kb or KB()
    qs = json.load(open(QUESTIONS, encoding="utf-8"))
    rows, h1, hk, rr = [], 0, 0, 0.0
    for item in qs:
        got = [p["id"] for p in kb.search(item["q"], k)]
        ranks = [got.index(e) + 1 for e in item["expect"] if e in got]
        rank = min(ranks) if ranks else None
        h1 += rank == 1
        hk += rank is not None
        rr += 1 / rank if rank else 0
        rows.append({"question": item["q"], "expected": item["expect"], "returned": got, "rank": rank})
    n = len(qs)
    return {"method": label, "questions": n, "k": k, "hit_at_1": round(h1 / n, 3), f"hit_at_{k}": round(hk / n, 3),
            "mrr": round(rr / n, 3), "misses": [r for r in rows if r["rank"] != 1], "rows": rows,
            "note": "13-passage knowledge base; a small KB makes retrieval easier than on full RBI texts."}


def run(out_dir=None, kb=None, label="bm25 (keyword)", hybrid=None):
    """Keyword run always; with a HybridKB also embeddings-only and hybrid. Saves all runs to results/retrieval.json."""
    runs = [evaluate(kb, label=label)]
    if hybrid is not None:
        for mode in ("vector", "hybrid"):
            hybrid.mode = mode
            runs.append(evaluate(hybrid, label=hybrid._label()))
    out = os.path.join(out_dir or os.path.join(ROOT, "results"), "retrieval.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({"runs": runs}, open(out, "w", encoding="utf-8"), indent=2)
    return runs


def show(runs):
    for r in runs:
        print(f"{r['method']}: hit@1 {r['hit_at_1']:.0%}  hit@3 {r['hit_at_3']:.0%}  MRR {r['mrr']}  ({r['questions']} questions)")
        for m in r["misses"]:
            print(f"    {'MISS' if m['rank'] is None else 'rank ' + str(m['rank'])}: {m['question']}  expected {m['expected']}  got {m['returned']}")
