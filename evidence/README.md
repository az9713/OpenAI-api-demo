# Verification evidence

| Artifact | What it records |
|---|---|
| [unit-tests.txt](unit-tests.txt) | Captured output from the Python suite. API responses are mocked. |
| [local-checks.json](local-checks.json) | Receipt for the local render, Windows speech, runner, and JavaScript checks. |
| [browser-smoke.txt](browser-smoke.txt) | Recorded result of the Chrome tutor check with simulated microphone and WebRTC events and mocked API responses. |
| [api-connectivity.txt](api-connectivity.txt) | A connection attempt from the development terminal. No API response was received. |
| [live-windows-smoke.md](live-windows-smoke.md) | Outcome of the first authenticated Windows smoke run and the two agent fixes it prompted. |
| [live/results.json](live/results.json) | Redacted results for all ten live workflows, including the missed vision label and both Batch scores. |
| [live/](live/) | Scrubbed voice transcript and screenshot, audio output, model results, preview images, heatmap, and generated patch. |
| [local-analysis/](local-analysis/) | Ranking and heatmap generated from the synthetic grid, with the standalone analysis script and CSV. |

The published suite covers all ten project paths with local execution and mocked API responses. The [HTML guide](../tests.html) pairs each workflow with an API snippet and its live outcome. The public receipts omit credentials, local paths, provider resource identifiers, absolute session timestamps, and off-topic personal transcript content.
