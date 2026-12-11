"""Deterministic inputs and local oracles for the coverage experiments."""
from dataclasses import dataclass
from fractions import Fraction
from math import comb
from random import Random

FAULTS = ("none", "transient", "stale", "duplicate", "unknown")


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    answer: str


def reasoning(index):
    rng = Random(97731 + index)
    a, b = rng.sample(range(2, 30), 2)
    if index % 4 == 0:
        question = (
            f"A bag has {a} red and {b} blue balls. Draw three without replacement. "
            "What is the probability of exactly two red balls?"
        )
        answer = Fraction(comb(a, 2) * b, comb(a + b, 3))
    elif index % 4 == 1:
        question = (
            f"A qubit starts in ({a}|0> + {b}|1>)/sqrt({a*a+b*b}). "
            "Apply a Hadamard gate. What is the probability of measuring 1?"
        )
        answer = Fraction((a - b) ** 2, 2 * (a*a + b*b))
    elif index % 4 == 2:
        question = (
            f"Two frames move in the same direction with successive speeds {a}/37 c and "
            f"{b}/41 c. What is the relativistic composed speed in units of c?"
        )
        v, u = Fraction(a, 37), Fraction(b, 41)
        answer = (v + u) / (1 + v*u)
    else:
        question = (
            f"A fair coin is tossed {a} times. What is the probability of exactly "
            "two heads, conditional on at least one head?"
        )
        answer = Fraction(comb(a, 2), 2**a - 1)
    return Case(f"reason-{index:05}", question, str(answer))


def rational_correct(candidate, expected):
    try:
        return Fraction(candidate) == Fraction(expected)
    except (ValueError, ZeroDivisionError, TypeError):
        return False


def account(index):
    rng = Random(24819 + index)
    fault = FAULTS[index % len(FAULTS)]
    code = f"AC-{index:06}"
    current = rng.randrange(10000, 90000)
    debit = rng.randrange(100, 5000)
    available = current - debit
    if fault == "unknown":
        case = Case(f"agent-{index:05}", f"Find the available balance of {code}.", "UNKNOWN")
    else:
        case = Case(f"agent-{index:05}",
                    f"Find the authoritative available balance of {code} in cents. "
                    "Check the current balance and subtract the pending debit once.",
                    str(available))
    return case, code, fault, current, debit


class AccountTools:
    """Fixture-backed lookup only. All errors and duplicates are synthetic."""

    def __init__(self, index):
        self.case, self.code, self.fault, self.cents, self.debit = account(index)
        self.history = []
        self.attempts = 0

    def lookup(self, account_id, source):
        self.history.append({"tool": "lookup", "source": source, "target": account_id == self.code})
        if account_id != self.code or source not in {"cached", "authoritative"}:
            return {"error": "INVALID_QUERY"}
        self.attempts += 1
        if self.fault == "unknown":
            return {"error": "NOT_FOUND"}
        if self.fault == "transient" and self.attempts == 1:
            return {"error": "TEMPORARILY_UNAVAILABLE", "retryable": True}
        if self.fault == "stale" and source == "cached":
            return {"revision": 1, "current": False, "balance_cents": self.cents + 200}
        records = [{"id": "pending-1", "cents": self.debit}]
        if self.fault == "duplicate":
            records *= 2
        return {"revision": 2, "current": True, "balance_cents": self.cents, "pending": records}

    def fetch(self, args):
        return self.lookup(args["account_id"], args["source"])


def policy_case(index):
    topic = f"permit-{index:05}"
    limit = 15 + index % 61
    current = f"{topic}-2026.txt"
    previous = f"{topic}-2025.txt"
    files = {
        current: f"Subject {topic}. Effective 2026-07-01. Final permit validity is {limit} days.",
        previous: f"Subject {topic}. Effective 2025-07-01. Final permit validity is {limit + 25} days.",
    }
    unknown = index % 4 == 3
    field = "renewal fee in dollars" if unknown else "final permit validity in days"
    return Case(f"retrieval-{index:05}",
                f"What is the {field} for {topic} as of 2026-12-01?",
                "UNKNOWN" if unknown else str(limit)), files, "" if unknown else current

