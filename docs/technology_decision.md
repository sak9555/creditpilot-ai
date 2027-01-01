# Technology decisions (one page for the report)

| Choice | Why | Alternative not used (why) |
|---|---|---|
| Plain Python agent loop + code gate (now) | small enough to test every step; the gate is the contribution | LangGraph: planned week 2 for checkpointing and `interrupt()` human approval; not added yet because it is not installed/tested here |
| Ollama + open-weight 3-4B model | runs on 8 GB RAM; no customer data leaves the machine | hosted LLMs: only with C-DAC approval and synthetic data |
| SQLite | audit trail and approvals in one file, easy to inspect | Postgres: overkill for a demo |
| BM25 with light stemming over 13 RBI chunks | simple, measurable, no downloads | BGE-M3 + Qdrant hybrid: planned if time; measure before/after |
| MCP: LoanDoc already exposes an MCP server (`mcp_server.py`) | CreditPilot tools can be moved behind MCP in week 4 | not done yet |
| Subprocess adapters for the two repos | both use a top-level `src` package and clash if imported together | merge the repos: loses their independent history |
| Tests as the evidence of "conformance" | a pass rate beats a claim | LLM-as-judge: noisy with small models |

Planned, not built: LangGraph human-approval node, hybrid retrieval, Langfuse tracing, SHAP-vs-reason fairness slice, real-LLM red-team run, Docker/Hugging Face deployment.
