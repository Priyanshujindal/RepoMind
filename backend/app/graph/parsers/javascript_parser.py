"""
JavaScript/JSX parser (also used loosely for TS/TSX via the same grammar —
tree-sitter-javascript doesn't understand TS-only syntax like type
annotations, but it degrades gracefully enough for structure extraction).
"""
import logging

from tree_sitter import Node, Parser as TSParser

from ..models import ApiCall, CallEdge, ClassDef, FunctionDef, ImportEdge, ParseResult, WebRelation
from .base import Parser
from .ts_utils import build_ts_parser, find_all, node_text

logger = logging.getLogger(__name__)

_ts_parser: TSParser | None = None

DOM_QUERY_METHODS = {"querySelector", "querySelectorAll", "getElementById", "getElementsByClassName"}
_SCOPE_TYPES = {"function_declaration", "function_expression", "arrow_function", "method_definition"}

# HTTP call sites we recognize as API calls. `fetch(url, ...)` has no method
# in the callee (it's in the options object we don't parse), so method stays "".
# `axios.get(url)` / `axios.post(url)` etc. carry the method in the callee.
_AXIOS_METHODS = {"get", "post", "put", "patch", "delete", "request"}


def _get_ts_parser() -> TSParser:
    global _ts_parser
    if _ts_parser is None:
        import tree_sitter_javascript as tsjs
        _ts_parser = build_ts_parser(tsjs.language(), "javascript")
    return _ts_parser


def _strip_quotes(text: str) -> str:
    if len(text) >= 2 and text[0] in "\"'`" and text[-1] == text[0]:
        return text[1:-1]
    return text


def _is_const_or_let(declarator: Node) -> bool:
    parent = declarator.parent
    if parent is None or parent.type not in ("lexical_declaration", "variable_declaration"):
        return False
    keyword = parent.children[0]
    return keyword.type in ("const", "let")


def _first_string_arg(call_node: Node, source: bytes) -> str | None:
    arguments = call_node.child_by_field_name("arguments")
    if arguments is None:
        return None
    for child in arguments.children:
        if child.type == "string":
            return _strip_quotes(node_text(child, source))
    return None


def _collect_string_consts(root: Node, source: bytes) -> dict[str, str]:
    """
    Map `const NAME = "literal"` declarations to their string value, so a
    call site like fetch(`${API_BASE}/graph/...`) can resolve the API_BASE
    prefix instead of dropping it as an opaque interpolation. Only plain
    string literals are resolved — anything computed stays a "{}" placeholder.
    """
    consts: dict[str, str] = {}
    for node in find_all(root, "variable_declarator"):
        if not _is_const_or_let(node):
            continue
        name_node = node.child_by_field_name("name")
        value_node = node.child_by_field_name("value")
        if name_node is None or value_node is None:
            continue
        if value_node.type == "string":
            consts[node_text(name_node, source)] = _strip_quotes(node_text(value_node, source))
    return consts


def _template_to_path(node: Node, source: bytes, consts: dict[str, str]) -> str:
    """
    Reconstruct a template-literal URL into a normalized path.

    Interpolations that resolve to a known string const are substituted;
    every other `${...}` (path params like ${jobId}, function calls, etc.)
    collapses to a "{}" placeholder so it can line up positionally with a
    backend route param like {job_id}.
    """
    parts: list[str] = []
    for child in node.children:
        if child.type == "`":
            continue
        if child.type == "template_substitution":
            expr = next((c for c in child.children if c.type not in ("${", "}")), None)
            if expr is not None and expr.type == "identifier":
                name = node_text(expr, source)
                if name in consts:
                    parts.append(consts[name])
                    continue
            parts.append("{}")
        else:
            parts.append(node_text(child, source))
    return "".join(parts)


def _normalize_call_path(raw: str) -> str | None:
    """Strip query/hash, collapse duplicate slashes, drop trailing slash. None if not path-like."""
    path = raw.split("?")[0].split("#")[0].strip()
    while "//" in path:
        path = path.replace("//", "/")
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path if ("/" in path and path) else None


def _url_arg_to_path(call_node: Node, source: bytes, consts: dict[str, str]) -> str | None:
    """First string / template-string argument of a fetch/axios call, normalized to a path."""
    arguments = call_node.child_by_field_name("arguments")
    if arguments is None:
        return None
    for child in arguments.children:
        if child.type == "string":
            return _normalize_call_path(_strip_quotes(node_text(child, source)))
        if child.type == "template_string":
            return _normalize_call_path(_template_to_path(child, source, consts))
    return None


def _enclosing_function_name(node: Node, source: bytes) -> str:
    current = node.parent
    while current is not None:
        if current.type in _SCOPE_TYPES:
            name_node = current.child_by_field_name("name")
            if name_node is not None:
                return node_text(name_node, source)
            # anonymous function/arrow assigned to a variable — use the binding name
            if current.parent is not None and current.parent.type == "variable_declarator":
                var_name = current.parent.child_by_field_name("name")
                if var_name is not None:
                    return node_text(var_name, source)
            return "<anonymous>"
        current = current.parent
    return "<module>"


class JavaScriptParser(Parser):
    language_name = "javascript"

    async def parse(self, file_path: str, content: bytes) -> ParseResult:
        result = ParseResult(file=file_path, language=self.language_name)
        try:
            tree = _get_ts_parser().parse(content)
            root = tree.root_node
            if root.has_error:
                result.errors.append("Syntax error in JavaScript/JSX file — partial results only")

            self._collect_definitions(root, content, file_path, result)
            self._collect_imports(root, content, file_path, result)
            self._collect_calls_and_dom(root, content, file_path, result)
            self._collect_jsx(root, content, file_path, result)
            self._collect_api_calls(root, content, file_path, result)
        except Exception as exc:
            logger.warning("Failed to parse %s: %s", file_path, exc)
            result.errors.append(f"{type(exc).__name__}: {exc}")
        return result

    def _collect_definitions(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for node in find_all(root, "function_declaration"):
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                result.functions.append(FunctionDef(name=node_text(name_node, source), file=file_path, line=node.start_point[0] + 1))

        for node in find_all(root, "class_declaration"):
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                result.classes.append(ClassDef(name=node_text(name_node, source), file=file_path, line=node.start_point[0] + 1))

        for node in find_all(root, "variable_declarator"):
            value_node = node.child_by_field_name("value")
            if value_node is None or value_node.type != "arrow_function":
                continue
            if not _is_const_or_let(node):
                continue
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                result.functions.append(FunctionDef(name=node_text(name_node, source), file=file_path, line=node.start_point[0] + 1))

    def _collect_imports(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for node in find_all(root, "import_statement"):
            source_node = node.child_by_field_name("source")
            if source_node is not None:
                imported_name = _strip_quotes(node_text(source_node, source))
                result.imports.append(ImportEdge(source_file=file_path, imported_name=imported_name))

        for node in find_all(root, "call_expression"):
            function_node = node.child_by_field_name("function")
            if function_node is not None and function_node.type == "identifier" and node_text(function_node, source) == "require":
                module_name = _first_string_arg(node, source)
                if module_name is not None:
                    result.imports.append(ImportEdge(source_file=file_path, imported_name=module_name))

    def _collect_calls_and_dom(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for node in find_all(root, "call_expression"):
            function_node = node.child_by_field_name("function")
            if function_node is None:
                continue

            if function_node.type == "identifier":
                callee_name = node_text(function_node, source)
                if callee_name == "require":
                    continue
            elif function_node.type == "member_expression":
                property_node = function_node.child_by_field_name("property")
                if property_node is None:
                    continue
                callee_name = node_text(property_node, source)
                if callee_name in DOM_QUERY_METHODS:
                    selector = _first_string_arg(node, source)
                    if selector is not None:
                        # getElementById/getElementsByClassName take a bare name, not a CSS
                        # selector — normalize to "#name"/".name" so graph_builder's MANIPULATES
                        # matching can uniformly strip a leading "." or "#" to find the kind.
                        if callee_name == "getElementById":
                            selector = f"#{selector}"
                        elif callee_name == "getElementsByClassName":
                            selector = f".{selector}"
                        result.web_relations.append(WebRelation(kind="dom_selector", value=selector, file=file_path))
            else:
                continue

            caller_name = _enclosing_function_name(node, source)
            result.calls.append(CallEdge(caller=caller_name, callee=callee_name, file=file_path))

    def _collect_api_calls(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        consts = _collect_string_consts(root, source)
        for node in find_all(root, "call_expression"):
            function_node = node.child_by_field_name("function")
            if function_node is None:
                continue

            method = ""
            is_http_call = False

            if function_node.type == "identifier":
                if node_text(function_node, source) == "fetch":
                    is_http_call = True
            elif function_node.type == "member_expression":
                object_node = function_node.child_by_field_name("object")
                property_node = function_node.child_by_field_name("property")
                if object_node is not None and property_node is not None:
                    if node_text(object_node, source) == "axios" and node_text(property_node, source) in _AXIOS_METHODS:
                        is_http_call = True
                        method = node_text(property_node, source)

            if not is_http_call:
                continue

            path = _url_arg_to_path(node, source, consts)
            if path is not None:
                result.api_calls.append(ApiCall(file=file_path, path=path, method=method))

    def _collect_jsx(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for node_type in ("jsx_opening_element", "jsx_self_closing_element"):
            for node in find_all(root, node_type):
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                tag_name = node_text(name_node, source)
                if tag_name and tag_name[0].isupper():
                    result.web_relations.append(WebRelation(kind="jsx_component_used", value=tag_name, file=file_path))
