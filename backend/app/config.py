import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the backend directory
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path, override=True)


class Settings:
    """Application settings loaded from environment variables."""

    # GitHub OAuth (separate app for repo access — NOT the Firebase login one)
    GITHUB_CLIENT_ID: str = os.getenv("GITHUB_CLIENT_ID", "")
    GITHUB_CLIENT_SECRET: str = os.getenv("GITHUB_CLIENT_SECRET", "")
    GITHUB_REDIRECT_URI: str = os.getenv(
        "GITHUB_REDIRECT_URI", "http://localhost:8000/auth/github/callback"
    )
    GITHUB_OAUTH_SCOPES: str = "repo read:user"

    # Encryption
    ENCRYPTION_KEY: str = os.getenv("ENCRYPTION_KEY", "")

    # LLM provider — "gemini" for now; add "claude" in llm/factory.py when swapping.
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini")

    # Gemini
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    GEMINI_CHAT_MODEL: str = os.getenv("GEMINI_CHAT_MODEL", "")

    # Groq
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    # Claude (Anthropic)
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")

    # Max characters of file content sent to the LLM per summarize call.
    # Provider-agnostic budget; each provider's _chunk_files respects it.
    MAX_LLM_CONTEXT_CHARS: int = int(os.getenv("MAX_LLM_CONTEXT_CHARS", "60000"))

    # Firebase
    FIREBASE_PROJECT_ID: str = os.getenv("FIREBASE_PROJECT_ID", "repomind-app-2026")
    FIREBASE_SERVICE_ACCOUNT_PATH: str = os.getenv(
        "FIREBASE_SERVICE_ACCOUNT_PATH",
        str(Path(__file__).resolve().parent.parent / "firebase-service-account.json"),
    )

    # Frontend
    FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://localhost:5173")

    # Repo processing
    IGNORED_DIRS: set = {
        ".git",
        "node_modules",
        "dist",
        "build",
        "venv",
        "__pycache__",
        "target",
        "coverage",
        ".next",
        ".nuxt",
        "vendor",
        "bower_components",
        ".tox",
        "env",
        ".env",
    }

    SUPPORTED_EXTENSIONS: set = {
        ".py", ".js", ".jsx", ".ts", ".tsx",
        ".html", ".css", ".scss", ".less",
        ".json", ".yaml", ".yml", ".toml",
        ".md", ".txt", ".rst",
        ".java", ".go", ".rs", ".rb",
        ".c", ".cpp", ".h", ".hpp",
        ".sh", ".bash", ".zsh",
        ".sql", ".graphql",
        ".xml", ".svg",
        ".env.example", ".gitignore",
        ".dockerfile",
    }

    # Also match files without extensions that are important
    SUPPORTED_FILENAMES: set = {
        "Dockerfile",
        "Makefile",
        "Procfile",
        "Gemfile",
        "Rakefile",
        ".gitignore",
        ".env.example",
        "requirements.txt",
        "setup.py",
        "setup.cfg",
        "pyproject.toml",
        "package.json",
        "tsconfig.json",
        "README",
        "LICENSE",
    }

    MAX_FILE_SIZE_BYTES: int = 100_000  # Skip files larger than 100KB
    MAX_CHUNK_CHARS: int = 4000

    # Graph pipeline — ChromaDB persistence for per-repo file document embeddings.
    CHROMA_PERSIST_DIR: str = os.getenv(
        "CHROMA_PERSIST_DIR",
        str(Path(__file__).resolve().parent.parent / ".chroma"),
    )


settings = Settings()
