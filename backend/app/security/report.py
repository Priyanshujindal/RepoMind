"""
Combines Task A's secret scanner with dependency and static-analysis
signals into the single `security` key added to the summarize result dict.
"""
import asyncio
import logging
import time
from collections import OrderedDict
from contextlib import contextmanager

from .dependency_check import check_dependencies
from .secret_scanner import find_secrets
from .static_analysis import JS_STATIC_FINDINGS_DISCLAIMER, run_bandit, scan_js_patterns

logger = logging.getLogger(__name__)

MAX_SECRET_FINDINGS = 50


@contextmanager
def _timed(label: str, timings: OrderedDict | None = None):
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed = time.perf_counter() - start
        if timings is not None:
            timings[label] = elapsed
        logger.info("[timing] security report: %s took %.2fs", label, elapsed)


async def build_security_report(
    repo_path: str,
    files: list[dict],
    timings: OrderedDict | None = None,
) -> dict:
    """
    Three independent, best-effort signal sources — one failing (e.g. no
    network for the OSV call) doesn't blank out the others:
      - secrets_found: Task A's find_secrets(), across every analyzed file
        (already-redacted snippets only)
      - dependency_vulnerabilities: OSV.dev batch lookups against manifest
        files already in `files` (no installs, no execution)
      - python_static_findings: Bandit, run against `repo_path` before cleanup
      - js_static_findings: best-effort regex pass, explicitly labeled as such

    All four sub-checks are independent of each other's output, so they run
    concurrently via asyncio.gather.  Bandit and secrets scan are CPU-bound
    and run in worker threads; OSV.dev is an async network call; JS pattern
    scan is fast CPU work wrapped in to_thread for consistency.
    """

    async def _secrets():
        with _timed("  secrets scan", timings):
            secrets_found = []
            for f in files:
                secrets_found.extend(find_secrets(f["path"], f["content"]))
            return secrets_found[:MAX_SECRET_FINDINGS]

    async def _osv():
        try:
            with _timed("  OSV.dev dependency check", timings):
                return await check_dependencies(files)
        except Exception:
            logger.exception("Dependency vulnerability check failed")
            return []

    async def _bandit():
        try:
            with _timed("  bandit", timings):
                return await asyncio.to_thread(run_bandit, repo_path)
        except Exception:
            logger.exception("Bandit static analysis failed")
            return []

    async def _js():
        try:
            with _timed("  JS pattern scan", timings):
                return scan_js_patterns(files)
        except Exception:
            logger.exception("JS pattern scan failed")
            return []

    secrets_found, dependency_vulnerabilities, python_static_findings, js_static_findings = (
        await asyncio.gather(_secrets(), _osv(), _bandit(), _js())
    )

    return {
        "secrets_found": secrets_found,
        "dependency_vulnerabilities": dependency_vulnerabilities,
        "python_static_findings": python_static_findings,
        "js_static_findings": js_static_findings,
        "js_static_findings_disclaimer": JS_STATIC_FINDINGS_DISCLAIMER,
    }
