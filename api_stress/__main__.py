"""Run bounded OpenAI API benchmark waves and build a scrubbed report."""
import argparse
import json
from pathlib import Path

import httpx

from showcase.core import Budget, load, save
from .agents_lifecycle import run_agents, run_lifecycle
from .experiments import run_audio, run_image, run_reasoning, run_retrieval
from . import reason_batch
from .report import COVERAGE, render, sanitized
from .transport import Meter, WAVE_CAPS, configure

RUNNERS = {
    "agents": run_agents, "lifecycle": run_lifecycle, "reasoning": run_reasoning,
    "retrieval": run_retrieval, "image": run_image, "audio": run_audio,
    "replication": lambda meter, index: run_reasoning(meter, 50000+index, "replication"),
}


def outcomes(root):
    folder = root / "cases"
    return [row for path in sorted(folder.glob("*.json")) for row in load(path)]


def live(root, args):
    caps = configure(root, args.verified_remaining)
    runner = RUNNERS[args.track]
    with Meter(root, caps) as meter:
        for index in range(args.start, args.start+args.cases):
            path = root / "cases" / f"{args.track}-{index:06}.json"
            if path.exists():
                continue
            try:
                result = runner(meter, index)
            except (httpx.HTTPError, ValueError, RuntimeError, KeyError, TypeError) as error:
                result = [{"track": args.track, "case": f"{args.track}-{index:06}",
                           "arm": "run_error", "passed": False, "error_type": type(error).__name__}]
            save(path, sanitized(result))
            if any(row.get("error_type") for row in result):
                return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("lab-output/api-stress"))
    parse = parser.add_subparsers(dest="action", required=True)
    parse.add_parser("plan")
    report = parse.add_parser("report")
    report.add_argument("--offline-tests", default="No offline test receipt was supplied.")
    run = parse.add_parser("run")
    run.add_argument("track", choices=RUNNERS)
    run.add_argument("--cases", default=1, type=int)
    run.add_argument("--start", default=0, type=int)
    run.add_argument("--verified-remaining", type=str, required=True)
    for action in ("batch-submit", "batch-collect"):
        batch = parse.add_parser(action)
        batch.add_argument("--tag", default="pilot")
        batch.add_argument("--cases", default=5, type=int)
        batch.add_argument("--start", default=0, type=int)
        batch.add_argument("--verified-remaining", required=True)
    args = parser.parse_args()
    if args.action in {"batch-submit", "batch-collect"}:
        if not args.tag.replace("-", "").isalnum() or not 1 <= args.cases <= 2000 or not 0 <= args.start <= 10000:
            parser.error("Use a safe tag, 1-2000 cases, and start between 0 and 10000.")
        with Meter(args.out, configure(args.out, args.verified_remaining)) as meter:
            if args.action == "batch-submit":
                reason_batch.submit(meter, args.tag, args.cases, args.start)
                print("Batch manifest saved privately.")
            else:
                print(json.dumps(reason_batch.collect(meter, args.tag), indent=2))
        return 0
    if args.action == "plan":
        print(json.dumps({"weights_percent": WAVE_CAPS, "coverage": COVERAGE}, indent=2))
        return 0
    if args.action == "run":
        if not 1 <= args.cases <= 200 or not 0 <= args.start <= 10000:
            parser.error("Use 1-200 cases and a start index between 0 and 10000.")
        return live(args.out, args)
    credit = args.out / "credit.json"
    ledger = Budget(args.out, caps=load(credit)["allocations_micros"]).report() if credit.exists() else {}
    rows = outcomes(args.out)
    render(rows, ledger, args.offline_tests, args.out/"report.html")
    save(args.out/"public-results.json", {"cases": sanitized(rows), "budget": ledger})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

