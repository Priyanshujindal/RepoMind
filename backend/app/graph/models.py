"""
Normalized dataclasses every parser returns.

graph_builder.py works only against these shapes — it never needs to know
which language produced a given ParseResult. Field names here are load
bearing: other modules (graph_builder.py, traversal.py, vector_store.py)
depend on the exact names, so don't rename without updating every call site.
"""
from dataclasses import dataclass, field


@dataclass
class FunctionDef:
    name: str
    file: str
    line: int


@dataclass
class ClassDef:
    name: str
    file: str
    line: int


@dataclass
class ImportEdge:
    source_file: str
    imported_name: str          # raw string as written in source (e.g. "./utils", "os.path")
    target_file: str | None = None  # resolved later by graph_builder.py, NOT by the parser


@dataclass
class CallEdge:
    caller: str                 # function name containing the call
    callee: str                 # function/identifier being called
    file: str


@dataclass
class ApiCall:
    """A frontend HTTP call site (fetch/axios) and the URL path it targets."""
    file: str
    path: str            # normalized, query/hash stripped, params as "{}" (e.g. "/api/graph/{}/cluster")
    method: str = ""     # "get"/"post"/... when known (axios), "" for a bare fetch


@dataclass
class ApiRoute:
    """A backend route definition (FastAPI decorator), full path incl. router prefix."""
    file: str
    path: str            # e.g. "/graph/{job_id}/cluster" — params kept as written, normalized at match time
    method: str          # "get"/"post"/...


@dataclass
class WebRelation:
    # kind is one of: "links_css" | "includes_js" | "classes_used" |
    # "ids_used" | "classes_targeted" | "ids_targeted" | "dom_selector" |
    # "jsx_component_used" | "inline_script_block" | "inline_style_block"
    kind: str
    value: str
    file: str


@dataclass
class ParseResult:
    file: str
    language: str
    functions: list[FunctionDef] = field(default_factory=list)
    classes: list[ClassDef] = field(default_factory=list)
    imports: list[ImportEdge] = field(default_factory=list)
    calls: list[CallEdge] = field(default_factory=list)
    web_relations: list[WebRelation] = field(default_factory=list)
    api_calls: list[ApiCall] = field(default_factory=list)
    api_routes: list[ApiRoute] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def has_error(self) -> bool:
        return len(self.errors) > 0
