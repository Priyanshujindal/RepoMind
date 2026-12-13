import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import github_oauth, summarize, graph, chat, diff

# ── Logging ────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

# ── FastAPI Application ────────────────────────────────────────────────
app = FastAPI(
    title="RepoMind API",
    description="AI-powered GitHub repository analysis backend",
    version="0.1.0",
)

# ── CORS ───────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.FRONTEND_URL,
        "http://localhost:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ────────────────────────────────────────────────────────────
app.include_router(github_oauth.router)
app.include_router(summarize.router)
app.include_router(graph.router)
app.include_router(chat.router)
app.include_router(diff.router)


# ── Health Check ───────────────────────────────────────────────────────
@app.get("/health")
async def health():
    return {"status": "ok", "service": "repomind-api"}


@app.on_event("startup")
async def startup_event():
    logger.info("🚀 RepoMind API starting up")
    logger.info(f"   Frontend URL: {settings.FRONTEND_URL}")
    logger.info(f"   Firebase project: {settings.FIREBASE_PROJECT_ID}")

    # Validate critical settings
    warnings = []
    if not settings.GITHUB_CLIENT_ID:
        warnings.append("GITHUB_CLIENT_ID is not set — GitHub OAuth will not work")
    if not settings.ENCRYPTION_KEY:
        warnings.append("ENCRYPTION_KEY is not set — token storage will fail")
    if not settings.GEMINI_API_KEY:
        warnings.append("GEMINI_API_KEY is not set — AI summaries will be disabled")

    for w in warnings:
        logger.warning(f"   ⚠️  {w}")

# Trigger reload to load backend/.env variables with model update