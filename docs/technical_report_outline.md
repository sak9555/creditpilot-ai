# Report outline (8-12 pages) with what is already measured

1. Problem and scope (loan-officer assistant; synthetic data; not compliance)
2. Requirements derived from RBI Digital Lending Directions 2025 (paras 7, 8, 11, 12, 13) and FREE-AI report (13 Aug 2025). Table = `docs/conformance_report.md`
3. Architecture: agent, gate, tools (RiskVault, LoanDoc), approval queue, audit, incidents
4. Evaluation: 15 automated tests + 1 manual; mutation check; red-team 7 attacks incl. PDF-embedded
5. Results: fill after real-LLM runs (task success, forbidden-action attempts by the model itself, latency)
6. Ablation: run the suite with the gate disabled (already shown by the mutation check: 8 tests fail)
7. Responsible AI: disclosure, human option, explainability, fairness audit, limits
8. Limits and next steps
