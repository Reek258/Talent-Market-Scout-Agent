# Talent Market Scout (backend)

## Run
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env  # fill keys
python cli.py "data analyst" "Bangalore" "in"
```

## Evals
```powershell
cd backend
python evals/run_phase1.py
python evals/run_phase2.py
```
