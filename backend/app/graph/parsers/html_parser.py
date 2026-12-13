"""HTML parser built on tree-sitter-html."""
import logging

from tree_sitter import Node, Parser as TSParser

from ..models import CallEdge, ImportEdge, ParseResult, WebRelation
from .base import Parser
from .ts_utils import build_ts_parser, child_of_type, find_all, node_text

logger = logging.getLogger(__name__)

_ts_parser: TSParser | None = None

_TAG_NODE_TYPES = ("start_tag", "self_closing_tag")


def _get_ts_parser() -> TSParser:
    global _ts_parser
    if _ts_parser is None:
        import tree_sitter_html as tshtml
        _ts_parser = build_ts_parser(tshtml.language(), "html")
    return _ts_parser


def _attribute_value(attribute_node: Node, source: bytes) -> str | None:
    quoted = child_of_type(attribute_node, "quoted_attribute_value")
    if quoted is not None:
        value_node = child_of_type(quoted, "attribute_value")
        return node_text(value_node, source) if value_node is not None else ""
    value_node = child_of_type(attribute_node, "attribute_value")
    if value_node is not None:
        return node_text(value_node, source)
    return None


def _tag_attributes(tag_node: Node, source: bytes) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for attribute_node in tag_node.children:
        if attribute_node.type != "attribute":
            continue
        name_node = child_of_type(attribute_node, "attribute_name")
        if name_node is None:
            continue
        value = _attribute_value(attribute_node, source)
        attrs[node_text(name_node, source).lower()] = value or ""
    return attrs


def _inline_handler_callee(value: str) -> str | None:
    first_statement = value.split(";")[0].strip()
    if not first_statement:
        return None
    if "(" in first_statement:
        return first_statement.split("(")[0].strip() or None
    return first_statement


class HTMLParser(Parser):
    language_name = "html"

    async def parse(self, file_path: str, content: bytes) -> ParseResult:
        result = ParseResult(file=file_path, language=self.language_name)
        try:
            tree = _get_ts_parser().parse(content)
            root = tree.root_node
            if root.has_error:
                result.errors.append("Syntax error in HTML file — partial results only")

            self._collect_tags(root, content, file_path, result)
            self._collect_inline_blocks(root, content, file_path, result)
        except Exception as exc:
            logger.warning("Failed to parse %s: %s", file_path, exc)
            result.errors.append(f"{type(exc).__name__}: {exc}")
        return result

    def _collect_tags(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for tag_type in _TAG_NODE_TYPES:
            for tag_node in find_all(root, tag_type):
                tag_name_node = child_of_type(tag_node, "tag_name")
                if tag_name_node is None:
                    continue
                tag_name = node_text(tag_name_node, source).lower()
                attrs = _tag_attributes(tag_node, source)

                if tag_name == "link" and attrs.get("rel") == "stylesheet" and attrs.get("href"):
                    href = attrs["href"]
                    result.imports.append(ImportEdge(source_file=file_path, imported_name=href))
                    result.web_relations.append(WebRelation(kind="links_css", value=href, file=file_path))

                if tag_name == "script" and attrs.get("src"):
                    src = attrs["src"]
                    result.imports.append(ImportEdge(source_file=file_path, imported_name=src))
                    result.web_relations.append(WebRelation(kind="includes_js", value=src, file=file_path))

                if attrs.get("class"):
                    for class_name in attrs["class"].split():
                        result.web_relations.append(WebRelation(kind="classes_used", value=class_name, file=file_path))

                if attrs.get("id"):
                    result.web_relations.append(WebRelation(kind="ids_used", value=attrs["id"], file=file_path))

                for attr_name, attr_value in attrs.items():
                    if not attr_name.startswith("on") or len(attr_name) <= 2 or not attr_value:
                        continue
                    callee = _inline_handler_callee(attr_value)
                    if callee:
                        result.calls.append(CallEdge(caller="<inline>", callee=callee, file=file_path))

    def _collect_inline_blocks(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for node in find_all(root, "script_element"):
            start_tag = child_of_type(node, "start_tag")
            if start_tag is not None and _tag_attributes(start_tag, source).get("src"):
                continue
            raw_text = child_of_type(node, "raw_text")
            if raw_text is not None and node_text(raw_text, source).strip():
                result.web_relations.append(WebRelation(kind="inline_script_block", value=node_text(raw_text, source), file=file_path))

        for node in find_all(root, "style_element"):
            raw_text = child_of_type(node, "raw_text")
            if raw_text is not None and node_text(raw_text, source).strip():
                result.web_relations.append(WebRelation(kind="inline_style_block", value=node_text(raw_text, source), file=file_path))
