"""Recursive file discovery over a cloned repo directory."""
import logging
from dataclasses import dataclass
from pathlib import Path

from .parsers.dispatch import is_supported_extension

logger = logging.getLogger(__name__)

SKIPPED_DIRS = {
    ".git", "node_modules", "dist", "build", "venv", ".venv", "__pycache__",
    "target", "coverage", ".next", ".cache",
}
SKIPPED_SUFFIXES = (".min.js", ".min.css")
MAX_FILE_SIZE_BYTES = 1_000_000


@dataclass
class WalkedFile:
    path: str          # relative to repo root, "/"-separated regardless of OS
    ext: str
    content: bytes
    supported: bool


def _is_skipped_dir(name: str) -> bool:
    return name in SKIPPED_DIRS or name.startswith(".")


def walk_repo(repo_path: str) -> list[WalkedFile]:
    repo_root = Path(repo_path)
    walked: list[WalkedFile] = []

    for file_path in _iter_files(repo_root):
        name = file_path.name
        if name.endswith(SKIPPED_SUFFIXES):
            continue

        try:
            if file_path.stat().st_size > MAX_FILE_SIZE_BYTES:
                continue
            content = file_path.read_bytes()
        except OSError as exc:
            logger.warning("Skipping unreadable file %s: %s", file_path, exc)
            continue

        relative = file_path.relative_to(repo_root).as_posix()
        ext = file_path.suffix.lower()
        walked.append(WalkedFile(path=relative, ext=ext, content=content, supported=is_supported_extension(ext)))

    return walked


def _iter_files(directory: Path):
    try:
        entries = list(directory.iterdir())
    except OSError as exc:
        logger.warning("Skipping unreadable directory %s: %s", directory, exc)
        return

    for entry in entries:
        try:
            is_dir = entry.is_dir()
        except OSError:
            continue

        if is_dir:
            if _is_skipped_dir(entry.name):
                continue
            yield from _iter_files(entry)
        elif entry.is_file():
            yield entry
