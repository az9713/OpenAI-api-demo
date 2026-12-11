"""Public report generated solely from allowlisted benchmark fields."""
from collections import defaultdict
from html import escape

COVERAGE = (
    ("Hosted Agents sessions and tools", "agents", "Hosted and Responses arms use the same bounded lookup fixture."),
    ("Responses tool calling", "agents", "Full input history retained between tool calls."),
    ("Responses reasoning and structured outputs", "reasoning", "Exact rational answers graded locally."),
    ("Embeddings / Files / Vector Stores / File Search", "retrieval", "Version selection and exact file citations."),
    ("Images generation and editing / Responses vision", "image", "Model-judged edit preservation. Human validation remains separate."),
    ("Speech / Transcriptions", "audio", "Synthetic WAV input and output with exact answer checks."),
    ("Conversations / Moderation / HTTP SSE", "lifecycle", "State recall, benign moderation smoke, buffered SSE receipt."),
    ("Batch cancellation", "lifecycle", "Cancel request acceptance. Terminal cancellation is a separate check."),
    ("GPT Live / Realtime", "", "Blocked in this runtime. Existing prior voice harness remains available."),
    ("Multipart Uploads / Files", "lifecycle", "Complete an ordered two-part upload, compare downloaded bytes and clean up."),
    ("Webhooks", "", "No live implementation in this pass."),
    ("Fine-tuning / hosted Evals / Administration", "", "No live implementation in this pass."),
)
PUBLISH_FIELDS = (
    "track", "case", "arm", "fault", "passed", "calls", "cleanup", "cost_micros",
    "observed_text_cost_micros", "answer_correct", "evidence_correct", "solve_correct",
    "spoken_correct", "error_type",
)


def sanitized(rows):
    # Callers construct all these fields from authored fixture IDs and fixed enums.
    return [{k: v for k, v in row.items() if k in PUBLISH_FIELDS} for row in rows]


def render(rows, ledger, offline_tests, path):
    groups = defaultdict(lambda: [0, 0])
    for row in sanitized(rows):
        totals = groups[(row["track"], row["arm"])]
        totals[0] += 1
        totals[1] += row["passed"]

    def htmlrow(values):
        return "<tr>" + "".join("<td>" + escape(str(v)) + "</td>" for v in values) + "</tr>"

    coverage = "".join(htmlrow((surface, "Live results below" if track and any(
        group[0] == track for group in groups) else "No live receipt", notes))
        for surface, track, notes in COVERAGE)
    results = "".join(htmlrow((*group, *counts)) for group, counts in sorted(groups.items()))
    budgets = "".join(htmlrow((name, f'{v["observed_token_cost_usd"]:.6f}',
                                f'{v["unsettled_upper_estimate_usd"]:.6f}'))
                      for name, v in sorted(ledger.items()))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>OpenAI API stress tests</title>
<style>
:root{{color-scheme:dark;background:#111722;color:#e6edf7;font:16px/1.6 system-ui}}
body{{margin:2.5rem auto;padding:0 1.4rem;max-width:72rem}}
h1,h2{{line-height:1.2}} h2{{margin-top:2rem}} a{{color:#99c8ff}}
table{{width:100%;border-collapse:collapse;margin:.8rem 0 1.4rem}}
th,td{{text-align:left;padding:.55rem;vertical-align:top;border-bottom:1px solid #40506a}}
th{{background:#223048}} p{{max-width:74ch}} code{{color:#bcdbff}}
</style></head><body><main>
<h1>OpenAI API stress tests</h1>
<p>{escape(offline_tests)}</p>
<p>{'The table contains live run receipts.' if groups else 'No new live requests or charges were recorded. The managed Windows runner lacks an approved route to api.openai.com.'}</p>
<h2>API coverage</h2><table><thead><tr><th>API surface</th><th>Evidence</th><th>Check</th></tr></thead>
<tbody>{coverage}</tbody></table>
<h2>Live case results</h2>
<table><thead><tr><th>Track</th><th>Arm</th><th>Recorded cases</th><th>Passed</th></tr></thead>
<tbody>{results or '<tr><td colspan="4">No live case results</td></tr>'}</tbody></table>
<h2>Spend ledger</h2>
<table><thead><tr><th>Track</th><th>Estimated observed USD</th><th>Unsettled reserve USD</th></tr></thead>
<tbody>{budgets or '<tr><td colspan="3">No billable requests in this run</td></tr>'}</tbody></table>
<p>Reservations and token-rate estimates are local bookkeeping. Provider billing is authoritative.
Raw API receipts stay private. See the <a href="README.md">reproduction guide</a>.</p>
</main></body></html>
""", encoding="utf-8")

