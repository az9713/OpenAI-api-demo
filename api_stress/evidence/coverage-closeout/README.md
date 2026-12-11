# OpenAI API benchmark closeout

See the [single completion run and final results](../project-completion/README.md) for the remaining benchmark tests.

## Coverage Wave 1

[GitHub Actions run](https://github.com/az9713/OpenAI-api-demo/actions/runs/48726402883) &middot; [Scorecard](../coverage-wave-1/README.md)

| Track and arm | Result rows | Passed |
| --- | --- | --- |
| agents / hosted | 4 | 4 |
| agents / responses | 4 | 4 |
| image / model_judge | 3 | 3 |
| lifecycle / batch_cancel_acceptance | 1 | 1 |
| lifecycle / conversation | 1 | 1 |
| lifecycle / http_stream | 1 | 1 |
| lifecycle / moderation | 1 | 1 |
| lifecycle / multipart_upload | 1 | 1 |
| reasoning / batch-gpt-6.2-astra | 20 | 20 |
| reasoning / batch-gpt-6.2-sol | 20 | 20 |
| replication / gpt-6.2-astra | 4 | 4 |
| replication / gpt-6.2-sol | 4 | 4 |
| retrieval / direct_embeddings | 4 | 3 |
| retrieval / full_context | 4 | 4 |
| retrieval / hosted | 4 | 2 |

USD 0.078878 in ledger text estimates, USD 0.105722 in separate hosted text estimates, and USD 6.763016 in unsettled reservations.

## Audio retry

[GitHub Actions run](https://github.com/az9713/OpenAI-api-demo/actions/runs/48728605991) &middot; [Scorecard](../audio-retry/README.md)

| Track and arm | Result rows | Passed |
| --- | --- | --- |
| audio / noise_0 | 1 | 1 |
| audio / noise_1 | 1 | 1 |
| audio / noise_2 | 1 | 1 |
| audio / noise_3 | 1 | 1 |

USD 0.004150 in ledger text estimates, USD 0.000000 in separate hosted text estimates, and USD 0.720000 in unsettled reservations.

## Coverage run 2

[GitHub Actions run](https://github.com/az9713/OpenAI-api-demo/actions/runs/48729887046) &middot; [Scorecard](report.html)

| Track and arm | Result rows | Passed |
| --- | --- | --- |
| agents / hosted | 4 | 4 |
| agents / responses | 4 | 4 |
| audio / noise_0 | 1 | 1 |
| audio / noise_1 | 1 | 1 |
| audio / noise_2 | 1 | 1 |
| audio / noise_3 | 1 | 1 |
| image / model_judge | 3 | 3 |
| lifecycle / batch_cancel_acceptance | 1 | 1 |
| lifecycle / conversation | 1 | 1 |
| lifecycle / http_stream | 1 | 1 |
| lifecycle / moderation | 1 | 1 |
| lifecycle / multipart_upload | 1 | 1 |
| reasoning / batch-gpt-6.2-astra | 20 | 20 |
| reasoning / batch-gpt-6.2-sol | 20 | 20 |
| replication / gpt-6.2-astra | 4 | 4 |
| replication / gpt-6.2-sol | 4 | 4 |
| retrieval / direct_embeddings | 4 | 3 |
| retrieval / full_context | 4 | 3 |
| retrieval / hosted | 4 | 1 |

USD 0.082232 in ledger text estimates, USD 0.000000 in separate hosted text estimates, and USD 7.423016 in unsettled reservations.

## Coverage run 2 interpretation

GitHub conclusion is success. Batch status is gpt-6.2-astra completed, gpt-6.2-sol completed.

Both runs used coverage mode and started at fixture 10. Treat run 2 as a repeatability check. Its matching fixture IDs do not add new independent cases.

| Track | Left arm | Right arm | Matched | Left-only pass | Right-only pass | Exact paired p |
| --- | --- | --- | --- | --- | --- | --- |
| agents | hosted | responses | 4 | 0 | 0 | 1.000 |
| retrieval | full_context | direct_embeddings | 4 | 0 | 0 | 1.000 |
| retrieval | full_context | hosted | 4 | 2 | 0 | 0.500 |
| reasoning | batch-gpt-6.2-sol | batch-gpt-6.2-astra | 20 | 0 | 0 | 1.000 |

The comparisons are exploratory. A tie on these fixtures does not establish equivalence on other tasks.

## Credit reconciliation

Identifiable text estimates total USD 0.270982 across these three runs. The receipts also contain USD 14.906032 in unsettled reservations.

Hosted estimates overlap their local reservations. Unpriced image, audio and other operations may contribute additional charges. The exact credit debit requires provider billing. These totals exclude the earlier connectivity pilot and separate scale benchmarks.

## Coverage and open scope

| Project | Evaluated in this suite | Still outside this suite |
| --- | --- | --- |
| Agents | Synthetic lookups with transient errors, stale data, and duplicates. | External writes, side-effect deduplication, and real network timeouts. |
| Reasoning | Exact rational physics and logic through Batch. | Confidence-based routing and harder task families. |
| Retrieval | Full context, direct Embeddings, and File Search with dated source checks. | Generalization to a real document collection. |
| Images | Image generation, edits, and an automated visual judge. | Independent grading and actual 3DAEL scenes. |
| Audio | File-based speech, noisy input, transcription, and exact answer read-back. | Speed stress and live voice interruptions or reconnection. |
| Lifecycle | Conversations, Moderation, HTTP SSE, Batch cancel acceptance, and multipart Uploads. | Terminal cancellation, webhook replay, and streaming resumption. |
| Replication | Exact-answer comparisons on disjoint fixture IDs. | Optional hosted training and Evals. |

