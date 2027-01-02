"""Fail-closed numeric QA gate aggregation."""
from dataclasses import dataclass
@dataclass(frozen=True)
class QACheck:
    name: str
    passed: bool
    measured: float | None
    limit: float | None
    detail: str = ""
@dataclass(frozen=True)
class QAReport:
    passed: bool
    checks: tuple[QACheck,...]
    def require_release(self):
        if not self.passed: raise RuntimeError("reconstruction QA failed; release certification is blocked")
def evaluate_qa(checks):
    values=tuple(checks)
    if not values: raise ValueError("at least one QA check is required")
    if any(not isinstance(c,QACheck) for c in values): raise TypeError("checks must be QACheck instances")
    return QAReport(all(c.passed for c in values),values)
