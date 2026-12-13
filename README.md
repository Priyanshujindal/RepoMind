# RepoMind

**AI-Powered GitHub Repository Intelligence, Dependency Mapping & Security Analysis Platform**

- **Live App:** https://repomind-three.vercel.app
- **Source Code:** https://github.com/Priyanshujindal/RepoMind

---

## Overview

RepoMind transforms any public or private GitHub repository into an interactive architectural workspace. Given a repository URL (or a Pull Request / Commit URL), it clones and parses the codebase using Tree-sitter ASTs, constructs a multi-relation dependency graph with NetworkX, indexes code chunks into ChromaDB for semantic retrieval, runs automated security and dependency checks, and provides an AI-powered Hybrid RAG chat interface grounded in the repository's actual source and structure.

---

## Key Features & Engineering Highlights

- **Repository & Branch-Aware Analysis**
  - Analyzes public and private GitHub repositories (via GitHub OAuth or encrypted Personal Access Tokens stored with Fernet encryption).
  - Supports **pre-analysis branch selection** and **post-analysis branch switching**, extracting project motive, code narrative, architecture, tech stack, key files, entry points, and notable patterns.
- **Interactive AST Code Graph Explorer**
  - Parses Python, JavaScript/JSX, HTML, and CSS using **Tree-sitter** and builds a directed **NetworkX `MultiDiGraph`** (`IMPORTS`, `CALLS`, `API_CALL`).
  - Aggregates large repositories into drill-down folder clusters (`GET /graph/{job_id}/cluster`) and renders a custom interactive SVG force-directed graph with zoom/pan, node dragging, search, clickable edge-type filters, neighborhood highlighting, and a syntax/line-numbered **View Code** modal.
- **Hybrid RAG Codebase Chat**
  - Combines **ChromaDB** semantic vector search (`sentence-transformers`), **NetworkX** graph neighborhood traversal, named-file full-source lookup, and security scan findings to answer codebase and architecture questions accurately.
  - Includes clickable source-file citations, markdown/code formatting, starter prompts, and parallelized async retrieval (`asyncio.gather` + `asyncio.to_thread`).
- **Pull Request & Commit Diff Analyzer**
  - Accepts GitHub `/pull/<id>` and `/commit/<sha>` URLs (`POST /analyze-diff`) to compute file/line diff statistics, scan patches for leaked secrets, and generate AI review summaries and risk notes.
- **Automated Security & Dependency Scanning**
  - Detects and redacts hardcoded secrets, checks dependencies for known vulnerabilities, and runs static analysis (**Bandit** for Python + JS pattern checks).
- **Exportable Reports & Persistent History**
  - One-click export of full analysis reports to **Markdown (`.md`)**, **JSON (`.json`)**, or **PDF** (print-ready view).
  - **Firebase Auth & Firestore** history with search, sorting, live re-run, and persisted Graph/Chat support.

---

## Architecture

```text
React + Vite SPA (Vercel)
   │  Firebase Auth (Email / Google / GitHub) + Firestore History
   ▼
FastAPI Backend (Render / Uvicorn)
   ├── Async Job Queue ──► GitHub Zipball Ingestion (Branch-aware)
   ├── AST & Graph     ──► Tree-sitter Parsers ──► NetworkX MultiDiGraph (JSON)
   ├── Vector Memory   ──► Sentence Transformers ──► ChromaDB (.chroma)
   ├── Security Suite  ──► Secret Scanner/Redactor + Bandit + Dependency Check
   └── AI Intelligence ──► Google Gemini (Summary, Diff Review, Hybrid RAG Chat)
```

---

## Tech Stack

- **Frontend:** React 19, Vite 8 (route & vendor code-splitting), React Router DOM 7, Custom CSS Design System, Custom SVG Graph & Tree Explorer
- **Backend:** FastAPI, Uvicorn, HTTPX, Cryptography (Fernet), Python 3.11
- **Code Analysis & AI:** Tree-sitter (`python`, `javascript`, `html`, `css`), NetworkX, ChromaDB, Sentence Transformers, Bandit, Google Gemini API
- **Auth, Database & Hosting:** Firebase Authentication, Cloud Firestore, Vercel (Frontend), Render (Backend)

---

## Project Structure

```text
RepoMind/
├── backend/
│   ├── app/
│   │   ├── graph/            # NetworkX graph builder, traversal, walker & Tree-sitter parsers
│   │   ├── ingestion/        # Branch-aware GitHub zipball downloader & file walker
│   │   ├── jobs/             # In-memory async job queue & status models
│   │   ├── llm/              # Provider abstraction (Gemini, Claude, Groq)
│   │   ├── routers/          # /summarize, /branches, /graph, /chat, /analyze-diff, /auth/github
│   │   ├── security/         # Secret scanner/redactor, dependency check, static analysis
│   │   ├── services/         # GitHub API, crypto, token storage, vector memory, summarizer
│   │   ├── config.py
│   │   ├── firebase_auth.py
│   │   └── main.py
│   └── requirements.txt
├── public/
├── src/
│   ├── components/           # GraphExplorer, FileExplorer, ChatPanel, CodeViewerModal, etc.
│   ├── contexts/             # Firebase AuthContext
│   ├── firebase/             # Firebase client initialization
│   ├── pages/                # Home, Login, Signup, Dashboard, History, About
│   ├── services/             # Backend API client & Firestore history service
│   └── utils/                # Markdown / JSON / PDF report exporter
├── index.html
├── package.json
├── vercel.json
└── vite.config.js
```

---

## Local Development

### 1. Backend (`http://localhost:8000`)

Recommended Python version: `3.11.8` (see `backend/.python-version`).

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Configure `backend/.env` with `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_REDIRECT_URI`, `ENCRYPTION_KEY`, `GEMINI_API_KEY`, `FIREBASE_PROJECT_ID`, and `FRONTEND_URL`, then start the API:

```powershell
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (`http://localhost:5173`)

Copy `.env.example` to `.env` at the project root and add your Firebase Web SDK keys, then run:

```powershell
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://localhost:8000`.
