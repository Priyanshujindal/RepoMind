"""
Abstract parser interface. Every language parser (Python, JS, HTML, CSS)
implements this so graph_builder.py can dispatch by extension without
caring which concrete parser it's talking to.
"""
from abc import ABC, abstractmethod

from ..models import ParseResult


class Parser(ABC):
    language_name: str

    @abstractmethod
    async def parse(self, file_path: str, content: bytes) -> ParseResult:
        """
        Parse a single file's bytes into a ParseResult.

        Must never raise. Any failure (syntax error, decode error, unexpected
        tree shape) is caught internally and recorded in
        `ParseResult.errors` — callers rely on always getting a ParseResult
        back so a single malformed file can't crash a batch parse.
        """
        raise NotImplementedError
