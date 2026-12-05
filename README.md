# CodeFlow AI

Upload a zip (or paste a public GitHub link) and get six views of the repo:
architecture map, code explanation, file guide, code-flow animation, bug-finder animation, project summary.

**Stack:** React (Vite) + React Flow, FastAPI, MongoDB (Motor), Gemini free tier (required).
**DSA used:** BFS (layers + flow order), Tarjan SCC (circular imports), reverse-graph BFS (bug blast radius), keyword ranking (bug search).

## Run it locally

You need: Python 3.10+, Node 18+, and MongoDB (Docker or a local install).

### 1. MongoDB
```bash
docker compose up -d        # or start your local mongod on port 27017
```

### 2. Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
# required: paste your free Gemini key into GEMINI_API_KEY in .env
uvicorn app.main:app --reload --port 8000
```
Check http://localhost:8000/docs opens.

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173

## Gemini API Key (required)
Get a free key at https://aistudio.google.com/apikey (no card). Put it in `backend/.env` as `GEMINI_API_KEY`.

The backend will refuse to start without a valid `GEMINI_API_KEY`. All six views (summary, explanation, files, architecture, flow, bug) require successful Gemini API calls — there is no static-analysis fallback.

## Project layout
```
backend/app/
  ingest.py     zip extraction (zip-slip safe) + GitHub download
  analyzer.py   parses Python (ast) and JS/TS (regex), resolves imports to repo files
  graph.py      BFS, Tarjan SCC, blast radius
  bugs.py       stack-trace parsing + keyword suspect ranking
  insights.py   prompts for summary / explanation / file briefs / bug explanation
  llm.py        Gemini client with retry
  main.py       API routes + MongoDB caching
frontend/src/
  components/   Upload, Options, Graph, Player, Views
```

## Known limits
- Import graph is built for Python and JS/TS/Vue. Other languages show in the file guide and summary but not in graphs.
- Private GitHub repos need a token (not wired to the UI).
- Uploaded repos are stored in `backend/data/` and never deleted automatically.
