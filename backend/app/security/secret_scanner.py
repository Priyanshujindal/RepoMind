"""
Regex-based detection and redaction of hardcoded credentials in file content.

This runs against files that are ALREADY allowed through the ingestion
allowlist (.py, .js, .json, .yaml, etc.) — the real leak surface isn't
.env files (those are already excluded by config.py's allowlist), it's
credentials hardcoded directly in normal source/config files.

Every match is redacted before it's ever returned, so callers (embedding
pipeline, API responses) never have to remember to redact it themselves.
"""
import re

_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("slack_token", re.compile(r"xox[baprs]-[0-9A-Za-z-]+")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")),
    (
        "generic_credential_assignment",
        re.compile(
            r"(?:api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{8,}['\"]",
            re.IGNORECASE,
        ),
    ),
]

# The detection pattern above only matches the `-----BEGIN...-----` header
# line (as specified), which is enough to flag a finding — but redacting
# just that line would leave the actual key bytes sitting in the "redacted"
# output. Redaction needs the whole PEM block, header through footer.
_PRIVATE_KEY_BLOCK_RE = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----[\s\S]*?-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)


def _redact_match(kind: str, matched: str) -> str:
    if kind == "generic_credential_assignment":
        # Keep the key name (e.g. `api_key =`) but hide the quoted value —
        # the assignment shape is useful signal, the value never is.
        sep_match = re.search(r"[:=]", matched)
        prefix = matched[: sep_match.end()] if sep_match else ""
        return f"{prefix} '[REDACTED:{kind}]'"

    if len(matched) <= 8:
        return f"[REDACTED:{kind}]"
    return f"{matched[:4]}{'*' * (len(matched) - 4)}"


def find_secrets(file_path: str, content: str) -> list[dict]:
    """
    Scan file content for hardcoded credentials.

    Returns a list of {path, line, kind, matched_snippet_redacted} — the
    snippet is already redacted, never the raw secret, since this data
    eventually reaches a report the user reads and potentially a vector
    store.
    """
    if not content:
        return []

    findings: list[dict] = []
    lines = content.split("\n")

    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(content):
            line_no = content.count("\n", 0, match.start()) + 1
            findings.append(
                {
                    "path": file_path,
                    "line": line_no,
                    "kind": kind,
                    "matched_snippet_redacted": _redact_match(kind, match.group(0)),
                }
            )

    return findings


def redact_secrets(content: str) -> str:
    """Return content with every detected secret replaced by [REDACTED:<kind>]."""
    if not content:
        return content

    redacted = _PRIVATE_KEY_BLOCK_RE.sub("[REDACTED:private_key_block]", content)
    for kind, pattern in _PATTERNS:
        if kind == "private_key_block":
            continue  # already handled above (whole block, not just the header)
        redacted = pattern.sub(f"[REDACTED:{kind}]", redacted)
    return redacted
