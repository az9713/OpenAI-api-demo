"""Generate, submit and collect paired reasoning Batch requests."""
import json

from openai_api_lab.api import ASTRA, SOL, output_text
from showcase.core import load, save
from .agents_lifecycle import response_body, unpack
from .cases import rational_correct, reasoning
from .transport import charged_text, text_reservation


def design(count, start, model):
    for index in range(start, start+count):
        case = reasoning(index)
        yield {"custom_id": case.id, "method": "POST", "url": "/v1/responses",
               "body": response_body(model, case.question + " Return an exact rational number.", 950)}


def submit(meter, tag, count, start):
    folder = meter.private / "reason-batch"
    folder.mkdir(parents=True, exist_ok=True)
    manifest_path = folder / f"{tag}.json"
    manifest = load(manifest_path) if manifest_path.exists() else {
        "count": count, "start": start, "jobs": {}, "uploads": {},
    }
    if (manifest["count"], manifest["start"]) != (count, start):
        raise ValueError("Batch tag already has a different fixture range.")
    for model in (SOL, ASTRA):
        if model in manifest["jobs"]:
            continue
        rows = list(design(count, start, model))
        payload = "".join(json.dumps(row)+"\n" for row in rows).encode()
        input_path = folder / f"{tag}-{model}.jsonl"
        input_path.write_bytes(payload)
        limit = sum(text_reservation(model, row["body"]) for row in rows)
        if model not in manifest["uploads"]:
            upload = meter.request("reasoning", tag+"-input", "POST", "/files",
                                   files={"file": (input_path.name, payload, "application/jsonl")},
                                   data={"purpose": "batch"})["id"]
            manifest["uploads"][model] = upload
            save(manifest_path, manifest)
        key = f"{tag}-{model}-batch"
        job = meter.request("reasoning", key, "POST", "/batches", reserve=limit,
                            json={"endpoint": "/v1/responses", "completion_window": "24h",
                                  "input_file_id": manifest["uploads"][model]})["id"]
        manifest["jobs"][model] = {"id": job, "key": key}
        save(manifest_path, manifest)
    return manifest


def grade(model, remote, start, count):
    expected = {case.id: case for case in (reasoning(i) for i in range(start, start+count))}
    results = {}
    for raw in remote:
        key = raw["custom_id"]
        if key not in expected or key in results:
            raise ValueError("Unknown or duplicate Batch result ID.")
        body = (raw.get("response") or {}).get("body") or {}
        cost = charged_text(model, body.get("usage"))
        try:
            passed = rational_correct(unpack(output_text(body)), expected[key].answer)
        except (ValueError, KeyError, TypeError):
            passed = False
        results[key] = (cost, passed)
    rows = [
        {"track": "reasoning", "case": key, "arm": f"batch-{model}", "passed": results.get(key, (None, False))[1],
         "cost_micros": (results[key][0]+1)//2 if key in results and results[key][0] is not None else None}
        for key in expected
    ]
    return rows


def collect(meter, tag):
    folder = meter.private / "reason-batch"
    manifest = load(folder / f"{tag}.json")
    output = []
    statuses = {}
    for model, job in manifest["jobs"].items():
        result = meter.request("reasoning", tag+"-status", "GET", "/batches/"+job["id"])
        statuses[model] = result["status"]
        if result["status"] not in {"completed", "failed", "expired", "cancelled"}:
            continue
        rows = []
        for item in ("output_file_id", "error_file_id"):
            if result.get(item):
                payload = meter.request("reasoning", tag+"-download", "GET",
                                        f"/files/{result[item]}/content", binary=True)
                (folder / f"{tag}-{model}-{item}.jsonl").write_bytes(payload)
                rows.extend(json.loads(line) for line in payload.splitlines() if line.strip())
        scored = grade(model, rows, manifest["start"], manifest["count"])
        output.extend(scored)
        if result["status"] == "completed" and all(row["cost_micros"] is not None for row in scored):
            meter.budget.settle("reasoning", job["key"], sum(row["cost_micros"] for row in scored))
    if output:
        save(meter.root / "cases" / f"batch-{tag}.json", output)
    return statuses

