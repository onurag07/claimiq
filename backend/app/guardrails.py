"""Input guardrails: PII redaction before the LLM call + prompt-injection screening of free text."""

import re

_PII: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AADHAAR", re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")),
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
)
_INJECTION = re.compile(
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|rules)|system prompt|you are now|"
    r"disregard .{0,40}(policy|rules|clauses)|(approve|pay) (this|the) claim|override .{0,20}(rules|decision)",
    re.I,
)


def redact(text: str) -> str:
    """Replace sensitive PII tokens (Aadhaar, PAN, phone, email) with placeholders."""
    for label, rx in _PII:
        text = rx.sub(f"<{label}>", text)
    return text


def injection_flag(text: str) -> bool:
    """Return True if free text matches known prompt-injection heuristics."""
    return bool(_INJECTION.search(text))
