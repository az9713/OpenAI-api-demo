
# OpenAI API credit campaign results

[Open the detailed report on GitHub Pages](https://az9713.github.io/OpenAI-api-demo/api_stress/evidence/credit-campaign/index.html) or review the [source, setup, and reproduction instructions](../../CREDIT-CAMPAIGN.md).

All four GitHub Actions jobs completed. On each job, 40 offline tests passed and one legacy FFmpeg-dependent test was skipped. The live audio campaign used Python WAV processing. The results include 1,871 scrubbed HTTP receipts. Batch case results also preserve the per-item status, score, and measured cost where available.

| Track | Main finding | Cap | Metered estimate | Unsettled reservation |
| --- | --- | ---: | ---: | ---: |
| Reasoning | Sol 638/640, Astra 639/640. Sol reported 100% confidence on both misses and the router escalated zero cases. | $30 | $2.421295 | $0 |
| Retrieval | All three methods returned the exact answer and declared source 240/240. Full context and Embeddings passed 240/240 under the strict rule. File Search passed 80/240 because the scorer found no matching filename in the native citation metadata for the 160 answerable cases. | $25 | $6.355250 | $0.106 |
| Media | Speech passed 22/24 in clean conditions and 10/24 with input noise. Charts passed 36/36. All 18 edited pairs passed the vision judge and the pixel-color check. | $20 | $0.233184 | $17.10 |
| Agents | Hosted 10/12, Responses 12/12. Both hosted failures had exactly one correct write and failed the final answer check. All hosted sessions were deleted. | $15 | $0.050580 | $12.00 |
| **Total** | | **$90** | **$9.060309** | **$29.206** |

The metered column estimates text and any priced tool calls from returned usage. Reservations hold budget for unpriced activity, including audio, images and hosted sessions. Billing can differ from these values because of cached input rates and usage the ledger could not settle. The campaign held $4.85 outside the four allocations.

The File Search results distinguish search from citation wiring. The expected file appeared in the retrieved results on all 160 answerable cases. The filename the model wrote in the JSON also matched each answer key. The retained results establish that the matching annotation check failed. They do not distinguish absent annotations from an annotation payload whose shape did not supply the expected filename. Before treating native annotations as production evidence, test the output mode and verify exactly which citation fields are returned.

The speech results distinguish initial transcription and solving from preservation of the answer during readback. The clean-text control passed every question. Two otherwise correct answers changed during readback. One lost a minus sign and one read back a denominator of 5081 instead of 50081. All image edits passed, so this run provides no estimate of defect-detection sensitivity on intentionally bad edits.

- [Reasoning results and receipts](reasoning/)
- [Retrieval results and receipts](retrieval/)
- [Audio and vision results and receipts](media/)
- [Agent results and receipts](agents/)
- [Original GitHub Actions run and artifacts](https://github.com/az9713/OpenAI-api-demo/actions/runs/48773990667)
