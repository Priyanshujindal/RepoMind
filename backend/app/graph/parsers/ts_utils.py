"""Shared Tree-sitter helpers used by every language parser."""
from collections.abc import Iterator

from tree_sitter import Node


def node_text(node: Node, source: bytes) -> str:
    """Decode a node's byte range as utf-8."""
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def find_all(node: Node, node_type: str) -> Iterator[Node]:
    """Depth-first generator over all descendant nodes of a given type (node itself included)."""
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type == node_type:
            yield current
        # push in reverse so traversal order is left-to-right depth-first
        stack.extend(reversed(current.children))


def child_of_type(node: Node, node_type: str) -> Node | None:
    """First direct child of a given type, or None."""
    for child in node.children:
        if child.type == node_type:
            return child
    return None
