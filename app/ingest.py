"""Clause-aware chunking: one clause = one chunk, with clause_id / section / page / version metadata."""
import re
from pathlib import Path

from .models import Clause

META = re.compile(r"^#(POLICY|VERSION)\s*:\s*(.+)$")
PAGE = re.compile(r"^#PAGE\s+(\d+)")
SECTION = re.compile(r"^SECTION\s+(\d+)\s*[:\-]\s*(.+)$", re.I)
CLAUSE = re.compile(r"^(\d+(?:\.\d+)+)\s+(.+)$")


def _kind(section: str) -> str:
    s = section.lower()
    for key, kind in (("exclusion", "exclusion"), ("waiting", "waiting"), ("limit", "limit"),
                      ("coverage", "coverage"), ("claims", "procedure"), ("definition", "definition")):
        if key in s:
            return kind
    return "coverage"


def parse_policy(path: Path) -> list[Clause]:
    meta, page, section, cur, buf, out = {}, 1, "", None, [], []

    def flush():
        nonlocal cur, buf
        if cur:
            out.append(Clause(**cur, text=" ".join(" ".join(buf).split())))
        cur, buf = None, []

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if m := META.match(line):
            meta[m[1].lower()] = m[2].strip()
        elif m := PAGE.match(line):
            page = int(m[1])
        elif m := SECTION.match(line):
            flush()
            section = f"Section {m[1]} {m[2].strip()}"
        elif m := CLAUSE.match(line):
            flush()
            cur = dict(policy_id=meta["policy"], version=meta["version"], clause_id=m[1], title=m[2].strip(),
                       section=section, page=page, source_uri=str(path), kind=_kind(section))
        else:
            buf.append(line)
    flush()
    return out


def load_policies(directory: str) -> list[Clause]:
    clauses: list[Clause] = []
    for p in sorted(Path(directory).glob("*.txt")):
        clauses += parse_policy(p)
    if not clauses:
        raise RuntimeError(f"No policy clauses found in {directory}")
    return clauses
