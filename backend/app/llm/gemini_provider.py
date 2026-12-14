"""
Gemini implementation of LLMProvider.

This is the ONLY file in the backend that should `import google.generativeai`.
Keeping that import contained here — instead of in summarizer_service.py or
a router — is what makes the later swap to Claude Haiku 4.5 a matter of
adding `claude_provider.py` and flipping `LLM_PROVIDER=claude` in `.env`,
rather than hunting down every place Gemini is referenced.

Known limitation (flagged, not hidden): this sends raw file content to the
model, just chunked to fit the context window. That's a deliberate,
temporary trade-off — the project's actual RAG design routes everything
through graph-derived evidence sentences instead of raw code, but that
graph pipeline doesn't exist yet. Once `traversal.py`/`vector_store.py`
are built, this provider (or its Claude replacement) should be called
with an evidence block, not `_chunk_files` output.
"""
import json
import logging

import google.generativeai as genai

from .base import LLMProvider
from ..config import settings

logger = logging.getLogger(__name__)

if settings.GEMINI_API_KEY:
    genai.configure(api_key=settings.GEMINI_API_KEY)

# Reserved out of MAX_LLM_CONTEXT_CHARS, off the top, before code chunking.
README_BUDGET_CHARS = 8000

# Hard cap on returned issues — bounds output tokens regardless of what the model finds.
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
    readme_file = None
    remaining = []
    for f in files:
        name = f["path"].rsplit("/", 1)[-1].lower()
        if readme_file is None and name.startswith("readme"):
            readme_file = f
        else:
            remaining.append(f)

    if readme_file is None:
        return "(No README found in this repository.)\n", files

    content = readme_file["content"]
    if len(content) > budget_chars:
        content = content[:budget_chars] + "\n[... README truncated to fit budget ...]"

    return f"--- README ({readme_file['path']}) ---\n{content}\n", remaining


def _chunk_files(files: list[dict], max_chars: int) -> str:
    """
    Concatenate file contents up to a character budget for a single call.

    For repos too large to fit in one chunk, this currently just truncates
    at the budget rather than doing a proper map-reduce across chunks —
    acceptable for the current "repos under 100 files" scope target, but
    worth revisiting (multi-call synthesis) if larger repos become a
    requirement.
    """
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


def _extract_gemini_text(response) -> str:
    """Safely extract text from single- or multi-part Gemini responses."""
    parts_text: list[str] = []
    candidates = getattr(response, "candidates", None) or []
    if candidates:
        content = getattr(candidates[0], "content", None)
        for part in (getattr(content, "parts", None) or []):
            if getattr(part, "thought", False):
                continue
            txt = getattr(part, "text", None)
            if txt:
                parts_text.append(txt)
    if parts_text:
        return "\n".join(parts_text).strip()
    try:
        return (response.text or "").strip()
    except Exception:
        return ""


class GeminiProvider(LLMProvider):
    def __init__(self):
        if not settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not configured")
        self._model = genai.GenerativeModel(settings.GEMINI_MODEL)
        chat_model_name = settings.GEMINI_CHAT_MODEL or settings.GEMINI_MODEL
        self._chat_model = genai.GenerativeModel(chat_model_name)

    async def summarize(self, owner: str, repo: str, files: list[dict]) -> dict:
        # Reserve part of the context window for the README
        readme_block, remaining_files = _extract_readme(
            files,
            README_BUDGET_CHARS,
        )

        # Use the remaining budget for source code
        code_budget = max(
            settings.MAX_LLM_CONTEXT_CHARS - len(readme_block),
            4000,
        )

        file_block = _chunk_files(
            remaining_files,
            code_budget,
        )

        prompt = _SUMMARY_PROMPT.format(
            owner=owner,
            repo=repo,
            readme_block=readme_block,
            file_block=file_block,
            max_issues=MAX_ISSUES,
        )

        response = await self._model.generate_content_async(prompt)
        text = _extract_gemini_text(response)

        # Strip markdown code fences if Gemini added them
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()

        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            logger.warning("Gemini returned non-JSON output: %s", e)
            raise RuntimeError("Gemini response was not valid JSON") from e

        return {
            "motive": data.get("motive", ""),
            "narrative": data.get("narrative", ""),
            "tech_stack": data.get("tech_stack", []),
            "key_files": data.get("key_files", []),
            "architecture": data.get("architecture", ""),
            "entry_points": data.get("entry_points", []),
            "notable_patterns": data.get("notable_patterns", []),

            # NEW
            "potential_issues": (
                data.get("potential_issues") or []
            )[:MAX_ISSUES],
        }

    async def chat(self, question: str, evidence_block: str) -> str:
        prompt = _CHAT_PROMPT.format(
            evidence_block=evidence_block or "(no evidence retrieved for this repository)",
            question=question,
        )
        response = await self._chat_model.generate_content_async(
            prompt,
            generation_config={"max_output_tokens": 1024, "temperature": 0.2},
        )
        return _extract_gemini_text(response)

    async def chat_architecture(self, question: str, evidence_block: str, signals_block: str) -> str:
        prompt = _ARCHITECTURE_PROMPT.format(
            signals_block=signals_block or "(no structural signals could be computed)",
            evidence_block=evidence_block or "(no evidence retrieved for this repository)",
            question=question,
        )
        response = await self._chat_model.generate_content_async(
            prompt,
            generation_config={"max_output_tokens": 1024, "temperature": 0.2},
        )
        return _extract_gemini_text(response)
