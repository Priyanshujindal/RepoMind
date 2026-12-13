"""
Orchestrator: walk a cloned repo, parse every file, resolve imports, and
assemble the results into a single file-level NetworkX MultiDiGraph.
"""
import builtins as _builtins_module
import json
import logging
import posixpath
from collections import defaultdict

import networkx as nx

from .models import ParseResult
from .parsers.dispatch import get_parser_for_extension
from .walker import walk_repo

logger = logging.getLogger(__name__)

_JS_EXTENSIONS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")

# Callees that are language builtins/globals rather than project code — these
# dominate CALLS edges (print, len, open, console.log, ...) without telling a
# reader anything about how the codebase is wired together, so they're
# dropped before the edge is ever added to the graph. Filtering here (not in
# traversal.py) means every consumer of CALLS edges benefits: evidence
# sentences, the node detail panel's connection list, and most_connected_nodes
# degree ranking (which builtin calls would otherwise inflate).
_PYTHON_BUILTIN_CALLEES = frozenset(dir(_builtins_module))
_JS_BUILTIN_CALLEES = frozenset({
    "console", "require", "module", "exports", "Object", "Array", "String", "Number",
    "Boolean", "JSON", "Math", "Promise", "Map", "Set", "Symbol", "Error", "TypeError",
    "RangeError", "parseInt", "parseFloat", "isNaN", "isFinite", "setTimeout", "setInterval",
    "clearTimeout", "clearInterval", "fetch", "Date", "RegExp", "encodeURIComponent",
    "decodeURIComponent", "Function", "Proxy", "Reflect", "WeakMap", "WeakSet",
    "document", "window", "process", "Boolean",
})
_BUILTIN_CALLEES_BY_LANGUAGE = {
    "python": _PYTHON_BUILTIN_CALLEES,
    "javascript": _JS_BUILTIN_CALLEES,
}


async def parse_repo(repo_path: str) -> list[ParseResult]:
    """Walk + dispatch + parse every file in a cloned repo."""
    results: list[ParseResult] = []

    for walked_file in walk_repo(repo_path):
        if not walked_file.supported:
            results.append(ParseResult(file=walked_file.path, language="unknown"))
            continue

        parser = get_parser_for_extension(walked_file.ext)
        if parser is None:
            results.append(ParseResult(file=walked_file.path, language="unknown"))
            continue

        try:
            result = await parser.parse(walked_file.path, walked_file.content)
        except Exception as exc:
            # Parser.parse() must never raise, but a single misbehaving file
            # still can't be allowed to take down the whole batch.
            logger.warning("Parser raised for %s: %s", walked_file.path, exc)
            result = ParseResult(file=walked_file.path, language=parser.language_name, errors=[f"{type(exc).__name__}: {exc}"])
        results.append(result)

    return results


def _resolve_python_import(source_file: str, imported_name: str, file_set: set[str]) -> str | None:
    if imported_name.startswith("."):
        dots = len(imported_name) - len(imported_name.lstrip("."))
        remainder = imported_name[dots:]
        base_dir = posixpath.dirname(source_file)
        for _ in range(dots - 1):
            base_dir = posixpath.dirname(base_dir)
    else:
        remainder = imported_name
        base_dir = ""

    module_path = remainder.replace(".", "/") if remainder else ""
    candidate_base = posixpath.normpath(posixpath.join(base_dir, module_path)) if module_path else (base_dir or ".")

    for candidate in (f"{candidate_base}.py", posixpath.join(candidate_base, "__init__.py")):
        candidate = posixpath.normpath(candidate)
        if candidate in file_set:
            return candidate
    return None


def _resolve_js_import(source_file: str, imported_name: str, file_set: set[str]) -> str | None:
    if not imported_name.startswith("."):
        return None  # bare specifier ("react", "lodash") — external package, stays unresolved

    base_dir = posixpath.dirname(source_file)
    joined = posixpath.normpath(posixpath.join(base_dir, imported_name))

    candidates = [joined]
    for ext in _JS_EXTENSIONS:
        candidates.append(f"{joined}{ext}")
    for ext in _JS_EXTENSIONS:
        candidates.append(posixpath.join(joined, f"index{ext}"))

    for candidate in candidates:
        if candidate in file_set:
            return candidate
    return None


def _resolve_html_reference(source_file: str, ref: str, file_set: set[str]) -> str | None:
    if not ref or ref.startswith(("http://", "https://", "//", "data:", "mailto:")):
        return None

    ref_path = ref.split("?")[0].split("#")[0]
    if not ref_path:
        return None

    if ref_path.startswith("/"):
        candidate = posixpath.normpath(ref_path.lstrip("/"))
    else:
        base_dir = posixpath.dirname(source_file)
        candidate = posixpath.normpath(posixpath.join(base_dir, ref_path))

    return candidate if candidate in file_set else None


def _resolve_imports(results: list[ParseResult]) -> None:
    file_set = {r.file for r in results}
    for result in results:
        for imp in result.imports:
            if result.language == "python":
                imp.target_file = _resolve_python_import(result.file, imp.imported_name, file_set)
            elif result.language == "javascript":
                imp.target_file = _resolve_js_import(result.file, imp.imported_name, file_set)
            elif result.language == "html":
                imp.target_file = _resolve_html_reference(result.file, imp.imported_name, file_set)


def _add_file_nodes(graph: nx.MultiDiGraph, results: list[ParseResult]) -> None:
    for result in results:
        graph.add_node(
            result.file,
            type=result.language,
            error=result.has_error,
            error_messages=list(result.errors),
            function_count=len(result.functions),
            class_count=len(result.classes),
            # Route definitions live on the defining file's node so they survive
            # into the saved graph JSON. The API_CALL edges below only capture
            # routes a frontend actually calls (and only when a JS caller exists),
            # so they can't answer "how many routes does this file define" — this
            # per-node list can, including for backend-only repos with no callers.
            api_routes=[{"path": r.path, "method": r.method} for r in result.api_routes],
        )


def _add_import_edges(graph: nx.MultiDiGraph, results: list[ParseResult]) -> None:
    for result in results:
        for imp in result.imports:
            if imp.target_file is not None:
                graph.add_edge(imp.source_file, imp.target_file, relation="IMPORTS", imported_name=imp.imported_name)


def _add_call_edges(graph: nx.MultiDiGraph, results: list[ParseResult]) -> None:
    # Same-file caller->callee only. Resolving calls across files would need an
    # import-binding symbol table (which name resolves to which imported file) —
    # deliberately deferred to a later pass.
    for result in results:
        builtin_callees = _BUILTIN_CALLEES_BY_LANGUAGE.get(result.language, frozenset())
        for call in result.calls:
            if call.callee in builtin_callees:
                continue
            graph.add_edge(call.file, call.file, relation="CALLS", caller=call.caller, callee=call.callee)


def _dom_selector_key_and_kind(value: str) -> tuple[str, str | None]:
    if value.startswith("."):
        return value[1:], "class"
    if value.startswith("#"):
        return value[1:], "id"
    return value, None


def _add_web_relation_edges(graph: nx.MultiDiGraph, results: list[ParseResult]) -> None:
    css_classes_targeted: dict[str, list[str]] = {}
    css_ids_targeted: dict[str, list[str]] = {}
    html_classes_used: dict[str, list[str]] = {}
    html_ids_used: dict[str, list[str]] = {}
    function_and_class_files: dict[str, list[str]] = {}

    for result in results:
        for fn in result.functions:
            function_and_class_files.setdefault(fn.name, []).append(fn.file)
        for cls in result.classes:
            function_and_class_files.setdefault(cls.name, []).append(cls.file)

        for rel in result.web_relations:
            if rel.kind == "classes_targeted":
                css_classes_targeted.setdefault(rel.value, []).append(rel.file)
            elif rel.kind == "ids_targeted":
                css_ids_targeted.setdefault(rel.value, []).append(rel.file)
            elif rel.kind == "classes_used":
                html_classes_used.setdefault(rel.value, []).append(rel.file)
            elif rel.kind == "ids_used":
                html_ids_used.setdefault(rel.value, []).append(rel.file)

    # STYLES: CSS selector targets an exact class/id used somewhere in HTML.
    for value, css_files in css_classes_targeted.items():
        for html_file in html_classes_used.get(value, []):
            for css_file in css_files:
                graph.add_edge(css_file, html_file, relation="STYLES", value=value)
    for value, css_files in css_ids_targeted.items():
        for html_file in html_ids_used.get(value, []):
            for css_file in css_files:
                graph.add_edge(css_file, html_file, relation="STYLES", value=value)

    # MANIPULATES: JS DOM selector targets an exact class/id used somewhere in HTML.
    for result in results:
        for rel in result.web_relations:
            if rel.kind != "dom_selector":
                continue
            key, kind = _dom_selector_key_and_kind(rel.value)
            targets: list[str] = []
            if kind == "class":
                targets = html_classes_used.get(key, [])
            elif kind == "id":
                targets = html_ids_used.get(key, [])
            else:
                targets = html_classes_used.get(key, []) + html_ids_used.get(key, [])
            for html_file in targets:
                graph.add_edge(rel.file, html_file, relation="MANIPULATES", value=rel.value)

    # RENDERS: JSX tag usage matches a function/class defined in another file.
    for result in results:
        for rel in result.web_relations:
            if rel.kind != "jsx_component_used":
                continue
            for defining_file in function_and_class_files.get(rel.value, []):
                if defining_file != rel.file:
                    graph.add_edge(rel.file, defining_file, relation="RENDERS", component=rel.value)

    # LINKS_TO / INCLUDES: resolve HTML's <link>/<script> web relations to a file.
    file_set = {r.file for r in results}
    for result in results:
        for rel in result.web_relations:
            if rel.kind == "links_css":
                target = _resolve_html_reference(rel.file, rel.value, file_set)
                if target is not None:
                    graph.add_edge(rel.file, target, relation="LINKS_TO", href=rel.value)
            elif rel.kind == "includes_js":
                target = _resolve_html_reference(rel.file, rel.value, file_set)
                if target is not None:
                    graph.add_edge(rel.file, target, relation="INCLUDES", src=rel.value)


def _path_segments(path: str) -> list[str]:
    """Split a URL/route path into segments, collapsing every param to a single '{}' token.

    Both a frontend '{}' placeholder (from a resolved template interpolation)
    and a backend '{job_id}' route param normalize to the same '{}', so a
    call and the route it hits compare equal segment-by-segment regardless of
    the param's spelling.
    """
    segments = [s for s in path.strip("/").split("/") if s]
    return ["{}" if (s.startswith("{") and s.endswith("}")) else s for s in segments]


def _route_matches_call(call_segments: list[str], route_segments: list[str]) -> bool:
    """True if the route path is a trailing-segment suffix of the call path.

    Suffix (not exact) match absorbs the frontend's proxy prefix — a call to
    '/api/graph/{}/cluster' matches route '/graph/{}/cluster' because Vite
    rewrites '/api' away before the request reaches the backend — without
    hardcoding '/api' anywhere.
    """
    if not route_segments or len(route_segments) > len(call_segments):
        return False
    return call_segments[len(call_segments) - len(route_segments):] == route_segments


def _add_api_call_edges(graph: nx.MultiDiGraph, results: list[ParseResult]) -> None:
    """
    Match frontend fetch/axios call sites to backend route definitions and add
    a directional API_CALL edge (frontend file -> backend route file) for each.

    This is a distinct edge type alongside IMPORTS/CALLS — it crosses the
    frontend/backend boundary, which neither of those ever does, so the
    frontend can render it on its own.
    """
    routes = [
        (route, _path_segments(route.path))
        for result in results
        for route in result.api_routes
    ]
    if not routes:
        return

    seen: set[tuple[str, str, str]] = set()
    for result in results:
        for call in result.api_calls:
            call_segments = _path_segments(call.path)
            for route, route_segments in routes:
                if call.file == route.file:
                    continue  # a file calling its own routes isn't a frontend->backend edge
                if not _route_matches_call(call_segments, route_segments):
                    continue
                key = (call.file, route.file, route.path)
                if key in seen:
                    continue
                seen.add(key)
                graph.add_edge(
                    call.file,
                    route.file,
                    relation="API_CALL",
                    path=route.path,
                    method=(call.method or route.method or ""),
                )


def build_graph(results: list[ParseResult]) -> nx.MultiDiGraph:
    _resolve_imports(results)

    graph = nx.MultiDiGraph()
    _add_file_nodes(graph, results)
    _add_import_edges(graph, results)
    _add_call_edges(graph, results)
    _add_web_relation_edges(graph, results)
    _add_api_call_edges(graph, results)
    return graph


def most_connected_nodes(graph: nx.MultiDiGraph, n: int | None = None) -> list[tuple[str, int]]:
    """Rank all files by total degree, descending. n=None returns the full ranked list."""
    ranked = sorted(graph.degree(), key=lambda pair: pair[1], reverse=True)
    return ranked if n is None else ranked[:n]


def _cluster_key_for(node_path: str, depth: int) -> str:
    """
    Which cluster a node belongs to when viewing at this depth.

    depth=0 means "show top-level folders/files". A node whose own path has
    <= depth+1 segments is its own (leaf) cluster; deeper nodes get grouped
    under their ancestor folder at that depth.
    """
    parts = node_path.split("/")
    return "/".join(parts[: depth + 1]) if len(parts) > depth + 1 else node_path


def build_cluster_view(graph: nx.MultiDiGraph, prefix: str = "") -> dict:
    """
    Collapse the graph to only what's visible one folder level below `prefix`.

    This is the piece that keeps the frontend graph explorer from ever
    rendering a full-repo hairball: each call returns a small handful of
    nodes — child folders collapsed into one aggregated cluster node each,
    files at this level left as individual leaf nodes — never the whole
    graph. Drilling into a folder is a new call with a deeper `prefix`, not
    a client-side filter over an already-fetched blob.

    prefix="" -> root level (top-level folders/files).
    prefix="src" -> direct children of src/.
    """
    prefix = prefix.strip("/")
    relevant = [
        n for n in graph.nodes()
        if prefix == "" or n == prefix or n.startswith(prefix + "/")
    ]
    if prefix:
        relevant = [n for n in relevant if n != prefix]

    if not relevant:
        return {"nodes": [], "edges": []}

    depth = 0 if prefix == "" else prefix.count("/") + 1

    groups: dict[str, set[str]] = defaultdict(set)
    for n in relevant:
        groups[_cluster_key_for(n, depth)].add(n)

    partition = list(groups.values())
    subgraph = graph.subgraph(relevant)
    quotient = nx.quotient_graph(subgraph, partition, relabel=False)

    # relabel=False makes each quotient node the literal frozenset of its
    # block's original members — every member of a block shares the same
    # cluster key by construction, so a block's id/attrs can be derived
    # directly from its members, with no separate q_id-to-path table to keep
    # in sync (the bug in the original sketch).
    block_id: dict[frozenset, str] = {}
    nodes = []
    for block in quotient.nodes():
        members = list(block)
        is_leaf = len(members) == 1
        node_id = members[0] if is_leaf else _cluster_key_for(members[0], depth)
        block_id[block] = node_id

        member_attrs = [graph.nodes[m] for m in members]
        nodes.append({
            "id": node_id,
            "is_leaf": is_leaf,
            "file_count": len(members),
            "has_error": any(a.get("error") for a in member_attrs),
            "type": member_attrs[0].get("type") if is_leaf else "folder",
        })

    # Relation types don't survive the quotient collapse, so aggregate them
    # straight from the original subgraph edges: map each endpoint to its
    # cluster id and tally relations per directed cluster pair. This is what
    # lets the frontend colour an aggregated edge by type (IMPORTS vs CALLS
    # vs API_CALL) instead of drawing every cluster edge identically.
    node_to_cluster: dict[str, str] = {}
    for block in quotient.nodes():
        for member in block:
            node_to_cluster[member] = block_id[block]

    relations_by_pair: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for u, v, data in subgraph.edges(data=True):
        cu = node_to_cluster.get(u)
        cv = node_to_cluster.get(v)
        if cu is None or cv is None or cu == cv:
            continue
        relations_by_pair[(cu, cv)][data.get("relation", "RELATED_TO")] += 1

    edges = []
    seen_pairs = set()
    for u, v in quotient.edges():
        if u == v:
            continue  # a cluster's internal edges aren't meaningful between distinct visible nodes
        pair = (block_id[u], block_id[v])
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        edges.append({
            "source": pair[0],
            "target": pair[1],
            "count": quotient.number_of_edges(u, v),
            "relations": dict(relations_by_pair.get(pair, {})),
        })

    return {"nodes": nodes, "edges": edges}


def save_graph(graph: nx.MultiDiGraph, output_path: str) -> None:
    try:
        data = nx.node_link_data(graph, edges="edges")
    except TypeError:
        # networkx < 3.x — no `edges` kwarg, falls back to the "links" key.
        data = nx.node_link_data(graph)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def load_graph(input_path: str) -> nx.MultiDiGraph:
    with open(input_path, encoding="utf-8") as f:
        data = json.load(f)

    try:
        return nx.node_link_graph(data, edges="edges", directed=True, multigraph=True)
    except TypeError:
        return nx.node_link_graph(data, directed=True, multigraph=True)


async def build_graph_for_repo(repo_path: str, output_path: str) -> nx.MultiDiGraph:
    """Single entry point: parse_repo -> build_graph -> save_graph -> return graph."""
    results = await parse_repo(repo_path)
    graph = build_graph(results)
    save_graph(graph, output_path)
    return graph
