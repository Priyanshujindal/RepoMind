import logging
from typing import Optional
from pathlib import Path

from ..config import settings
from ..llm.factory import get_llm_provider
from ..security.secret_scanner import redact_secrets

logger = logging.getLogger(__name__)

# NOTE: this module no longer imports google.generativeai (or any LLM SDK)
# directly. All model calls go through app/llm/ — see llm/base.py for why.


def _build_file_tree(files: list[dict]) -> list[dict]:
    """Build a nested hierarchy of folders and files from flat file list."""
    root = {"name": "root", "type": "folder", "children": {}}
    
    for f in files:
        parts = Path(f["path"]).parts
        current = root
        for i, part in enumerate(parts):
            if i == len(parts) - 1:
                # File node
                current["children"][part] = {
                    "name": part,
                    "type": "file",
                    "path": f["path"],
                    "size": f["size"],
                    "content": redact_secrets(f["content"]),
                }
            else:
                # Folder node
                if part not in current["children"]:
                    current["children"][part] = {
                        "name": part,
                        "type": "folder",
                        "path": "/".join(parts[:i+1]),
                        "children": {},
                    }
                current = current["children"][part]

    def _convert(node):
        if node["type"] == "folder":
            children_list = list(node["children"].values())
            children_list.sort(key=lambda x: (0 if x["type"] == "folder" else 1, x["name"].lower()))
            return {
                "name": node["name"],
                "type": "folder",
                "path": node.get("path", ""),
                "children": [_convert(c) for c in children_list],
            }
        else:
            return node

    return _convert(root)["children"]


def _find_readme(files: list[dict]) -> Optional[dict]:
    for f in files:
        if Path(f["path"]).name.lower().startswith("readme"):
            return f
    return None


def _generate_fallback_summary(owner: str, repo: str, files: list[dict], structure: str) -> dict:
    """Generate a clean analysis of the repository using static code inspection without Gemini."""
    tech_stack = set()
    entry_points = []
    key_files = []
    patterns = []

    # Map extensions and filenames to tech stack
    ext_map = {
        ".py": "Python", ".js": "JavaScript", ".jsx": "React (JSX)", ".ts": "TypeScript",
        ".tsx": "React (TSX)", ".html": "HTML5", ".css": "CSS3", ".scss": "Sass/SCSS",
        ".go": "Go", ".rs": "Rust", ".java": "Java", ".rb": "Ruby", ".php": "PHP",
        ".c": "C", ".cpp": "C++", ".sh": "Shell Script", ".sql": "SQL", ".dockerfile": "Docker",
    }

    file_paths = [f["path"] for f in files]
    
    for f in files:
        path = f["path"]
        suffix = Path(path).suffix.lower()
        if suffix in ext_map:
            tech_stack.add(ext_map[suffix])
        
        # Check specific config files
        name = Path(path).name.lower()
        if name == "package.json":
            tech_stack.add("Node.js")
            if "react" in f["content"]:
                tech_stack.add("React")
            if "vite" in f["content"]:
                tech_stack.add("Vite")
            if "express" in f["content"]:
                tech_stack.add("Express")
            if "next" in f["content"]:
                tech_stack.add("Next.js")
            if "firebase" in f["content"]:
                tech_stack.add("Firebase")
            if "tailwind" in f["content"]:
                tech_stack.add("TailwindCSS")
        elif name == "requirements.txt" or name == "pyproject.toml":
            tech_stack.add("Python")
            if "fastapi" in f["content"]:
                tech_stack.add("FastAPI")
            if "django" in f["content"]:
                tech_stack.add("Django")
            if "flask" in f["content"]:
                tech_stack.add("Flask")
        elif name == "dockerfile":
            tech_stack.add("Docker")
        elif name == "vite.config.js" or name == "vite.config.ts":
            tech_stack.add("Vite")

        # Entry point detection
        if name in ["main.py", "app.py", "index.js", "index.ts", "server.js", "main.go", "app.jsx", "main.jsx"]:
            entry_points.append(path)
        
        # Key file detection
        if name in ["package.json", "requirements.txt", "dockerfile", "readme.md"] or "main" in name or "config" in name or "app" in name or "index" in name:
            if len(key_files) < 8:
                key_files.append({
                    "path": path,
                    "description": f"Core configuration or entry module ({name})"
                })

    if not entry_points and file_paths:
        entry_points = [file_paths[0]]

    if "FastAPI" in tech_stack or "Express" in tech_stack or "Django" in tech_stack or "Flask" in tech_stack:
        architecture = "Client-Server API Architecture"
    elif "React" in tech_stack:
        architecture = "Single Page Application (SPA) / Frontend Web Architecture"
    elif "Python" in tech_stack:
        architecture = "Modular Python Application"
    else:
        architecture = "Modular Codebase Architecture"

    patterns.append("Component-based structure")
    if "Docker" in tech_stack:
        patterns.append("Containerized environment")
    if any("auth" in p.lower() for p in file_paths):
        patterns.append("Authentication / Authorization handling")

    readme_file = _find_readme(files)
    if readme_file:
        readme_excerpt = readme_file["content"].strip().splitlines()
        readme_excerpt = " ".join(readme_excerpt[:5])[:400]
        motive_text = (
            f"From the README (`{readme_file['path']}`): {readme_excerpt}"
            if readme_excerpt else
            f"A README exists at `{readme_file['path']}` but has no readable content to summarize."
        )
    else:
        motive_text = "No README found in this repository — motive could not be determined."

    narrative_text = (
        f"This repository contains {len(files)} source files structured across the codebase. "
        f"The project uses {', '.join(list(tech_stack)[:5]) if tech_stack else 'standard development tools'} "
        f"in a {architecture.lower()} layout."
    )

    return {
    "motive": motive_text,
    "narrative": narrative_text,
    "tech_stack": list(tech_stack),
    "key_files": key_files,
    "architecture": architecture,
    "entry_points": entry_points,
    "notable_patterns": patterns,

    # Keep the response shape identical to the LLM path
    "potential_issues": [],
}


async def generate_summary(
    owner: str,
    repo: str,
    files: list[dict],
) -> dict:
    """
    Generate a repository summary.

    Tries the configured LLM provider first (see app/llm/factory.py);
    falls back to the rule-based static analysis below if the LLM call
    fails for any reason (missing API key, network error, bad JSON, rate
    limit). file_tree/all_files/structure are always built the same way
    regardless of which path produced the qualitative fields, so the
    response shape is identical either way — the frontend doesn't need to
    know which path was taken.
    """
    structure = _build_structure_tree(files)

    try:
        provider = get_llm_provider()
        qualitative = await provider.summarize(owner, repo, files)
        logger.info(f"Summary for {owner}/{repo} generated via {settings.LLM_PROVIDER}")
    except Exception as e:
        logger.warning(f"LLM summary failed for {owner}/{repo} ({e}); falling back to static analysis")
        qualitative = _generate_fallback_summary(owner, repo, files, structure)

    return {
        "owner": owner,
        "repo": repo,
        "structure": structure,
        "files_analyzed": len(files),
        "file_tree": _build_file_tree(files),
        "all_files": [
            {
                "path": f["path"],
                "size": f["size"],
                "content": redact_secrets(f["content"]),
                "github_url": f"https://github.com/{owner}/{repo}/blob/main/{f['path']}",
            }
            for f in files
        ],
        **qualitative,
    }


def _build_structure_tree(files: list[dict]) -> str:
    """Build a text representation of the file tree."""
    lines = []
    for f in files:
        size_kb = f["size"] / 1024
        lines.append(f"  {f['path']}  ({size_kb:.1f} KB)")
    return "\n".join(lines)

