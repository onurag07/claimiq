"""Deterministic adjudication rules. Every rule is mapped to a policy clause_id (rule -> clause traceability).
Money, dates and limits are computed HERE, never by the LLM."""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from .models import Claim

SPECIFIC: tuple[str, ...] = (
    "cataract",
    "hernia",
    "hysterectomy",
    "joint replacement",
    "knee replacement",
    "hip replacement",
    "kidney stone",
    "gallstone",
)

RuleOutcome = Literal["PASS", "REJECT", "ADJUST"]


@dataclass(frozen=True)
class RuleResult:
    """Outcome of evaluating one deterministic policy rule against a claim."""

    rule_id: str
    clause_id: str
    outcome: RuleOutcome
    detail: str


def _decimal(value: float | int | str) -> Decimal:
    """Convert numeric values via string to avoid IEEE-754 binary float drift."""
    return Decimal(str(value))


def _months(start: date, end: date) -> int:
    """Return completed calendar months between two dates."""
    return (end.year - start.year) * 12 + end.month - start.month - (end.day < start.day)


def evaluate(claim: Claim) -> tuple[list[RuleResult], float]:
    """Evaluate all deterministic waiting-period, limit, and payout rules for a claim."""
    days = (claim.admission_date - claim.policy_start).days
    months = _months(claim.policy_start, claim.admission_date)
    text = f"{claim.diagnosis} {claim.procedure}".lower()
    results: list[RuleResult] = []

    def record(
        rule_id: str,
        clause_id: str,
        triggered: bool,
        triggered_msg: str,
        pass_msg: str,
        outcome: RuleOutcome = "REJECT",
    ) -> None:
        results.append(
            RuleResult(
                rule_id=rule_id,
                clause_id=clause_id,
                outcome=outcome if triggered else "PASS",
                detail=triggered_msg if triggered else pass_msg,
            )
        )

    record(
        "R-PERIOD",
        "2.1",
        days < 0,
        "Admission is before the policy start date.",
        "Admission is within the policy period.",
    )
    record(
        "R-WAIT-INIT",
        "3.1",
        0 <= days < 30 and not claim.is_accident,
        f"Admission {days} days after policy start; 30-day initial waiting period not served.",
        "Initial waiting period served or injury is accidental.",
    )
    record(
        "R-WAIT-PED",
        "3.2",
        claim.pre_existing_declared and months < 36,
        f"Pre-existing disease with only {months} months of coverage; 36 months required.",
        "Pre-existing waiting period not applicable or served.",
    )
    record(
        "R-WAIT-SPEC",
        "3.3",
        any(disease in text for disease in SPECIFIC) and months < 24,
        f"Specific-disease treatment with only {months} months of coverage; 24 months required.",
        "Specific-disease waiting period not applicable or served.",
    )

    pay = _decimal(claim.billed_amount)
    limit = _decimal(claim.sum_insured) * _decimal("0.01")
    rent = _decimal(claim.room_rent_per_day)
    record(
        "R-ROOM",
        "4.1",
        rent > limit,
        f"Room rent {rent:.0f}/day exceeds limit {limit:.0f}/day; bill reduced proportionately ({(limit / rent) if rent else 1:.4f}).",
        "Room rent within limit.",
        "ADJUST",
    )
    if rent > limit:
        pay *= limit / rent

    record(
        "R-COPAY",
        "4.2",
        claim.insured_age >= 60,
        f"10% co-payment applied (age {claim.insured_age}).",
        "No co-payment.",
        "ADJUST",
    )
    if claim.insured_age >= 60:
        pay *= _decimal("0.90")

    remaining = _decimal(claim.sum_insured) - _decimal(claim.claimed_so_far)
    record("R-SI-EXHAUSTED", "4.3", remaining <= 0, "Sum insured exhausted.", "Sum insured available.")
    if 0 < remaining < pay:
        results.append(
            RuleResult(
                rule_id="R-SI-CAP",
                clause_id="4.3",
                outcome="ADJUST",
                detail=f"Payable capped at remaining sum insured {remaining:.0f}.",
            )
        )
        pay = remaining

    rejected = any(r.outcome == "REJECT" for r in results)
    return results, 0.0 if rejected else float(pay.quantize(Decimal("0.01"), ROUND_HALF_UP))
