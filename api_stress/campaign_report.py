
"""Build the GitHub Pages report from the campaign's recorded cases and receipts."""
import argparse
from collections import Counter
import html
import json
from math import comb
from pathlib import Path
from statistics import median

TRACKS = ("reasoning", "retrieval", "media", "agents")
CAPS = {"reasoning": 30, "retrieval": 25, "media": 20, "agents": 15}

INTRO = {
    "reasoning": ("Paired physics and probability",
                  "Both models get the same 640 questions. The answer key uses exact Python fractions. "
                  "The routing simulation escalates a Sol answer with confidence below 80 or missing confidence. "
                  "Paired accuracy reflects shared questions, and routed cost is a simulation.",
                  'body = response_body(model, question, 1250)\n'
                  'line = {"custom_id": case.id, "method": "POST",\n'
                  '        "url": "/v1/responses", "body": body}\n'
                  'POST /files  (purpose=batch)\nPOST /batches  (completion_window=24h)'),
    "retrieval": ("Conflicting-source retrieval",
                  "Eighty synthetic permits have 2025 and 2026 versions. The same 240 questions cover current dates, "
                  "historical dates, and absent fees. To pass, a response needs the expected value and exact "
                  "source. Hosted File Search also has to emit a matching API citation when a source exists.",
                  'POST /embeddings  (documents and questions)\n'
                  'selected = sorted(docs, key=cosine_to_query, reverse=True)[:5]\n'
                  'file_search = {"type": "file_search", "vector_store_ids": [store],\n'
                  '               "max_num_results": 5}'),
    "media": ("Audio robustness and independent vision checks",
              "Each speech question is tested at both speaking rates and both noise amplitudes. "
              "The direct text control helps isolate errors introduced by the audio pipeline. "
              "A chart oracle knows the tallest bar at render time. For image edits the pixel oracle checks color "
              "while the vision model also checks shape and the star.",
              'wav = synth(meter, fixture_id, question, speed=speed)\n'
              'heard = transcribe(meter, fixture_id, noise_wav(wav, seed))\n'
              'answer = solve(meter, fixture_id, heard)\n'
              'POST /images/generations\nPOST /images/edits\nPOST /responses  (input_image)'),
    "agents": ("Hosted Agents and Responses recovery",
               "The two arms use identical invoice tools and independent copies of synthetic state. "
               "A timeout after writing simulates a lost acknowledgement. The same request ID must produce "
               "a duplicate acknowledgement and keep exactly one write.",
               'answer = execute(meter, case, fixture, rules=RULES, tools_manifest=TOOLS)\n'
               'confirmed = "timeout_after_commit" not in outcomes or "duplicate_ack" in outcomes\n'
               'passed = answer == expected and writes == 1 and confirmed'),
}


def esc(value):
    return html.escape(str(value), quote=True)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def table(headers, rows):
    head = "".join(f"<th scope=col>{esc(s)}</th>" for s in headers)
    body = "".join("<tr>"+"".join(f"<td>{esc(s)}</td>" for s in row)+"</tr>" for row in rows)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def rate(rows, key="passed"):
    values = [row[key] for row in rows if row.get(key) is not None]
    return f"{sum(values)}/{len(values)}" if values else "Unavailable"


def groups(rows, key):
    return sorted({row[key] for row in rows if key in row})


def analysis(track, rows, requests):
    if track == "reasoning":
        output = []
        for arm in groups(rows, "arm"):
            arms = [r for r in rows if r["arm"] == arm]
            costs = [r["cost_micros"] for r in arms if r.get("cost_micros") is not None]
            cost = f"${sum(costs)/1e6:.4f}" if len(costs) == len(arms) else "Incomplete"
            output.append((arm, rate(arms), cost, sum(r.get("escalated", False) for r in arms)))
        pairs = {}
        for row in rows:
            if row.get("arm", "").startswith("gpt-"):
                pairs.setdefault(row["case"], {})[row["arm"]] = row["passed"]
        wins = Counter(tuple(pair[arm] for arm in sorted(pair)) for pair in pairs.values() if len(pair)==2)
        a, b = wins[(True, False)], wins[(False, True)]
        p = min(1, 2*sum(comb(a+b, i) for i in range(min(a,b)+1))/2**(a+b))
        detail = f"<p>Astra-only correct {a}. Sol-only correct {b}. Exact paired McNemar p = {p:.4g}.</p>" if wins else ""
        misses = [(r["case"], r["arm"], r.get("expected"), r.get("answer"), r.get("confidence"))
                  for r in rows if r.get("expected") and not r.get("passed")]
        return table(("Arm", "Correct", "Metered or simulated Batch cost", "Escalations"), output)+detail+(
            "<h3>Incorrect model answers</h3>"+
            table(("Case", "Model", "Expected", "Returned", "Confidence"), misses[:40]) if misses else "")
    if track == "retrieval":
        output = []
        for arm in groups(rows, "arm"):
            for label, match in (("Current", range(0,80)), ("Historical", range(80,160)), ("Unanswerable", range(160,240))):
                found = [r for r in rows if r["arm"] == arm and r["case"].startswith("permit-query-")
                         and int(r["case"].rsplit("-", 1)[1]) in match]
                if found:
                    output.append((arm, label, rate(found), rate(found, "answer_correct"), rate(found, "source_correct"),
                                   rate(found, "gold_in_retrieved"), rate(found, "gold_in_file_citations")))
        misses = []
        for arm in groups(rows, "arm"):
            failed = [r for r in rows if r["arm"] == arm and r.get("passed") is False]
            counts = Counter()
            for row in failed:
                if row.get("error_type"):
                    counts["API or parsing error"] += 1
                elif row.get("gold_in_retrieved") is False:
                    counts["Expected file absent from selected context"] += 1
                elif not row.get("answer_correct"):
                    counts["Wrong answer or abstention"] += 1
                elif not row.get("source_correct"):
                    counts["Wrong or missing filename"] += 1
                else:
                    counts["Missing API citation"] += 1
            misses.extend((arm, reason, count) for reason, count in sorted(counts.items()))
        summary = table(("Arm", "Question type", "Strict pass", "Value", "Filename",
                         "Gold in context or results", "Gold citation"), output)
        latency = []
        for arm in ("full_context", "embeddings", "file_search"):
            calls = [r for r in requests if r["endpoint"] == "/responses" and r["status"] == 200 and
                     r["case_or_operation"].endswith("-"+arm)]
            counts = [r["usage"]["input_tokens"] for r in calls if "input_tokens" in r["usage"]]
            if calls:
                latency.append((arm, len(calls), f"{median(r['seconds'] for r in calls):.3f}",
                                median(counts) if counts else "Unavailable"))
        return summary+("<h3>Failed checks</h3>"+table(("Arm", "First failing check", "Cases"), misses) if misses else "")+(
            "<h3>Successful Responses calls</h3><p>Timings and input tokens are per call. "
            "Corpus indexing and embedding requests are recorded separately.</p>"+
            table(("Arm", "Calls", "Median seconds", "Median input tokens"), latency) if latency else "")
    if track == "media":
        output = []
        audio = [r for r in rows if "noise_amplitude" in r]
        for speed in groups(audio, "speed"):
            for noise in groups(audio, "noise_amplitude"):
                subset = [r for r in audio if r["speed"] == speed and r["noise_amplitude"] == noise]
                output.append((speed, noise, rate(subset, "text_control_correct"), rate(subset, "solver_correct"),
                               rate(subset, "readback_matches_solver"), rate(subset)))
        image = [r for r in rows if r.get("arm") in {"model_judge", "independent_edit_color_oracle",
                                                   "independent_chart_oracle", "chart", "editing"}]
        misses = []
        for row in audio:
            if row["passed"] or row.get("error_type"):
                continue
            if not row.get("text_control_correct"):
                stage = "Clean text control also failed"
            elif not row.get("solver_correct"):
                stage = "Solver returned a wrong answer after transcription"
            else:
                stage = "Correct solver answer changed during spoken readback"
            misses.append((row["case"], row["speed"], row["noise_amplitude"], row["expected"],
                           row["solver"], row["readback"], stage))
        return table(("Speed", "Noise", "Text control", "From transcript", "Readback preserved", "Full pass"), output)+(
            "<h3>Speech misses</h3>"+table(("Case", "Speed", "Noise", "Expected", "Solved", "Readback", "Observation"),
                                           misses) if misses else "")+table(
            ("Vision check", "Pass"), [(arm, rate([r for r in image if r["arm"] == arm])) for arm in groups(image, "arm")])
    output = []
    for arm in groups(rows, "arm"):
        for fault in groups(rows, "fault"):
            subset = [r for r in rows if r["arm"] == arm and r.get("fault") == fault]
            if subset:
                output.append((arm, fault, rate(subset), median([r["tool_calls"] for r in subset]),
                               median([r["seconds"] for r in subset]), sum(r["writes"] > 1 for r in subset)))
    misses = []
    for row in rows:
        if row.get("passed") is False:
            trace = ", ".join(step["operation"]+": "+step["outcome"] for step in row.get("trace", []))
            misses.append((row["case"], row["arm"], row["fault"], row["writes"], trace))
    return table(("Arm", "Fault", "Pass", "Median tool calls", "Median seconds", "Multiple writes"), output)+(
        "<h3>Recovery cases with a failed final check</h3>"+
        table(("Case", "Arm", "Fault", "Writes", "Tool trace"), misses) if misses else "")


def render(folder, run_url):
    repository = run_url.split("/actions/runs/", 1)[0]
    overview = []
    sections = []
    for track in TRACKS:
        root = folder/track
        data = read(root/"results.json") if (root/"results.json").exists() else {}
        ledger = data.get("budget", {})
        receipt = read(root/"receipts.json") if (root/"receipts.json").exists() else {}
        rows = data.get("cases", [])
        faults = dict(Counter(r["error_type"] for r in rows if "error_type" in r))
        statuses = dict(Counter(str(r["status"]) for r in receipt.get("requests", [])))
        overview.append((track, CAPS[track], ledger.get("observed_token_cost_usd", "Unavailable"),
                         ledger.get("unsettled_upper_estimate_usd", "Unavailable"), len(receipt.get("requests", []))))
        result_tables = analysis(track, rows, receipt.get("requests", []))
        title, desc, code = INTRO[track]
        module = "reason" if track == "reasoning" else track
        source_url = f"{repository}/blob/main/api_stress/campaign_{module}.py"
        paths = ("results.json", "receipts.json", "offline-tests.log", "batch-progress.json")
        links = " · ".join(f'<a href="{track}/{name}">{name}</a>' for name in paths if (root/name).exists())
        sections.append(f'<section id="{track}"><h2>{title}</h2><p>{desc}</p>'
                        f'<pre><code>{esc(code)}</code></pre>'
                        f'<p><a href="{esc(source_url)}">Source code</a></p>{result_tables}'
                        f'<p>HTTP statuses {esc(statuses)}. Execution errors {esc(faults)}. '
                        f'Fatal errors {esc(data.get("fatal_error_types", []))}.</p><p>{links}</p></section>')
    available = [r for r in overview if isinstance(r[2], (int, float)) and isinstance(r[3], (int, float))]
    metered = sum(r[2] for r in available)
    held = sum(r[3] for r in available)
    scope = "across all four tracks" if len(available) == 4 else f"across {len(available)} available tracks"
    totals = f"<p><strong>${metered:.4f} metered</strong> and <strong>${held:.4f} unsettled</strong> {scope}.</p>"
    return """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenAI API credit campaign</title>
<style>
:root{color-scheme:dark;background:#10151d;color:#e5edf6;font:17px/1.5 system-ui}
body{margin:2.5rem auto;padding:0 1.25rem;max-width:1050px}h1{font-size:clamp(2rem,5vw,3rem);line-height:1.13}
h1,h2{color:#f8fafc}a{color:#8ed1ff}nav{display:flex;gap:1rem;flex-wrap:wrap;margin:1.5rem 0}
section{border-top:1px solid #3a4c60;margin-top:2.25rem;padding-top:.75rem}
.scroll,pre{overflow:auto;background:#182331;padding:.75rem;border-radius:8px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td,th{padding:.55rem .65rem;border-bottom:1px solid #3a4c60;text-align:left}
</style>
<body><h1>OpenAI API credit campaign</h1>
<p>Four live experiments with separate spending limits, exact or independent checks where possible,
and a scrubbed receipt for each recorded API call.</p>
<nav aria-label="Experiments">
<a href="#reasoning">Reasoning</a><a href="#retrieval">Retrieval</a><a href="#media">Audio and vision</a>
<a href="#agents">Agents</a></nav>
<h2>Credit accounting</h2>
<p>The campaign allocated $90 and held back $4.85. Metered estimates price observed quantities.
Unsettled reservations hold room for charges this harness cannot verify. The billing dashboard is the source for actual credit debits.</p>
"""+totals+table(("Track", "Cap in USD", "Metered in USD", "Unsettled in USD", "HTTP receipts"), overview)+(
        f'<p><a href="{esc(run_url)}">GitHub Actions run</a> · '
        f'<a href="{esc(repository)}/blob/main/api_stress/CREDIT-CAMPAIGN.md">Methods and reproduction</a></p>'
    )+"".join(sections)+"</body></html>\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("run_url")
    args = parser.parse_args()
    (args.folder/"index.html").write_text(render(args.folder, args.run_url), encoding="utf-8")


if __name__ == "__main__":
    main()
