"""
Turns graph edges into plain-language sentences describing a file's
neighborhood. These sentences are what gets fed into the LLM prompt as
evidence for the chat/summary feature — keep them terse and factual, no
editorializing.
"""
import networkx as nx

# Re-exported rather than duplicated — graph_builder.py owns graph I/O and ranking.
from .graph_builder import load_graph, most_connected_nodes  # noqa: F401

__all__ = ["load_graph", "most_connected_nodes", "describe_node_neighborhood"]


def _edge_to_sentence(source: str, target: str, relation: str, **edge_attrs) -> str:
    if relation == "IMPORTS":
        return f"{source} imports {target}"
    if relation == "CALLS":
        caller = edge_attrs.get("caller", "?")
        callee = edge_attrs.get("callee", "?")
        return f"{source} contains a call from {caller} to {callee}"
    if relation == "API_CALL":
        path = edge_attrs.get("path", "?")
        method = (edge_attrs.get("method") or "").upper()
        verb = f"{method} " if method else ""
        return f"{source} calls the backend {verb}API route {path} defined in {target}"
    if relation == "STYLES":
        return f"{source} styles {target}"
    if relation == "MANIPULATES":
        return f"{source} contains JavaScript that selects and manipulates elements in {target}"
    if relation == "RENDERS":
        return f"{source} renders {target}"
    if relation == "LINKS_TO":
        return f"{source} links to stylesheet {target}"
    if relation == "INCLUDES":
        return f"{source} includes script {target}"
    return f"{source} is related to {target} ({relation})"


def describe_node_neighborhood(graph: nx.MultiDiGraph, node_id: str) -> list[str]:
    """
    Convert a node's in/out edges into plain-language sentences.

    Repeated identical sentences (e.g. the same function called from ten
    different call sites) are collapsed to one — the detail panel shows
    what's connected, not a tally of every call site, so a dedupe here
    (order-preserving) keeps the list readable regardless of how many edges
    produced the same sentence.
    """
    sentences: list[str] = []
    seen: set[str] = set()

    def _add(sentence: str) -> None:
        if sentence not in seen:
            seen.add(sentence)
            sentences.append(sentence)

    for source, target, data in graph.out_edges(node_id, data=True):
        relation = data.get("relation", "RELATED_TO")
        attrs = {k: v for k, v in data.items() if k != "relation"}
        _add(_edge_to_sentence(source, target, relation, **attrs))

    for source, target, data in graph.in_edges(node_id, data=True):
        if source == node_id:
            continue  # self-loop already covered by the out_edges pass above
        relation = data.get("relation", "RELATED_TO")
        attrs = {k: v for k, v in data.items() if k != "relation"}
        _add(_edge_to_sentence(source, target, relation, **attrs))

    return sentences
