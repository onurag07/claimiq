"""Post-generation grounding checks. The LLM output is untrusted until it passes ALL of these."""

import re
from typing import Any

from .models import Clause

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
_REQUIRED_FIELDS = ("answerable", "exclusion_applies", "answer", "citations")


def norm(text: str) -> str:
    """Normalize whitespace and case for verbatim quote matching."""
    return " ".join(text.lower().split())


def nums(text: str) -> set[str]:
    """Extract normalized numeric literals (commas stripped) from text."""
    return {match.replace(",", "") for match in _NUM.findall(text)}


def grounding_errors(out: dict[str, Any], clauses: dict[str, Clause], extra_text: str, task: str) -> list[str]:
    """Verify all 5 grounding gates on structured LLM output and return any violation descriptions."""
    if not isinstance(out, dict) or not out:
        return ["LLM output is not a valid JSON object"]
    missing = [key for key in _REQUIRED_FIELDS if key not in out]
    if missing:
        return [f"missing fields: {missing}"]

    errs: list[str] = []
    raw_cites = out["citations"] if isinstance(out["citations"], list) else []
    cites = [c for c in raw_cites if isinstance(c, dict)]
    if len(cites) != len(raw_cites):
        errs.append("citations must be objects with clause_id and quote")

    for citation in cites:
        clause = clauses.get(str(citation.get("clause_id")))
        if clause is None:                                               # gate 1: no phantom clauses
            errs.append(f"phantom clause_id {citation.get('clause_id')!r} (not in retrieved set)")
            continue
        quote = norm(str(citation.get("quote", "")))
        if len(quote) < 15 or quote not in norm(clause.text):            # gate 2: quote must be verbatim
            errs.append(f"quote is not verbatim text of clause {clause.clause_id}")

    needs_cite = bool(out["exclusion_applies"]) if task == "exclusion_check" else bool(out["answerable"])
    if needs_cite and not cites:                                         # gate 3: claims need citations
        errs.append("assertion made without any citation")
    if task == "exclusion_check" and out["exclusion_applies"]:           # gate 4: denial needs an exclusion clause
        has_exclusion_cite = any(
            (cl := clauses.get(str(c.get("clause_id")))) is not None and cl.kind == "exclusion"
            for c in cites
        )
        if not has_exclusion_cite:
            errs.append("exclusion asserted without citing an exclusion clause")

    allowed = nums(extra_text) | nums(" ".join(f"{c.clause_id} {c.text}" for c in clauses.values()))
    bad = nums(str(out["answer"])) - allowed                             # gate 5: no invented numbers
    if bad:
        errs.append(f"numbers not found in clauses/rules/claim: {sorted(bad)}")
    return errs
