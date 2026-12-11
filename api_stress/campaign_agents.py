
"""Measure recovery traces in two agent arms with identical synthetic tools."""
import time

from .agents_lifecycle import run_hosted, run_responses
from .cases import Case
from .completion import Invoice, RULES, TOOLS

COUNT = 12


class TracedInvoice(Invoice):
    def __init__(self, index):
        super().__init__(index)
        self.trace = []

    def fetch(self, args):
        result = super().fetch(args)
        self.trace.append({"operation": args["source"], "outcome": result.get(
            "error", "duplicate_ack" if result.get("duplicate_request") else
            "recorded" if result.get("recorded") else "current" if result.get("current") else "stale")})
        return result


def run(meter, rows):
    for index in range(500, 500+COUNT):
        for arm, execute in (("hosted", run_hosted), ("responses", run_responses)):
            tool = TracedInvoice(index)
            case = Case(f"invoice-{index}", f"Process invoice {tool.key}. Request ID: {tool.key}.", str(tool.amount))
            row = {"case": case.id, "arm": arm, "fault": tool.fault}
            start = time.monotonic()
            try:
                answer = execute(meter, case, tool, rules=RULES, tools_manifest=TOOLS)
                if arm == "hosted":
                    answer, cleanup, cost = answer
                    row.update(cleanup=cleanup, observed_text_cost_micros=cost)
                outcomes = [entry["outcome"] for entry in tool.trace]
                # A write followed by lost acknowledgement requires an explicit idempotent retry.
                confirmed = "timeout_after_commit" not in outcomes or "duplicate_ack" in outcomes
                row["passed"] = answer == case.answer and list(tool.writes.values()) == [tool.amount] and confirmed
            except Exception as exc:
                row.update(passed=False, error_type=type(exc).__name__)
            row.update(tool_calls=tool.calls, writes=len(tool.writes), trace=tool.trace,
                       seconds=round(time.monotonic()-start, 3))
            rows.append(row)
