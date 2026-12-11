# OpenAI API scale experiment report

The strongest result so far is a measured reduction in cost from supplying relevant rows before a model call. The voice harness passed its simulated protocol checks. The 3D experiment confirmed supplemental image delivery and collected a small paired sample.

| Experiment | Live coverage | Status |
| --- | --- | --- |
| Workflow reliability | Both 12-request pilot jobs and all 1,080 held-out Astra requests collected | Sol reported 1,073 of 1,080 complete. Its output file was pending at this snapshot. |
| Automated Tutor-in-a-Box | Six synthetic speech inputs prepared. Backend usage recorded. | The automated review blocked full browser and WebSocket live validation. Zero completed live session receipts. |
| 3DAEL camera evaluation | Image delivery confirmed for both models. Four pilot pairs and eight held-out pairs scored. | Partial. The live benchmark used procedural proxy geometry. The external 3DAEL scene collection was outside the completed live sample. |

## Workflow reliability

Astra got 344 of 360 scheduled held-out requests correct in every arm. The outcome requires a correct answer and at least one allowed citation. All 24 pilot responses across both models passed.

| Astra held-out workflow | Correct | Estimated API cost | Cost per correct response |
| --- | ---: | ---: | ---: |
| Direct, full ledger | 344/360 | $2.620782 | $0.007619 |
| Local lookup, reduced ledger | 344/360 | $0.750152 | $0.002181 |
| Lookup with independent ID verification | 344/360 | $0.843640 | $0.002452 |

Lookup cost about **71% less** than direct prompting at the same aggregate score. Independent verification cost about 68% less than direct prompting. Equal totals do not establish equivalence across new tasks or guarantee that each arm passed the same cases. This synthetic experiment compared fixed application workflows with deterministic retrieval. It did not test whether a free-running agent chooses the right tool.

The [case receipts](evidence/batch-cases.csv) contain one row per collected result. The [full summary](evidence/run-summary.json) retains per-task breakdowns, scheduled and completed counts, and cost estimates. The Sol job was already submitted. Collect it with the original run manifest and output directory to avoid paying for a new submission.

## Automated Tutor-in-a-Box

The offline test replaces the WebSocket with a scripted protocol peer. It checks PCM send events, incoming audio and transcript handling, close confirmation, the symbolic oracle, and saved receipts. This covers the harness behavior with controlled events. End-to-end latency, answer quality, concurrency, and voice billing still need a completed live test.

Automated approval review rejected the browser and WebSocket runs after flagging traffic to dc.services.visualstudio.com, an unexpected telemetry destination. The payload and source of that telemetry were not verified. The browser run left synthetic WAV inputs and a usage log. The WebSocket run left synthetic PCM inputs and TTS/backend usage logs. No partial session was scored as a live pass.

## 3DAEL camera evaluation

Sol read marker 7394 and Astra read marker 5082 from the respective supplementary images. Test images were supplied as normal Responses inputs. Each scored pair had the same final image count for both methods.

| Held-out model | Scored pairs | Active correct | Fixed correct |
| --- | ---: | ---: | ---: |
| GPT-6.2 Sol | 5 | 3 | 3 |
| GPT-6.2 Astra | 3 | 2 | 3 |

The sample is too small to infer a camera strategy advantage. The larger run was interrupted after automated review flagged unexpected telemetry. An earlier build also reused reservation IDs across several pilot and held-out cases. The harness now includes the output subdirectory in vision reservation IDs and accepts a starting case index for disjoint fixtures. Failed and unfinished pairs were excluded from the paired score. The JSON includes explicit recorded failures, per-case decisions, camera selections, and abstentions.

## Test evidence and costs

| Local test | Behavior verified |
| --- | --- |
| SQLite allowance | Duplicate and over-cap reservations are rejected across connection instances. Settled costs release unused allowance. |
| Fixture pairing | Model conditions receive the same case identifiers and the prompts omit expected answers. |
| Batch grading | The scorer handles missing results, rejects duplicate IDs, and rejects unrelated evidence. |
| Vision | The renderer builds the inputs and the scorer counts matched and discordant pairs. |
| Live usage formula | Server-reported active and paused seconds map to the configured voice rates. |
| Voice protocol | A mocked WebSocket exercises audio, transcripts, close, the oracle, and evidence saving. |

All six passed on Windows. See the [test receipt](evidence/offline-tests.txt) and [reproduction guide](README.md) for commands and API snippets.

| Allowance ledger | Observed usage estimate | Unsettled reservation |
| --- | ---: | ---: |
| Workflow reliability | $4.303149 | $7.467404 |
| 3DAEL camera evaluation | $0.247326 | $0.751800 |
| Automated Tutor-in-a-Box | $0.000284 | $0.300120 |
| Total | $4.550759 | $8.519324 |

The ledger estimates usage from available receipts. It omits charges whose usage has yet to be reconciled. Reserved amounts are conservative estimates. Account credit and exact charges come from the OpenAI billing dashboard. The $95 allowance was not consumed.

The public receipts omit provider IDs and local paths. The private archive contains the available input and output files, partial receipts, images, synthetic audio, usage logs, ledger, and a SHA-256 inventory. There was no human speech in the new test sessions.

