# OpenAI API project completion

[Actions run](https://github.com/az9713/OpenAI-api-demo/actions/runs/48732300328) &middot; [HTML report](report.html) &middot; [Scrubbed receipts](public-results.json) &middot; [Offline tests](offline-tests.txt)

This follow-up exercised the remaining reproducible tests for the seven projects. The [prior closeout](../coverage-closeout/README.md) retains the paired Batch comparison and previous coverage results.

GitHub Actions conclusion: success. Recorded result rows: 116. Passed rows: 96.

| Track | Arm | Recorded | Passed |
| --- | --- | ---: | ---: |
| agents | hosted | 4 | 4 |
| agents | responses | 4 | 4 |
| audio | noise_0 | 2 | 2 |
| audio | noise_1 | 2 | 2 |
| audio | noise_2 | 2 | 1 |
| audio | noise_3 | 2 | 0 |
| image | independent_chart_oracle | 4 | 4 |
| image | independent_edit_color_oracle | 3 | 3 |
| image | model_judge | 3 | 3 |
| lifecycle | batch_cancel_acceptance | 1 | 1 |
| lifecycle | batch_terminal_cancelled | 1 | 1 |
| lifecycle | conversation | 1 | 1 |
| lifecycle | http_stream | 1 | 1 |
| lifecycle | moderation | 1 | 1 |
| lifecycle | multipart_upload | 1 | 1 |
| reasoning | confidence_router_direct | 12 | 12 |
| reasoning | gpt-6.2-astra | 12 | 6 |
| reasoning | gpt-6.2-sol | 12 | 12 |
| replication | confidence_router_direct | 8 | 8 |
| replication | gpt-6.2-astra | 8 | 4 |
| replication | gpt-6.2-sol | 8 | 8 |
| retrieval | direct_embeddings | 8 | 8 |
| retrieval | full_context | 8 | 6 |
| retrieval | hosted | 8 | 3 |

## Confidence routing

Reasoning routed 0/12 cases to Astra. Routing scored 12/12 at an estimated USD 0.011518. Always using Astra scored 6/12 at an estimated USD 0.062712.

Replication routed 0/8 cases to Astra. Routing scored 8/8 at an estimated USD 0.007322. Always using Astra scored 4/8 at an estimated USD 0.042048.


## Credit

The ledger records **USD 0.179534** in text estimates, and hosted receipts separately report **USD 0.172968** in identifiable model text estimates. Together these identify **USD 0.352502** in estimated text usage.
Local unsettled reservations total USD 9.196032. The hosted text estimates overlap their corresponding reservations. Media, hosted environment and storage charges can be absent from the token estimates. The settled credit debit requires provider billing.

## Interpretation

- Agent writes affect only a synthetic in-memory ledger. The duplicate-request case simulates losing a reply after a write, and the fixture records the amount at most once.
- The routing comparison evaluates both models on every scored fixture. Router costs represent which calls a deployed threshold would have selected. The benchmark pays for both calls.
- The edit oracle checks the requested color change on the left. It does not independently check every geometric or layout property. The chart test has an exact generated answer.
- File-based audio uses four requested speech speeds and four noise conditions. It covers the approved HTTPS fallback. GPT Live and Realtime transport remain unverified.
- The lifecycle check records Batch cancellation's observed terminal status or the last status by the polling deadline. Webhook delivery requires a separate receiver and was conditional in the plan.
- The final allocation uses independent replication, the alternative to hosted training and Evals in the plan.


## What the results establish

The two models tied on the earlier rational-answer Batch set. On the harder follow-up, Sol passed 20 of 20 across the main and replication sets while Astra passed 10 of 20. With the preselected threshold, every case stayed on Sol. This evaluates a router that made zero escalations on these fixtures. It does not show that escalation improves outcomes.

Direct Embeddings passed 8 of 8 conflicting-source cases. Full context passed 6 of 8 and File Search passed 3 of 8. The sample is small and task specific. The audio pipeline completed all eight cases, with five exact answers after the complete round trip. The faster speech speeds and higher noise levels were paired in this design, so the misses cannot isolate either effect.
