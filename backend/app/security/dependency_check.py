"""
Dependency vulnerability lookups via OSV.dev — no installs, no subprocess
execution against the analyzed (untrusted) repo. Deliberately chosen over
`pip-audit`/`npm audit` run as subprocesses, which would mean executing
package-manager tooling in the context of a repo we don't control. This
only ever does HTTP lookups against version strings already sitting in
manifest file content the ingestion layer already walked.
"""
import json
import logging
import re

import httpx

logger = logging.getLogger(__name__)

OSV_BATCH_URL = "https://api.osv.dev/v1/querybatch"
OSV_VULN_URL = "https://api.osv.dev/v1/vulns/{id}"

# Bounds on outbound requests — a repo with an unusually large manifest (or
# one deliberately crafted to be huge) shouldn't turn one summarize job into
# hundreds of HTTP calls.
MAX_PACKAGES = 200
MAX_DETAIL_LOOKUPS = 30


def _parse_requirements_txt(content: str) -> list[tuple[str, str]]:
    """Only exact pins (`name==1.2.3`) are checkable — OSV needs a concrete version, not a range."""
    deps = []
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        match = re.match(r"^([A-Za-z0-9_.\-]+)\s*==\s*([A-Za-z0-9_.\-]+)", line)
        if match:
            deps.append((match.group(1), match.group(2)))
    return deps


def _parse_pyproject_toml(content: str) -> list[tuple[str, str]]:
    """Best-effort: PEP 621 array deps (`"name==1.2.3"`) and Poetry-style exact pins (`name = "1.2.3"`)."""
    deps = []
    for match in re.finditer(r'"([A-Za-z0-9_.\-]+)\s*==\s*([A-Za-z0-9_.\-]+)"', content):
        deps.append((match.group(1), match.group(2)))
    for match in re.finditer(r'^\s*([A-Za-z0-9_.\-]+)\s*=\s*"(\d[A-Za-z0-9_.\-]*)"\s*$', content, re.MULTILINE):
        deps.append((match.group(1), match.group(2)))
    return deps


def _parse_package_json(content: str) -> list[tuple[str, str]]:
    """
    Strips range prefixes (^, ~, >=) and uses the base version as a
    best-effort stand-in for "whatever actually got installed" — package.json
    declares a range, not the resolved version (that's package-lock.json,
    which isn't guaranteed to be present or walked here).
    """
    deps = []
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return deps

    for section in ("dependencies", "devDependencies"):
        for name, version_spec in (data.get(section) or {}).items():
            version = re.sub(r"^[\^~>=<\s]+", "", str(version_spec)).strip()
            if version and re.match(r"^\d", version):
                deps.append((name, version))
    return deps


def _collect_dependencies(files: list[dict]) -> list[tuple[str, str, str]]:
    """Returns deduped (name, version, ecosystem) tuples from every manifest file found."""
    seen: set[tuple[str, str, str]] = set()
    deps: list[tuple[str, str, str]] = []

    def _add(name: str, version: str, ecosystem: str) -> None:
        key = (name.lower(), version, ecosystem)
        if key in seen:
            return
        seen.add(key)
        deps.append((name, version, ecosystem))

    for f in files:
        name = f["path"].rsplit("/", 1)[-1].lower()
        if name == "requirements.txt":
            for pkg, version in _parse_requirements_txt(f["content"]):
                _add(pkg, version, "PyPI")
        elif name == "pyproject.toml":
            for pkg, version in _parse_pyproject_toml(f["content"]):
                _add(pkg, version, "PyPI")
        elif name == "package.json":
            for pkg, version in _parse_package_json(f["content"]):
                _add(pkg, version, "npm")

    return deps[:MAX_PACKAGES]


async def _fetch_vuln_details(vuln_id: str, client: httpx.AsyncClient) -> dict:
    try:
        resp = await client.get(OSV_VULN_URL.format(id=vuln_id), timeout=10)
        if resp.status_code != 200:
            return {"id": vuln_id, "summary": "", "severity": None}
        data = resp.json()
        severity_list = data.get("severity") or []
        return {
            "id": data.get("id", vuln_id),
            "summary": data.get("summary") or (data.get("details") or "")[:200],
            "severity": severity_list[0].get("score") if severity_list else None,
        }
    except Exception:
        logger.warning("Failed to fetch OSV vuln details for %s", vuln_id)
        return {"id": vuln_id, "summary": "", "severity": None}


async def check_dependencies(files: list[dict]) -> list[dict]:
    """
    Parse Python/JS manifests already present in `files`, batch-query
    OSV.dev for known vulnerabilities, and return one entry per vulnerable
    package: {package, version, ecosystem, vulnerabilities: [{id, summary, severity}]}.

    Best-effort by design — a failed OSV call (network, non-200) returns an
    empty list rather than raising, so it never fails the summarize job.
    """
    deps = _collect_dependencies(files)
    if not deps:
        return []

    queries = [{"package": {"name": name, "ecosystem": eco}, "version": version} for name, version, eco in deps]

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(OSV_BATCH_URL, json={"queries": queries}, timeout=20)
            resp.raise_for_status()
            batch_result = resp.json()
    except Exception:
        logger.exception("OSV.dev batch query failed")
        return []

    results = batch_result.get("results", [])
    findings = []
    detail_lookups = 0

    async with httpx.AsyncClient() as client:
        for (name, version, eco), result in zip(deps, results):
            vulns = (result or {}).get("vulns") or []
            if not vulns:
                continue

            vuln_details = []
            for v in vulns:
                vuln_id = v.get("id")
                if not vuln_id:
                    continue
                if detail_lookups < MAX_DETAIL_LOOKUPS:
                    vuln_details.append(await _fetch_vuln_details(vuln_id, client))
                    detail_lookups += 1
                else:
                    vuln_details.append({"id": vuln_id, "summary": "", "severity": None})

            findings.append(
                {
                    "package": name,
                    "version": version,
                    "ecosystem": eco,
                    "vulnerabilities": vuln_details,
                }
            )

    return findings
