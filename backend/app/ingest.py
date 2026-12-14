"""Clause-aware chunking: one clause = one chunk, with clause_id / section / page / version metadata."""

import re
from pathlib import Path
from typing import Any

from .models import Clause, Kind

META = re.compile(r"^#(POLICY|VERSION)\s*:\s*(.+)$")
PAGE = re.compile(r"^#PAGE\s+(\d+)")
SECTION = re.compile(r"^SECTION\s+(\d+)\s*[:\-]\s*(.+)$", re.I)
CLAUSE = re.compile(r"^(\d+(?:\.\d+)+)\s+(.+)$")

_SECTION_KINDS: tuple[tuple[str, Kind], ...] = (
    ("exclusion", "exclusion"),
    ("waiting", "waiting"),
    ("limit", "limit"),
    ("coverage", "coverage"),
    ("claims", "procedure"),
    ("definition", "definition"),
)


def _kind(section: str) -> Kind:
    """Map a policy section heading to a normalized clause kind."""
    lowered = section.lower()
    for key, kind in _SECTION_KINDS:
        if key in lowered:
            return kind
    return "coverage"


def parse_policy(path: Path) -> list[Clause]:
    """Parse a structured policy text file into Clause records."""
    meta: dict[str, str] = {}
    page = 1
    section = ""
    cur: dict[str, Any] | None = None
    buf: list[str] = []
    out: list[Clause] = []

    def flush() -> None:
        nonlocal cur, buf
        if cur is not None:
            out.append(Clause(**cur, text=" ".join(" ".join(buf).split())))
        cur, buf = None, []

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if match := META.match(line):
            meta[match[1].lower()] = match[2].strip()
        elif match := PAGE.match(line):
            page = int(match[1])
        elif match := SECTION.match(line):
            flush()
            section = f"Section {match[1]} {match[2].strip()}"
        elif match := CLAUSE.match(line):
            flush()
            if "policy" not in meta or "version" not in meta:
                raise ValueError(f"Policy header (#POLICY / #VERSION) missing before clause {match[1]} in {path}")
            cur = {
                "policy_id": meta["policy"],
                "version": meta["version"],
                "clause_id": match[1],
                "title": match[2].strip(),
                "section": section,
                "page": page,
                "source_uri": str(path),
                "kind": _kind(section),
            }
        else:
            buf.append(line)
    flush()
    return out


def load_policies(directory: str) -> list[Clause]:
    """Load all .txt policy files from a directory in deterministic sorted order."""
    clauses: list[Clause] = []
    for path in sorted(Path(directory).glob("*.txt")):
        clauses.extend(parse_policy(path))
    if not clauses:
        raise RuntimeError(f"No policy clauses found in {directory}")
    return clauses
