"""
CSS parser built on tree-sitter-css.

Deliberately simple: no cascade/specificity engine, just selector text
extraction (class/id names targeted by rules).
"""
import logging

from tree_sitter import Node, Parser as TSParser

from ..models import ParseResult, WebRelation
from .base import Parser
from .ts_utils import build_ts_parser, child_of_type, find_all, node_text

logger = logging.getLogger(__name__)

_ts_parser: TSParser | None = None


def _get_ts_parser() -> TSParser:
    global _ts_parser
    if _ts_parser is None:
        import tree_sitter_css as tscss
        _ts_parser = build_ts_parser(tscss.language(), "css")
    return _ts_parser


class CSSParser(Parser):
    language_name = "css"

    async def parse(self, file_path: str, content: bytes) -> ParseResult:
        result = ParseResult(file=file_path, language=self.language_name)
        try:
            tree = _get_ts_parser().parse(content)
            root = tree.root_node
            if root.has_error:
                result.errors.append("Syntax error in CSS file — partial results only")

            self._collect_selectors(root, content, file_path, result)
        except Exception as exc:
            logger.warning("Failed to parse %s: %s", file_path, exc)
            result.errors.append(f"{type(exc).__name__}: {exc}")
        return result

    def _collect_selectors(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for node in find_all(root, "class_selector"):
            name_node = child_of_type(node, "class_name")
            if name_node is not None:
                result.web_relations.append(WebRelation(kind="classes_targeted", value=node_text(name_node, source), file=file_path))

        for node in find_all(root, "id_selector"):
            name_node = child_of_type(node, "id_name")
            if name_node is not None:
                result.web_relations.append(WebRelation(kind="ids_targeted", value=node_text(name_node, source), file=file_path))
