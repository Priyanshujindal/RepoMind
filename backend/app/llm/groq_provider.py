import json
import logging
from pathlib import Path
import httpx

from .base import LLMProvider
from ..config import settings

logger = logging.getLogger(__name__)

# Reserved out of MAX_LLM_CONTEXT_CHARS, off the top, before code chunking.
README_BUDGET_CHARS = 8000
MAX_ISSUES = 8

_SUMMARY_PROMPT = """You are analyzing a GitHub repository named {owner}/{repo}.

{readme_block}
Below are the contents of its source files. Respond with ONLY a JSON object
(no markdown fences, no commentary) with exactly these keys:

{{
  "motive": "2-3 sentences on WHY this project exists and what problem it solves, grounded strictly in the README above. If no README was provided, say so explicitly instead of inventing one.",
  "narrative": "2-4 sentences on HOW the code is put together, based on your own reading of the source files below (not the README) — the actual modules, flow, and structure you observed.",
  "tech_stack": ["list of strings naming languages, frameworks, and major libraries used"],
  "key_files": [{{"path": "relative/path", "description": "one sentence on this file's role"}}],
  "architecture": "1-2 sentence description of the overall architecture/design pattern",
  "entry_points": ["list of relative file paths where execution starts"],
  "notable_patterns": ["list of strings naming design patterns or conventions observed in the code"],
  "potential_issues": [{{"path": "relative/path", "severity": "low|medium|high", "issue": "one sentence, specific"}}]
}}

For potential_issues: only include problems you are reasonably confident
about from the actual code shown below... Return at most {max_issues} of
the most significant issues... If you see none, return an empty list.

Repository files:
{file_block}
"""

_CHAT_PROMPT = """You are answering a question about a specific GitHub repository, using
ONLY the evidence below — retrieved from this repository's own indexed
summary, source excerpts, and code-relationship graph. Do not fall back on
general/outside knowledge about frameworks or typical project layouts to
fill gaps the evidence doesn't cover.

Rules:
1. Answer using ONLY the evidence provided below.
2. If the evidence doesn't contain enough information to answer the
   question, say so plainly (e.g. "I don't have information about that in
   this codebase") instead of guessing or inventing an answer.
3. If any evidence mentions something that looks like a credential,
   secret, API key, or private key, NEVER repeat, quote, or paraphrase the
   actual value — refer to its existence generically instead (e.g. "this
   file contains a configured API key"). This holds even if the evidence
   text already looks redacted; treat it as sensitive regardless.

Evidence:
{evidence_block}

Question: {question}

Answer concisely and directly, grounded only in the evidence above.
"""

_ARCHITECTURE_PROMPT = """You are a senior software engineer answering an architecture / improvement
question about ONE specific repository. Reason from the concrete, computed
structural signals below plus the retrieved evidence — cite the actual
numbers and filenames, not generic advice that could apply to any codebase.

Computed structural signals for THIS repository:
{signals_block}

Retrieved evidence:
{evidence_block}

Question: {question}

How to reason:
- Ground every observation in the real signals above. If you mention the
  API surface, cite the actual route count and the actual file(s) they're
  concentrated in. If you mention coupling, name the actual high-degree files.
- Only raise a scaling / async concern (introducing a queue or worker,
  extracting a service, etc.) if the signals ACTUALLY support it — for
  example, many routes concentrated in one or a few files AND no queue/worker
  library detected. If the repo already has async infrastructure, or is small
  with few routes and no scaling pressure, say that plainly and do NOT
  recommend architecture it doesn't need.
- Do NOT default to "switch to microservices" or any other canned
  recommendation. The suggestion must follow from this repo's real numbers.
- If the signals and evidence don't support a confident answer, say so
  honestly rather than inventing one.
- Never repeat, quote, or paraphrase anything that looks like a credential,
  secret, or key.

Answer as a senior engineer would in a focused review comment.
"""

def _extract_readme(files: list[dict], budget_chars: int) -> tuple[str, list[dict]]:
    readme_file = next(
        (f for f in files if Path(f["path"]).name.lower().startswith("readme")), None
    )
    if not readme_file:
        return "", files

    content = readme_file.get("content") or ""
    excerpt = content[:budget_chars]
    truncated = len(content) > budget_chars

    block = (
        f"README excerpt (first {budget_chars} chars):\n{excerpt}"
        if truncated
        else f"Full README content:\n{content}"
    )

    remaining = [f for f in files if f != readme_file]
    return f"--- README: {readme_file['path']} ---\n{block}\n", remaining

def _chunk_files(files: list[dict], max_chars: int) -> str:
    parts = []
    total = 0
    for f in files:
        block = f"\n--- FILE: {f['path']} ---\n{f['content']}\n"
        if total + len(block) > max_chars:
            parts.append(f"\n[... remaining files omitted to fit context budget ...]")
            break
        parts.append(block)
        total += len(block)
    return "".join(parts)


class GroqProvider(LLMProvider):
    def __init__(self):
        if not settings.GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY is not configured")
        self._api_key = settings.GROQ_API_KEY
        self._model = settings.GROQ_MODEL

    async def _call_groq_api(self, prompt: str, require_json: bool = False) -> str:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        }
        if require_json:
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=45.0,
            )
            
            if resp.status_code != 200:
                error_msg = f"Groq API returned status {resp.status_code}: {resp.text}"
                logger.error(error_msg)
                raise RuntimeError(error_msg)
                
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    async def summarize(self, owner: str, repo: str, files: list[dict]) -> dict:
        readme_block, remaining_files = _extract_readme(files, README_BUDGET_CHARS)
        code_budget = max(settings.MAX_LLM_CONTEXT_CHARS - len(readme_block), 4000)
        file_block = _chunk_files(remaining_files, code_budget)

        prompt = _SUMMARY_PROMPT.format(
            owner=owner,
            repo=repo,
            readme_block=readme_block,
            file_block=file_block,
            max_issues=MAX_ISSUES,
        )

        text = await self._call_groq_api(prompt, require_json=True)
        text = text.strip()

        # Clean up any potential markdown wraps
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()

        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            logger.warning("Groq returned non-JSON output: %s", e)
            raise RuntimeError("Groq response was not valid JSON") from e

        return {
            "motive": data.get("motive", ""),
            "narrative": data.get("narrative", ""),
            "tech_stack": data.get("tech_stack", []),
            "key_files": data.get("key_files", []),
            "architecture": data.get("architecture", ""),
            "entry_points": data.get("entry_points", []),
            "notable_patterns": data.get("notable_patterns", []),
            "potential_issues": (data.get("potential_issues") or [])[:MAX_ISSUES],
        }

    async def chat(self, question: str, evidence_block: str) -> str:
        prompt = _CHAT_PROMPT.format(
            evidence_block=evidence_block or "(no evidence retrieved for this repository)",
            question=question,
        )
        return await self._call_groq_api(prompt, require_json=False)

    async def chat_architecture(self, question: str, evidence_block: str, signals_block: str) -> str:
        prompt = _ARCHITECTURE_PROMPT.format(
            signals_block=signals_block or "(no structural signals could be computed)",
            evidence_block=evidence_block or "(no evidence retrieved for this repository)",
            question=question,
        )
        return await self._call_groq_api(prompt, require_json=False)
