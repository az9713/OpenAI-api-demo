
"""Paired exact-answer Batch benchmark and counterfactual confidence routing."""
import json
import time

from openai_api_lab.api import ASTRA, SOL, object_schema, output_text
from showcase.core import save
from .agents_lifecycle import response_body
from .campaign_fixtures import question, safe_answer
from .cases import rational_correct
from .transport import charged_text, text_reservation

COUNT = 640
START = 15000
TERMINAL = {"completed", "failed", "expired", "cancelled"}


def design(cases, model):
    for case in cases:
        body = response_body(
            model, case.question + " Return an exact rational answer and confidence from 0 to 100.", 1250
        )
        body["text"]["format"]["schema"] = object_schema(
            answer={"type": "string"}, confidence={"type": "integer"}
        )
        yield {"custom_id": case.id, "method": "POST", "url": "/v1/responses", "body": body}


def grade(raw, case, model):
    response = raw.get("response") or {}
    body = response.get("body") or {}
    usage = body.get("usage")
    cost = charged_text(model, usage)
    try:
        candidate = json.loads(output_text(body))
        confidence = candidate["confidence"]
        if type(confidence) is not int or not 0 <= confidence <= 100:
            confidence = None
        answer = safe_answer(candidate["answer"])
    except (ValueError, KeyError, TypeError, AttributeError):
        confidence, answer = None, "<omitted>"
    return {"case": case.id, "arm": model, "expected": case.answer, "answer": answer,
            "confidence": confidence, "passed": rational_correct(answer, case.answer),
            "cost_micros": (cost + 1)//2 if cost is not None else None,
            "provider_status": response.get("status_code")}


def route(sol, astra):
    escalate = sol["confidence"] is None or sol["confidence"] < 80
    selected = astra if escalate else sol
    costs = [sol["cost_micros"]] + ([astra["cost_micros"]] if escalate else [])
    return {"case": sol["case"], "arm": "confidence_router", "passed": selected["passed"],
            "escalated": escalate, "cost_micros": sum(costs) if None not in costs else None}


def run(meter, rows):
    cases = {case.id: case for case in (question(i) for i in range(START, START+COUNT))}
    jobs, uploads, graded = {}, [], {}
    output_files = set()
    states = {}
    try:
        for model in (SOL, ASTRA):
            requests = list(design(cases.values(), model))
            payload = "".join(json.dumps(row)+"\n" for row in requests).encode()
            limit = (sum(text_reservation(model, row["body"]) for row in requests)+1)//2
            upload = meter.request("reasoning", "input", "POST", "/files",
                                   files={"file": ("benchmark.jsonl", payload, "application/jsonl")},
                                   data={"purpose": "batch"})["id"]
            uploads.append(upload)
            jobs[model] = meter.request(
                "reasoning", model, "POST", "/batches", reserve=limit,
                json={"endpoint": "/v1/responses", "completion_window": "24h", "input_file_id": upload}
            )["id"]
        deadline = time.monotonic()+7200
        while jobs.keys() != states.keys():
            for model, job in jobs.items():
                if model in states:
                    continue
                result = meter.request("reasoning", "poll", "GET", f"/batches/{job}")
                if result["status"] not in TERMINAL:
                    continue
                states[model] = result["status"]
                scored = {}
                for key in ("output_file_id", "error_file_id"):
                    identity = result.get(key)
                    if not identity:
                        continue
                    output_files.add(identity)
                    data = meter.request("reasoning", "download", "GET", f"/files/{identity}/content", binary=True)
                    for line in data.splitlines():
                        raw = json.loads(line)
                        case_id = raw["custom_id"]
                        if case_id not in cases or case_id in scored:
                            raise ValueError("Invalid Batch result identity")
                        scored[case_id] = grade(raw, cases[case_id], model)
                graded[model] = scored
                rows.extend(scored.values())
                if states[model] == "completed" and len(scored) == len(cases) and all(
                    row["cost_micros"] is not None for row in scored.values()
                ):
                    meter.budget.settle("reasoning", model, sum(row["cost_micros"] for row in scored.values()))
                save(meter.root/"batch-progress.json", {"status": states, "cases": rows})
            if jobs.keys() == states.keys():
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("Batch completion deadline exceeded")
            time.sleep(45)
        for case_id in graded[SOL].keys() & graded[ASTRA].keys():
            rows.append(route(graded[SOL][case_id], graded[ASTRA][case_id]))
        rows.sort(key=lambda row: (row["case"], row["arm"]))
        if any(status != "completed" for status in states.values()):
            raise RuntimeError("A Batch job ended before completion")
        if any(len(scored) != len(cases) for scored in graded.values()):
            raise RuntimeError("A Batch output is missing result rows")
    finally:
        if len(states) == len(jobs):
            for identity in uploads + sorted(output_files):
                try:
                    meter.request("reasoning", "cleanup", "DELETE", f"/files/{identity}")
                except Exception as exc:
                    rows.append({"case": "batch", "arm": "cleanup", "error_type": type(exc).__name__})
