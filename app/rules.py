"""Deterministic adjudication rules. Every rule is mapped to a policy clause_id (rule -> clause traceability).
Money, dates and limits are computed HERE, never by the LLM."""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .models import Claim

SPECIFIC = ("cataract", "hernia", "hysterectomy", "joint replacement", "knee replacement",
            "hip replacement", "kidney stone", "gallstone")


@dataclass(frozen=True)
class RuleResult:
    rule_id: str
    clause_id: str
    outcome: str  # PASS | REJECT | ADJUST
    detail: str


def _months(a, b) -> int:
    return (b.year - a.year) * 12 + b.month - a.month - (b.day < a.day)


def evaluate(c: Claim) -> tuple[list[RuleResult], float]:
    D = lambda x: Decimal(str(x))  # noqa: E731
    days, months = (c.admission_date - c.policy_start).days, _months(c.policy_start, c.admission_date)
    text = f"{c.diagnosis} {c.procedure}".lower()
    R: list[RuleResult] = []

    def rule(rid, clause, bad, bad_msg, ok_msg, outcome="REJECT"):
        R.append(RuleResult(rid, clause, outcome if bad else "PASS", bad_msg if bad else ok_msg))

    rule("R-PERIOD", "2.1", days < 0, "Admission is before the policy start date.", "Admission is within the policy period.")
    rule("R-WAIT-INIT", "3.1", 0 <= days < 30 and not c.is_accident,
         f"Admission {days} days after policy start; 30-day initial waiting period not served.",
         "Initial waiting period served or injury is accidental.")
    rule("R-WAIT-PED", "3.2", c.pre_existing_declared and months < 36,
         f"Pre-existing disease with only {months} months of coverage; 36 months required.",
         "Pre-existing waiting period not applicable or served.")
    rule("R-WAIT-SPEC", "3.3", any(d in text for d in SPECIFIC) and months < 24,
         f"Specific-disease treatment with only {months} months of coverage; 24 months required.",
         "Specific-disease waiting period not applicable or served.")

    pay = D(c.billed_amount)
    limit, rent = D(c.sum_insured) * D("0.01"), D(c.room_rent_per_day)
    rule("R-ROOM", "4.1", rent > limit,
         f"Room rent {rent:.0f}/day exceeds limit {limit:.0f}/day; bill reduced proportionately ({(limit / rent) if rent else 1:.4f}).",
         "Room rent within limit.", "ADJUST")
    if rent > limit:
        pay *= limit / rent
    rule("R-COPAY", "4.2", c.insured_age >= 60, f"10% co-payment applied (age {c.insured_age}).", "No co-payment.", "ADJUST")
    if c.insured_age >= 60:
        pay *= D("0.90")

    remaining = D(c.sum_insured) - D(c.claimed_so_far)
    rule("R-SI-EXHAUSTED", "4.3", remaining <= 0, "Sum insured exhausted.", "Sum insured available.")
    if 0 < remaining < pay:
        R.append(RuleResult("R-SI-CAP", "4.3", "ADJUST", f"Payable capped at remaining sum insured {remaining:.0f}."))
        pay = remaining

    rejected = any(r.outcome == "REJECT" for r in R)
    return R, 0.0 if rejected else float(pay.quantize(Decimal("0.01"), ROUND_HALF_UP))
