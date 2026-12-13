"""
Static code security patterns.

Python: Bandit — AST-based (parses, never executes, the target code), so
it's safe to run as a subprocess against an untrusted cloned repo.

JS: no tool as standard as Bandit is readily available here, so this is a
small, explicitly-labeled best-effort regex pass over a short list of
known-risky patterns. Same "pointers to check, not gospel" honesty framing
already used for the LLM's potential_issues feature — this is weaker than
that (no code understanding at all, just string matching) and says so.
"""
import json
import logging
import re
import subprocess

logger = logging.getLogger(__name__)

MAX_BANDIT_FINDINGS = 30

JS_STATIC_FINDINGS_DISCLAIMER = "Best-effort pattern matching, not a full static analysis."

_JS_RISKY_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("eval_call", re.compile(r"\beval\s*\(")),
    ("dangerously_set_inner_html", re.compile(r"dangerouslySetInnerHTML")),
    ("document_write", re.compile(r"document\.write\s*\(")),
    ("child_process_exec_with_concat", re.compile(r"child_process\.exec\s*\([^)]*\+")),
]

_JS_EXTENSIONS = (".js", ".jsx", ".ts", ".tsx")


def run_bandit(repo_path: str) -> list[dict]:
    """
    Run `bandit -r <repo_path> -f json` and return a bounded list of
    {path, line, severity, issue, test_id} findings.

    Bandit exits non-zero when it finds issues — that's expected output,
    not a subprocess failure, so the exit code is never checked, only
    whether stdout parses as JSON.
    """
    try:
        proc = subprocess.run(
            ["bandit", "-r", repo_path, "-f", "json"],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except FileNotFoundError:
        logger.warning("bandit is not installed; skipping Python static analysis")
        return []
    except subprocess.TimeoutExpired:
        logger.warning("bandit timed out analyzing %s", repo_path)
        return []

    if not proc.stdout:
        logger.warning("bandit produced no stdout (stderr: %s)", (proc.stderr or "")[:500])
        return []

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        logger.warning("bandit output was not valid JSON")
        return []

    findings = []
    for result in data.get("results", [])[:MAX_BANDIT_FINDINGS]:
        filename = result.get("filename", "")
        relative = filename.replace(repo_path, "").lstrip("/\\")
        findings.append(
            {
                "path": relative or filename,
                "line": result.get("line_number"),
                "severity": (result.get("issue_severity") or "").lower(),
                "issue": result.get("issue_text", ""),
                "test_id": result.get("test_id", ""),
            }
        )
    return findings


def scan_js_patterns(files: list[dict]) -> list[dict]:
    """Regex-only sweep over JS/TS files for a short list of known-risky call patterns."""
    findings = []

    for f in files:
        if not f["path"].lower().endswith(_JS_EXTENSIONS):
            continue
        content = f["content"]
        for kind, pattern in _JS_RISKY_PATTERNS:
            for match in pattern.finditer(content):
                line_no = content.count("\n", 0, match.start()) + 1
                findings.append(
                    {
                        "path": f["path"],
                        "line": line_no,
                        "kind": kind,
                        "snippet": match.group(0),
                    }
                )

    return findings
