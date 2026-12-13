"""
Abstract LLM provider interface.

Every LLM-backed feature (summary now; chat and code review later) should
call through a `LLMProvider`, never import `google.generativeai` or an
Anthropic SDK directly in a router or service module. That's the whole
point of this file: swapping Gemini for Claude Haiku 4.5 later means
writing one new class here and flipping `LLM_PROVIDER` in `.env` —
nothing in `summarizer_service.py`, `routers/`, or the future chat/review
services should need to change.

Keep the interface narrow. Add methods here only when a real caller needs
them (e.g. a `chat()` method once the chat endpoint is built).
"""

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    @abstractmethod
    async def summarize(self, owner: str, repo: str, files: list[dict]) -> dict:
        """
        Produce a repo summary.

        Args:
            owner, repo: parsed from the GitHub URL, for prompt context only.
            files: list of { path, content, size } — already filtered/walked
                   by the ingestion layer.

        Returns:
            dict with at least:
                motive (str) — why the project exists, grounded in the README,
                narrative (str) — how the code is put together, grounded in
                    the source files, kept distinct from motive rather than
                    merged into one blob,
                tech_stack (list[str]),
                key_files (list[dict]),
                architecture (str),
                entry_points (list[str]),
                notable_patterns (list[str]),
                potential_issues (list[dict] with
                    path/severity/issue — best-effort, bounded length;
                    empty list is valid and expected for a clean small repo).

        Implementations should raise on hard failures (bad API key, network
        error) — the caller (summarizer_service.py) decides whether to fall
        back to the rule-based summary, not the provider itself.
        """
        raise NotImplementedError

    @abstractmethod
    async def chat(self, question: str, evidence_block: str) -> str:
        """
        Answer a question about a repo using ONLY the given evidence block
        (assembled by the caller from vector search + graph traversal
        results — never raw, un-redacted file content).

        Implementations must instruct the model to:
          - answer only from the evidence block, not general/outside
            knowledge, and say so honestly if the evidence doesn't cover
            the question instead of guessing,
          - never repeat, quote, or paraphrase anything that looks like a
            credential/secret/key in the evidence — refer to its existence
            generically instead. This is a second layer of defense on top
            of the storage-level redaction already applied before evidence
            ever reached the vector store or graph.

        Returns the raw answer text (no JSON wrapping needed, unlike
        summarize()).
        """
        raise NotImplementedError

    @abstractmethod
    async def chat_architecture(self, question: str, evidence_block: str, signals_block: str) -> str:
        """
        Answer an architecture/improvement question, reasoning like a senior
        engineer from CONCRETE, pre-computed structural signals about this
        specific repo (route counts and where they're concentrated, whether a
        queue/worker library is present, which files are most coupled) — not
        generic advice a context-free LLM call would give.

        `signals_block` carries the real numbers; `evidence_block` is the same
        retrieved evidence used by chat(). Implementations must:
          - ground observations in the actual numbers/filenames given, not
            generic phrasing that could apply to any repo,
          - only raise scaling/async concerns the signals actually support,
            and NOT default to a canned "switch to microservices" answer — a
            small repo with few routes and no scaling pressure should be told
            it's appropriately simple,
          - follow the same secret-non-repetition rule as chat().
        """
        raise NotImplementedError