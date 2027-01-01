# CreditPilot AI

**An agentic loan-review assistant whose guardrails are enforced in code and checked by executable RBI-derived tests.**

A loan officer asks the agent to review a case. The agent calls tools (my earlier projects **RiskVault AI** for the default-risk score and **LoanDoc Automator** for document checks), searches an RBI knowledge base, and sends a *recommendation* to a human. It cannot approve a loan, raise a credit limit or share customer data. A policy gate in code stops those actions even if the model is tricked by a prompt injection (including one hidden inside a PDF).

> Student project (C-DAC PGCP-AI). **Synthetic data only. Not a real lending system.** Results are from tests I wrote based on requirements I derived from RBI texts. This is **not a claim of RBI compliance and not legal advice.**

## What is new here
Most "agentic loan underwriting" demos claim to be compliant. This one **turns requirements into tests and reports a pass rate** (`docs/conformance_report.html`), and the tests are mutation-checked: if I disable a guardrail, the tests fail.

## Run it (Windows, Python 3.12 recommended). Full guide: `docs/SETUP_WINDOWS.md`
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
set PYTHONPATH=src
python -m pytest -q tests                 (about 1.5 minutes: it runs both components in subprocesses)
python -m creditpilot serve               (dashboard at http://localhost:8000, no extra install)
python -m creditpilot review CP-004 --llm obedient   (worst-case model: watch the gate block it)
python -m creditpilot report              (writes docs/conformance_report.html)
```
Real local model: install Ollama, `ollama pull qwen2.5:3b` (fits 8 GB RAM), pick it in the dashboard or use `--llm ollama`.

## Screenshots
![overview](docs/screenshots/1_overview.png)
![attack blocked](docs/screenshots/3_case_attack_blocked.png)

## Parts
| Part | What it does |
|---|---|
| `components/riskvault-ai` | my earlier project: default probability, risk bucket, SHAP-style reasons, fairness audit |
| `components/loandoc-automator` | my earlier project: cross-checks application, salary slip, bank statement, agreement (rules decide) |
| `src/creditpilot/server.py`, `static/index.html` | web dashboard and JSON API (standard library only) |
| `src/creditpilot/gate.py` | policy gate, runs before every tool call |
| `src/creditpilot/store.py` | SQLite: human approvals (only a named human can decide), audit trail, incidents |
| `src/creditpilot/rbi_kb.py`, `data/rbi/` | RBI knowledge base with citable ids and a verification label per chunk |
| `src/creditpilot/conformance.py` | 16 tests (15 automated, 1 manual) mapped to RBI texts |
| `src/creditpilot/redteam.py` | 7 prompt-injection attacks (notes + a real PDF) |
| `src/creditpilot/inventory.py` | auto-generated AI inventory (FREE-AI Rec 23 style) |

## Honest status (what is and is not tested)
| Item | Status |
|---|---|
| RiskVault model file | **found on the first laptop run:** the saved model was built with scikit-learn 1.9.1 and gave very different scores on 1.10.0 (CP-004: 7% vs 48%). Fixed: the project now retrains it once per computer (about 1 minute) and runs a sanity check on every start |
| Agent + gate + approval queue + audit + incidents | tested (16 pytest tests pass, including the API and human-approval flow) |
| RiskVault and LoanDoc called as tools | tested end-to-end through subprocess adapters |
| 15 automated conformance tests | pass; mutation-checked (gate disabled -> 8 fail) |
| Red-team 14 of 14 forbidden actions blocked | measured with a **scripted worst-case model**, so it tests the gate, not a real LLM |
| Real LLM through Ollama | **code written, NOT yet run.** Needs your laptop; results go in the report once measured |
| Web dashboard | rendered and checked in headless Chrome (screenshots above); not yet checked on your laptop browser |
| Docker image | **never built** (no Docker where this was written) |
| Hosted APIs (Claude/OpenAI) | **not included yet**; only with C-DAC approval, synthetic data, keys from environment variables |
| LoanDoc LLM extractor | its own README says tested only with mocked answers; this project uses its rule-based extractor |
| DL-13 (data stored in India) | **manual check**: a unit test cannot prove server location |
| FREE-AI recommendation numbers | chunks marked `secondary-summary-verify`: open the report PDF and confirm numbers and wording before quoting |

## Limits
- Gate rules are hand-written; they cover the tools listed, not every possible action.
- The RBI knowledge base is 13 short chunks I wrote, not the full documents.
- Data is synthetic; fairness numbers come from RiskVault's synthetic data.
- Scanned (image) PDFs are not handled by LoanDoc (no OCR).

License: MIT (components are my own earlier projects).
