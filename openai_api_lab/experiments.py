import json
import shutil
from collections import defaultdict
from pathlib import Path

from .api import ASTRA, SOL, annotations, model_cost, output_text, write_json, write_text
from .grid_analysis import analyze


def experiment_analyst(api, source, *, remote=True):
    output = api.out / "analysis"
    expected = analyze(source, output)
    script = output / "grid_analysis.py"
    shutil.copyfile(Path(__file__).with_name("grid_analysis.py"), script)
    if not remote:
        return output / "ranking.json"
    copy = output / "experiment-input.csv"
    shutil.copyfile(source, copy)
    uploads = []
    container_ids = set()
    try:
        for path in (script, copy):
            uploads.append(api.file(path, "user_data"))
        result = api.response(
            "Use Code Interpreter to execute the attached grid_analysis.py on experiment-input.csv. "
            "Save the resulting heatmap.png and ranking.json in /mnt/data. You may use runpy or import the attached "
            "script. Link to both generated files in the final answer. Report the top configuration.",
            tools=[{"type": "code_interpreter", "container": {"type": "auto", "file_ids": uploads}}],
            tool_choice={"type": "code_interpreter"}, max_tool_calls=3, tokens=2200,
        )
        write_text(output / "remote-summary.txt", output_text(result))
        container_ids.update(item["container_id"] for item in result["output"]
                             if item["type"] == "code_interpreter_call")
        seen = set()
        for citation in annotations(result):
            if citation["type"] != "container_file_citation":
                continue
            filename = Path(citation["filename"]).name
            if filename not in {"ranking.json", "heatmap.png"} or filename in seen:
                continue
            container_id, identity = citation["container_id"], citation["file_id"]
            container_ids.add(container_id)
            response = api.request("GET", f"/containers/{container_id}/files/{identity}/content")
            (output / f"remote-{filename}").write_bytes(response.content)
            seen.add(filename)
        if seen != {"ranking.json", "heatmap.png"}:
            raise RuntimeError("The hosted run did not return both required artifact citations.")
        remote_ranking = json.loads((output / "remote-ranking.json").read_text(encoding="utf-8"))
        if remote_ranking != expected:
            raise RuntimeError("Hosted ranking disagrees with the local calculation.")
        from PIL import Image
        with Image.open(output / "remote-heatmap.png") as image:
            image.verify()
        return output / "remote-ranking.json"
    finally:
        failed = []
        for path in [f"/containers/{identity}" for identity in container_ids] + [f"/files/{identity}" for identity in uploads]:
            try:
                api.request("DELETE", path)
            except Exception as exc:
                failed.append({"resource": path, "error": type(exc).__name__})
        if failed:
            write_json(output / "cleanup.json", failed)


def benchmark_cases(path, count=None):
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not 1 <= len(cases) <= 100:
        raise ValueError("Provide a JSON array of 1–100 cases.")
    if count is not None and not 1 <= count <= len(cases):
        raise ValueError("Count must be positive and no larger than the dataset.")
    for row in cases:
        if any(not isinstance(row.get(key), str) or not row[key] for key in ("id", "category", "prompt", "expected")):
            raise ValueError("Each case requires nonempty id, category, prompt, and expected strings.")
        if len(row["id"]) > 48 or ":" in row["id"] or len(row["prompt"]) > 12_000:
            raise ValueError("Case ID or prompt exceeds the supported limits.")
    if len({row["id"] for row in cases}) != len(cases):
        raise ValueError("Benchmark IDs must be unique.")
    return cases[:count] if count is not None else cases


def batch_submit(api, cases_path, count):
    cases = benchmark_cases(cases_path, count)
    output_dir = api.out / "benchmark"
    jobs_path = output_dir / "jobs.json"
    if jobs_path.exists():
        raise FileExistsError("This output already has a Batch manifest. Collect it or select a fresh --out path.")
    jobs = []
    for model in (SOL, ASTRA):
        records = [
            {"custom_id": row["id"], "method": "POST", "url": "/v1/responses",
             "body": {"model": model, "input": [
                 {"role": "developer", "content": "Return only the requested exact answer."},
                 {"role": "user", "content": row["prompt"]},
             ], "max_output_tokens": 1000, "store": False}}
            for row in cases
        ]
        path = write_text(output_dir / (model + ".jsonl"), "".join(json.dumps(record) + "\n" for record in records))
        file_id = api.file(path, "batch")
        jobs.append({"model": model, "file_id": file_id, "batch_id": None})
        write_json(jobs_path, {"cases": cases, "jobs": jobs})
        job = api.json("POST", "/batches", json={
            "input_file_id": file_id, "endpoint": "/v1/responses", "completion_window": "24h",
        })
        jobs[-1]["batch_id"] = job["id"]
        write_json(jobs_path, {"cases": cases, "jobs": jobs})
    return jobs_path


def clean_answer(value):
    return " ".join(value.strip().casefold().split())


def score_batch(cases, rows):
    expected = {row["id"]: row for row in cases}
    observed = {}
    for row in rows:
        identity = row["custom_id"]
        if identity not in expected or identity in observed:
            raise ValueError(f"Invalid or duplicate Batch row: {identity}")
        response = row.get("response") or {}
        body = response.get("body") or {}
        if row.get("error") or response.get("status_code") != 200 or body.get("status") != "completed":
            observed[identity] = {"status": "error"}
        else:
            answer = output_text(body)
            observed[identity] = {
                "status": "scored", "answer": answer,
                "pass": clean_answer(answer) == clean_answer(expected[identity]["expected"]),
                "estimated_usd": model_cost(body.get("model"), body.get("usage"), batch=True),
            }
    return {row["id"]: observed.get(row["id"], {"status": "missing"}) for row in cases}


def batch_collect(api, jobs_path):
    manifest = json.loads(jobs_path.read_text(encoding="utf-8"))
    cases = manifest["cases"]
    scores = {}
    for job in manifest["jobs"]:
        if not job["batch_id"]:
            scores[job["model"]] = {"status": "submission_unconfirmed"}
            continue
        status = api.json("GET", "/batches/" + job["batch_id"])
        report = {"status": status["status"], "request_counts": status.get("request_counts")}
        rows = []
        for field in ("output_file_id", "error_file_id"):
            if identity := status.get(field):
                content = api.request("GET", f"/files/{identity}/content").text
                write_text(api.out / "benchmark" / f"{job['model']}-{field}.jsonl", content)
                rows.extend(json.loads(line) for line in content.splitlines() if line.strip())
        if rows or status["status"] == "completed":
            report["scores"] = score_batch(cases, rows)
            checked = [row for row in report["scores"].values() if row["status"] == "scored"]
            report["accuracy_all_cases"] = sum(row["pass"] for row in checked) / len(cases)
            costs = [row["estimated_usd"] for row in checked]
            report["estimated_scored_cost_usd"] = sum(costs) if checked and None not in costs else None
        scores[job["model"]] = report
    sol = scores.get(SOL, {}).get("scores", {})
    astra = scores.get(ASTRA, {}).get("scores", {})
    categories = defaultdict(lambda: {"both_scored": 0, "astra_only_passed": 0, "sol_only_passed": 0})
    for case in cases:
        a, b = sol.get(case["id"], {}), astra.get(case["id"], {})
        if a.get("status") == b.get("status") == "scored":
            stat = categories[case["category"]]
            stat["both_scored"] += 1
            stat["astra_only_passed"] += int(b["pass"] and not a["pass"])
            stat["sol_only_passed"] += int(a["pass"] and not b["pass"])
    return write_json(api.out / "benchmark" / "scorecard.json", {"models": scores, "by_category": dict(categories)})
