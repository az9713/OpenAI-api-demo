
# OpenAI API credit campaign

The experiment limits are $30 for reasoning, $25 for retrieval, $20 for audio and vision, and $15 for agents. The $4.85 buffer from the $94.85 balance stays unallocated. Limits govern conservative local request reservations. The provider's Usage dashboard is authoritative for billed cost. Unsettled reservations cover usage the harness cannot price confidently.

| Track | Experimental design | API calls and scoring |
| --- | --- | --- |
| Reasoning | 640 paired procedural problems across conditional probability, qubit noise, and special relativity | Upload Responses JSONL to Files, submit two Batch jobs, and download results. Exact rational arithmetic supplies the answers. An offline routing simulation chooses Astra when Sol confidence is below 80 or absent. The simulation pays Sol first and includes Astra only when it would escalate. |
| Retrieval | 160 competing dated documents, 240 queries split equally between current, historical and unanswerable questions | Compare full-context Responses, Responses on Embeddings cosine top-five, and Responses with hosted File Search top-five. Separately score the value, declared filename, and File Search citation. Record whether the returned search set contained the expected document. |
| Audio and vision | 12 questions at two speeds and two noise levels, 18 fresh image edits, 36 labeled charts | Synthesize voices, transcribe, solve using Responses, synthesize and transcribe the reply, and parse it. A clean text control estimates solver difficulty. Compare vision inspection against a deterministic pixel-color check, then test chart reading against rendered ground truth. The edit pixel check covers color, while the model additionally checks shape and the star. |
| Agents | 12 paired synthetic invoice tasks, balanced among timeout, partial read, stale state and lost acknowledgement | Use hosted Agents sessions and a client-side Responses tool loop against equivalent synthetic tools. Score the exact amount, one write and an idempotent retry after a lost acknowledgement. Record trace, execution time and cleanup. |

## Reproduction

Install dependencies with pip, then run **python -m unittest discover -s tests -v** for free offline checks. To reproduce a paid track, set **OPENAI_API_KEY** privately and run **python -m api_stress.campaign --track reasoning --out campaign-reasoning --live**. Change the track name to **retrieval**, **media**, or **agents**. Start each execution in an empty output directory. Batch uses a 24-hour provider window with a two-hour collection deadline.

GitHub Actions runs the four tracks in parallel on independent runners. Each runs unit tests before its live step. The campaign workflow's initial push condition binds paid execution to a single parent commit and first attempt. Review caps and the billing balance before configuring a future campaign.

## Files

- **results.json** contains case-level scores, expected values where applicable, and the budget ledger.
- **receipts.json** includes each metered HTTP operation with a fixture label, endpoint template, status, elapsed time, and available token counters. Provider resource IDs, raw API responses, keys, and local paths stay private.
- **offline-tests.log** is the runner's unit-test output.
- **batch-progress.json** preserves results from each completed Batch job while the other is pending.

The held-out sets are procedural and reproducible. Measurements describe these fixture families. The speech tests use one synthetic voice and uniform noise, and the agent backend has synthetic state and synthetic writes.
