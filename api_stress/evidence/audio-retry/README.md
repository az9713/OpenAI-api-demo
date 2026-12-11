# Audio retry for Coverage Wave 1

[GitHub Actions run](https://github.com/az9713/OpenAI-api-demo/actions/runs/48728605991) &middot; [HTML report](report.html) &middot; [Scrubbed receipts](public-results.json) &middot; [Offline test receipt](offline-tests.txt)

This run retried only the four audio cases that stopped before scoring in [Coverage Wave 1](../coverage-wave-1/README.md). The corrected WAV reader accepted the provider's placeholder frame count and rebuilt a header from the PCM frames it actually read.

| Case | Noise condition | Exact solution | Exact answer after speech and transcription |
| --- | --- | --- | --- |
| reason-00010 | 2 | Pass | Pass |
| reason-00011 | 3 | Pass | Pass |
| reason-00012 | 0 | Pass | Pass |
| reason-00013 | 1 | Pass | Pass |

All four cases completed end to end. The eight speech requests, eight transcription requests, and eight Responses requests all returned HTTP 200. The 12 offline harness checks, including the streaming-WAV regression, passed on GitHub Actions.

## Credit reconciliation

The Responses receipts report token usage estimated at **$0.004150**. The ledger held **$0.720000** in reservations for the 16 speech and transcription requests. Those reservations are local planning amounts. The audio API receipts did not contain a settled dollar amount. The **$0.95** audio allocation was a local ceiling. The exact total credit debit for this retry remains unverified.

The HTML report and JSON receipt are the scrubbed outputs produced by the workflow. The original Wave 1 report remains the record of that run.
