"""
Extension → language → Parser instance, lazily constructed and cached.

`get_parser_for_extension` returns None for unsupported extensions AND for
supported-but-uninstallable languages (e.g. a language's tree-sitter
binding isn't installed) — callers treat None as "register as a raw node,
don't deep-parse" rather than crashing.
"""
from .base import Parser

_EXTENSION_TO_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "javascript",
    ".tsx": "javascript",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
}

_parser_cache: dict[str, Parser | None] = {}


def _build_parser(language: str) -> Parser | None:
    try:
        if language == "python":
            from .python_parser import PythonParser
            return PythonParser()
        if language == "javascript":
            from .javascript_parser import JavaScriptParser
            return JavaScriptParser()
        if language == "html":
            from .html_parser import HTMLParser
            return HTMLParser()
        if language == "css":
            from .css_parser import CSSParser
            return CSSParser()
    except ImportError:
        return None
    return None


def is_supported_extension(ext: str) -> bool:
    return ext.lower() in _EXTENSION_TO_LANGUAGE


def get_parser_for_extension(ext: str) -> Parser | None:
    language = _EXTENSION_TO_LANGUAGE.get(ext.lower())
    if language is None:
        return None

    if language not in _parser_cache:
        _parser_cache[language] = _build_parser(language)
    return _parser_cache[language]
