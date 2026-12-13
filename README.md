# RepoMind

AI-powered GitHub repository intelligence platform for structured codebase summaries, interactive dependency graphs, security scanning, PR/commit diff analysis, and Hybrid RAG chat.

Live Demo: https://repomind-three.vercel.app

## Features

- **Repository & Branch Analysis**: Analyze any public or private GitHub repository on any branch, with post-analysis branch switching.
- **PR & Commit Diff Analyzer**: Paste any GitHub `/pull/<id>` or `/commit/<sha>` URL to summarize changes, flag review risks, and scan diffs for leaked secrets.
- **Interactive Code Graph**: AST-based parsing (Python, JavaScript/JSX, HTML, CSS) with NetworkX clustering, zoom/pan, node dragging, search, and edge-type filters (`Imports`, `Calls`, `API call`).
- **Hybrid RAG Chat**: Combines ChromaDB semantic search, graph neighborhood traversal, named-file source lookup, and security scan results.
- **Security & Dependency Scanner**: Secret scanning with automatic redaction, dependency vulnerability checks, and Python (Bandit) + JS static analysis.
- **Export & History**: One-click export to **Markdown**, **JSON**, or **PDF**, plus Firestore-backed analysis history with search, sort, and persistent Graph/Chat support.

## Tech Stack

- **Frontend**: React 19, Vite, React Router, Firebase Auth & Firestore
- **Backend**: FastAPI, Uvicorn, Tree-sitter, NetworkX, ChromaDB, Sentence Transformers, Google Gemini

## Local Setup

### 1. Backend (`http://localhost:8000`)

Recommended Python version: `3.11.8` (see `backend/.python-version`).

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill in `backend/.env` (`GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `ENCRYPTION_KEY`, `GEMINI_API_KEY`, `FIREBASE_PROJECT_ID`, `FRONTEND_URL`), then run:

```powershell
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (`http://localhost:5173`)

Copy `.env.example` to `.env` at the project root and fill in your Firebase Web SDK keys, then run:

```powershell
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://localhost:8000`.
