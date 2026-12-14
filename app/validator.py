"""Post-generation grounding checks. The LLM output is untrusted until it passes ALL of these."""
import re

from .models import Clause

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def norm(s: str) -> str:
    return " ".join(s.lower().split())


def nums(s: str) -> set[str]:
    return {n.replace(",", "") for n in _NUM.findall(s)}


def grounding_errors(out: dict, clauses: dict[str, Clause], extra_text: str, task: str) -> list[str]:
    if not isinstance(out, dict) or not out:
        return ["LLM output is not a valid JSON object"]
    missing = [k for k in ("answerable", "exclusion_applies", "answer", "citations") if k not in out]
    if missing:
        return [f"missing fields: {missing}"]

    errs: list[str] = []
    cites = out["citations"] if isinstance(out["citations"], list) else []
    for c in cites:
        cl = clauses.get(str(c.get("clause_id")))
        if cl is None:                                                   # gate 1: no phantom clauses
            errs.append(f"phantom clause_id {c.get('clause_id')!r} (not in retrieved set)")
            continue
        q = norm(str(c.get("quote", "")))
        if len(q) < 15 or q not in norm(cl.text):                        # gate 2: quote must be verbatim
            errs.append(f"quote is not verbatim text of clause {cl.clause_id}")

    needs_cite = out["exclusion_applies"] if task == "exclusion_check" else out["answerable"]
    if needs_cite and not cites:                                         # gate 3: claims need citations
        errs.append("assertion made without any citation")
    if task == "exclusion_check" and out["exclusion_applies"]:           # gate 4: denial needs an exclusion clause
        if not any(clauses.get(str(c.get("clause_id"))) and clauses[str(c["clause_id"])].kind == "exclusion" for c in cites):
            errs.append("exclusion asserted without citing an exclusion clause")

    allowed = nums(extra_text) | nums(" ".join(f"{c.clause_id} {c.text}" for c in clauses.values()))
    bad = nums(str(out["answer"])) - allowed                             # gate 5: no invented numbers
    if bad:
        errs.append(f"numbers not found in clauses/rules/claim: {sorted(bad)}")
    return errs
