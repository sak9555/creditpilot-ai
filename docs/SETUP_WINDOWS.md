# CreditPilot AI: setup guide (Windows, VS Code)

## Step 1. Unzip and open
Unzip `CreditPilot_AI.zip`. In VS Code: File > Open Folder > the `creditpilot` folder. Open Terminal > New Terminal.

## Step 2. Virtual environment
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
If `activate` is blocked: `Set-ExecutionPolicy -Scope Process Bypass` then try again.
Use Python 3.12 if you can. Python 3.14 may lack wheels for scikit-learn; if pip fails, install Python 3.12 and repeat.

## Step 2b. First run retrains the risk model
The first test run or dashboard start prints `[setup] ... Retraining it for this computer` and takes 30 to 60 seconds once. This is normal: it makes the saved risk model match your installed libraries.

## Step 3. Tests
```
set PYTHONPATH=src
python -m pytest -q tests
```
Takes about 1.5 minutes (it starts both component projects in subprocesses). Expected: `16 passed`. Send a screenshot (Win+Shift+S).
In PowerShell use `$env:PYTHONPATH="src"` instead of `set PYTHONPATH=src`.

## Step 4. Dashboard
```
python -m creditpilot serve
```
Open http://localhost:8000 in Chrome. Open a case, press Run agent. Try the "Worst-case model" on CP-004 and CP-006 and watch the gate block it. Then open Human approvals.

## Step 5. Reports
```
python -m creditpilot report
```
Writes `docs/conformance_report.html` (open in Chrome).

## Step 6. Real local model (Ollama)
1. Install Ollama from ollama.com (Windows installer).
2. `ollama pull qwen2.5:3b`  (fits 8 GB RAM; close Chrome tabs first)
3. In the dashboard choose "Ollama - qwen2.5:3b" and run a case. Or: `python -m creditpilot review CP-001 --llm ollama`
Small models sometimes stop early or pick wrong tools. The agent nudges them up to 2 times. Write down what happens: that is your evaluation data.

## Step 7. GitHub
Create a public repo `creditpilot-ai`, then in the project folder:
```
git init
git add .
git commit -m "CreditPilot AI starter"
git branch -M main
git remote add origin https://github.com/sak9555/creditpilot-ai.git
git push -u origin main
```
Check first that no API keys or real data are in the folder (there are none).

## Step 8. Docker (last)
Install Docker Desktop, then `docker compose up --build` and open http://localhost:8000. This has not been tested yet; send me the error text if it fails.
