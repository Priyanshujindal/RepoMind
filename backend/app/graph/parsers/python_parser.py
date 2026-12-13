"""Python parser built on tree-sitter-python."""
import logging

from tree_sitter import Node, Parser as TSParser

from ..models import ApiRoute, CallEdge, ClassDef, FunctionDef, ImportEdge, ParseResult
from .base import Parser
from .ts_utils import build_ts_parser, find_all, node_text

logger = logging.getLogger(__name__)

_ts_parser: TSParser | None = None

# FastAPI route decorator methods, e.g. @router.get("/x") / @app.post("/y").
_ROUTE_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}

# Flask's actual default when a classic @app.route(...) omits `methods=`.
_FLASK_DEFAULT_METHODS = ["get"]


def _strip_py_string(string_node: Node, source: bytes) -> str:
    """Text of a Python string literal without its quotes (handles f/r/b prefixes via string_content)."""
    for child in string_node.children:
        if child.type == "string_content":
            return node_text(child, source)
    return node_text(string_node, source).strip("\"'")


def _normalize_route_path(prefix: str, path: str) -> str:
    combined = (prefix or "") + (path or "")
    while "//" in combined:
        combined = combined.replace("//", "/")
    if len(combined) > 1 and combined.endswith("/"):
        combined = combined[:-1]
    return combined


def _find_router_prefix(root: Node, source: bytes) -> str:
    """Extract `prefix=...` from an `APIRouter(prefix="/graph")` call, if present."""
    for node in find_all(root, "call"):
        function_node = node.child_by_field_name("function")
        if function_node is None or function_node.type != "identifier":
            continue
        if node_text(function_node, source) != "APIRouter":
            continue
        arguments = node.child_by_field_name("arguments")
        if arguments is None:
            continue
        for arg in arguments.children:
            if arg.type != "keyword_argument":
                continue
            name_node = arg.child_by_field_name("name")
            value_node = arg.child_by_field_name("value")
            if name_node is not None and value_node is not None:
                if node_text(name_node, source) == "prefix" and value_node.type == "string":
                    return _strip_py_string(value_node, source)
    return ""


def _extract_methods_list(arguments: Node, source: bytes) -> list[str] | None:
    """Read `methods=["GET", "POST"]` from a classic Flask `@app.route(...)` call's keyword arguments."""
    for arg in arguments.children:
        if arg.type != "keyword_argument":
            continue
        name_node = arg.child_by_field_name("name")
        value_node = arg.child_by_field_name("value")
        if name_node is None or value_node is None:
            continue
        if node_text(name_node, source) != "methods" or value_node.type != "list":
            continue

        methods = [
            _strip_py_string(item, source).lower()
            for item in value_node.children
            if item.type == "string"
        ]
        return methods or None
    return None


def _get_ts_parser() -> TSParser:
    global _ts_parser
    if _ts_parser is None:
        import tree_sitter_python as tspy
        _ts_parser = build_ts_parser(tspy.language(), "python")
    return _ts_parser


def _dotted_name_text(name_node: Node, source: bytes) -> str:
    if name_node.type == "aliased_import":
        actual = name_node.child_by_field_name("name")
        if actual is not None:
            name_node = actual
    return node_text(name_node, source)


def _enclosing_function_name(node: Node, source: bytes) -> str:
    current = node.parent
    while current is not None:
        if current.type == "function_definition":
            name_node = current.child_by_field_name("name")
            return node_text(name_node, source) if name_node is not None else "<anonymous>"
        current = current.parent
    return "<module>"


class PythonParser(Parser):
    language_name = "python"

    async def parse(self, file_path: str, content: bytes) -> ParseResult:
        result = ParseResult(file=file_path, language=self.language_name)
        try:
            tree = _get_ts_parser().parse(content)
            root = tree.root_node
            if root.has_error:
                result.errors.append("Syntax error in Python file — partial results only")

            self._collect_definitions(root, content, file_path, result)
            self._collect_imports(root, content, file_path, result)
            self._collect_calls(root, content, file_path, result)
            self._collect_api_routes(root, content, file_path, result)
        except Exception as exc:
            logger.warning("Failed to parse %s: %s", file_path, exc)
            result.errors.append(f"{type(exc).__name__}: {exc}")
        return result

    def _collect_definitions(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for node in find_all(root, "function_definition"):
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                result.functions.append(FunctionDef(name=node_text(name_node, source), file=file_path, line=node.start_point[0] + 1))

        for node in find_all(root, "class_definition"):
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                result.classes.append(ClassDef(name=node_text(name_node, source), file=file_path, line=node.start_point[0] + 1))

    def _collect_imports(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for node in find_all(root, "import_statement"):
            for name_node in node.children_by_field_name("name"):
                imported_name = _dotted_name_text(name_node, source)
                result.imports.append(ImportEdge(source_file=file_path, imported_name=imported_name))

        for node in find_all(root, "import_from_statement"):
            module_node = node.child_by_field_name("module_name")
            if module_node is not None:
                imported_name = node_text(module_node, source)
                result.imports.append(ImportEdge(source_file=file_path, imported_name=imported_name))

    def _collect_calls(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        for node in find_all(root, "call"):
            function_node = node.child_by_field_name("function")
            if function_node is None:
                continue

            if function_node.type == "identifier":
                callee_name = node_text(function_node, source)
            elif function_node.type == "attribute":
                attribute_node = function_node.child_by_field_name("attribute")
                if attribute_node is None:
                    continue
                callee_name = node_text(attribute_node, source)
            else:
                continue

            caller_name = _enclosing_function_name(node, source)
            result.calls.append(CallEdge(caller=caller_name, callee=callee_name, file=file_path))

    def _collect_api_routes(self, root: Node, source: bytes, file_path: str, result: ParseResult) -> None:
        prefix = _find_router_prefix(root, source)
        for decorator in find_all(root, "decorator"):
            # @router.get("/x") — the decorator wraps a `call` whose function is
            # an attribute (router.get) and whose first arg is the path string.
            call = next((c for c in decorator.children if c.type == "call"), None)
            if call is None:
                continue
            function_node = call.child_by_field_name("function")
            if function_node is None or function_node.type != "attribute":
                continue
            attribute_node = function_node.child_by_field_name("attribute")
            if attribute_node is None:
                continue
            attribute_name = node_text(attribute_node, source)

            arguments = call.child_by_field_name("arguments")
            if arguments is None:
                continue
            path_node = next((a for a in arguments.children if a.type == "string"), None)
            if path_node is None:
                continue
            full_path = _normalize_route_path(prefix, _strip_py_string(path_node, source))

            if attribute_name == "route":
                # Classic Flask: @app.route("/path", methods=["GET", "POST"]) — the
                # HTTP method(s) come from the `methods` kwarg, not the attribute
                # name, and Flask defaults to GET alone when `methods` is omitted.
                methods = _extract_methods_list(arguments, source) or _FLASK_DEFAULT_METHODS
                for method in methods:
                    result.api_routes.append(ApiRoute(file=file_path, path=full_path, method=method))
                continue

            if attribute_name not in _ROUTE_METHODS:
                continue
            result.api_routes.append(ApiRoute(file=file_path, path=full_path, method=attribute_name))
