# Frontend (React + TypeScript, Vite)

The customer success manager's UI: request form → clarifying questions (only if
the agent pauses) → brief. Talks to the FastAPI backend; API keys never reach the
browser.

## Run

```powershell
cd frontend
npm install
copy .env.example .env   # VITE_API_BASE_URL (default http://localhost:8000)
npm run dev              # http://localhost:5173
```

Start the backend first (one worker):

```powershell
cd backend
uvicorn api:app --reload --port 8000
```

The backend allows CORS only for `http://localhost:5173` by default. To change it,
set `FRONTEND_ORIGIN` on the backend.

## Build

```powershell
npm run build            # typecheck + production bundle in dist/
```

## Views

- `RequestForm` — role, location, seniority, work mode, currency, details.
- `QuestionsForm` — shown only when the graph calls `interrupt()`.
- `Brief` — demand, pay (salary bar), skills, insights, recommendation, run notes,
  and a "Copy Markdown" button.

State is local `useState` only. No router, store, login or database.
