# OpenAI API stress-test harness

[HTML scorecard](report.html) &middot; [Offline test receipt](offline-tests.txt) &middot;
[Scrubbed result data](public-results.json)

This harness extends the ten demos and the earlier [scale benchmark](../showcase/README.md).
It uses synthetic data, deterministic fixture IDs, a local spending ledger, and reproducible case-level scores.

See the [Coverage Wave 1 results and receipts](evidence/coverage-wave-1/README.md).

## Current status

The Windows execution environment reports direct network access disabled and a managed proxy active.
Its effective allowed hosts omit api.openai.com. No paid or unpaid API probe was attempted in this pass.
Offline tests used in-process mock HTTP for the two agent workflows. They do not establish that
the service accepts these requests or that live sessions complete. Earlier live benchmark receipts
remain in the showcase report.

The hosted arm uses an OpenAI-hosted environment and the existing session helper, while both
arms call the same local read-only account tool. The tool injects transient errors, stale records,
duplicate debit rows and unknown accounts. No external accounts are modified.
The model must obtain the correct answer and call the tool at least once. Cleanup status
and call counts are recorded. This checks duplicate records, not write-side idempotency.

## Reproduce the offline checks

~~~powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p test_api_stress.py -v
python -m api_stress plan
python -m api_stress report
~~~

## Run on an approved runner

Use one output directory throughout a run. Keep the OpenAI key in the local environment
or local .env. Supply the verified remaining credit in dollars as the same immutable
starting allocation on subsequent commands. The following examples use 40.00 as an
illustrative balance.

~~~powershell
$credit = "40.00"
python -m api_stress run agents --cases 1 --verified-remaining $credit
python -m api_stress run lifecycle --cases 1 --verified-remaining $credit
python -m api_stress batch-submit --tag pilot --cases 5 --verified-remaining $credit
python -m api_stress batch-collect --tag pilot --verified-remaining $credit
python -m api_stress run retrieval --cases 1 --verified-remaining $credit
python -m api_stress run image --cases 1 --verified-remaining $credit
python -m api_stress run audio --cases 1 --verified-remaining $credit
python -m api_stress report
~~~

Case IDs already recorded are skipped. Increase --start for a disjoint wave. On an
unexpected error, the runner writes a case receipt and returns an error code. Check
private receipts, provider objects, and billing before attempting a retry. The Batch
collector shows job state, and only grades terminal job files. A missing result counts
against its scheduled denominator.

## Evidence and limitations

- Agents compares hosted sessions with direct Responses tool orchestration. The Responses arm
  sends tool outputs and prior model items back explicitly. The hosted arm submits the turn
  and call IDs with the tool result and verifies deletion in the local session state.
- Lifecycle checks conversation recall and deletion, benign moderation, HTTP SSE framing and
  completion, and acceptance of a cancellation request for a standalone Batch. Terminal cancellation,
  reconnects and webhook replay still need dedicated checks. Multipart Uploads checks ordered
  parts, exact round-trip bytes, and cleanup.
- Reasoning compares Sol and Astra on the same generated exact-answer problems in normal requests
  or paired Batch jobs. Replication uses a disjoint fixture index range. Confidence-based escalation
  remains unimplemented.
- Retrieval compares full context, direct Embeddings retrieval, and hosted File Search.
  It scores the exact answer and dated evidence filename, including explicit abstention cases.
- Images generates and edits a shape card and uses a model to judge preservation.
  An independent image oracle and human review remain separate from that score.
- Audio synthesizes a question, adds deterministic PCM noise, transcribes, solves, synthesizes
  the answer, and transcribes again. The pass condition checks the exact rational
  value at both points. Live transport stays an explicit coverage gap.
- Fine-tuning, hosted Evals, and organization administration remain outside the executable
  harness.

The ledger splits the starting credit across tracks. Standard text charges are estimated
from reported tokens at uncached rates. The ledger keeps reserves for unpriced audio,
image generation, vector storage, hosted sessions, and unresolved jobs. A reserve is
a planning estimate, not a billing guarantee. Reconcile against the billing dashboard
before scaling or starting a new allocation. The ledger does not reconcile all spend
types automatically. This pass did not verify or use the remaining credit.

Raw payloads, request identifiers, fixture media and lifecycle records from live work
are saved in the run's private subdirectory. The public result file contains only
allowlisted scores, error types and usage summaries. Do not publish the private folder.

## API examples

~~~python
# Responses arm: return the tool result as a new input item.
{"type": "function_call_output", "call_id": call_id, "output": json.dumps(result)}
~~~

~~~python
# Hosted arm: mark the tool result with its session turn and call.
{"type": "agent.session.input.tool_result", "turn_id": turn_id,
 "call_id": call_id, "success": True, "output": json.dumps(result)}
~~~

See the [OpenAI API reference](https://developers.openai.com/api/reference/overview)
and [pricing](https://developers.openai.com/api/docs/pricing) for current contracts and rates.

