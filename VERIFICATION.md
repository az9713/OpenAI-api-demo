# Verification and open issues

Local verification used Python 3.13 on Windows.

## What passed

- **13 Python tests** cover all ten projects using mocked OpenAI responses and local execution. They exercise timestamp validation and HTML escaping, archive cleanup, evidence URL checks, audio chunking with FFmpeg and with native PCM decoding, agent tool results with image content, hosted ranking reconciliation, storyboard edit requests, symbolic voice delegation, patch validation and session follow-up, and Batch status and scoring.
- **Local analysis ran through the command line** on the bundled synthetic distillation grid. The top row was temperature **4**, soft-label weight **0.4**, and mean accuracy **78** in the fixture's units. The output includes the standalone plotting script and PNG heatmap.
- **Chrome passed a 390 px viewport smoke test** using simulated microphone and WebRTC events and mocked upstream API responses. The test exercised start, transcript display, a delegated calculation of gamma at 0.8c, download of the session log, and hangup. The browser reported no JavaScript errors.
- **The tutor selected a free localhost port** while another socket was listening and served the lesson at the address printed in the terminal.
- **Python compilation and JavaScript syntax checks passed.**
- **The test guide rendered at desktop and mobile widths.** All seven images loaded, all code excerpts passed syntax parsing, and section controls worked. The local link check found all ten workflow sections and all thirteen test descriptions.

During verification, a Batch test's duplicate-row fixture was missing its expected answer. I repaired the fixture and confirmed the duplicate check runs. The agent client now extracts the final-answer message instead of feeding commentary into the JSON decoder. The browser transcript now separates successive user turns before passing text for a calculation.

## What still needs verification

| Issue | Evidence and impact | What resolves it |
|---|---|---|
| OpenAI API connectivity | The first development-terminal check failed at DNS. A later run from regular Windows PowerShell authenticated and fetched its model list. | Use a terminal with HTTPS access to `api.openai.com` for live checks. |
| Live workflow and quality results | All ten workflows ran against the live API, including audio transcription, speech synthesis, and the browser microphone session. Both Batch models passed the single smoke case. The active vision workflow wrote a report and saved extra renders, but its label was `indeterminate` against an `intact` fixture. | Inspect the [vision receipt](evidence/live/vision-report.json) and run a larger labeled vision benchmark to establish accuracy. |
| Real project inputs | Fixtures are synthetic. The tone fixture is for testing FFmpeg. The Windows runner also generates a separate SAPI speech sample when available. The visual benchmark uses procedural scenes. The benchmark's fixture tasks are too simple to set a production model routing rule. | For a real workload, select transcripts, recordings you can upload, archive reports, and an experiment CSV. Add labeled vision cases and graded model failures. |
| Fresh dependency install | The test run used dependencies already available in the workspace. The system Python also has unrelated dependency conflicts. | Use a fresh project virtual environment when package-index access is available. The dependency list is included. |

No key file is included in the package. A connection error alone does not establish that the key is wrong.

The [test walkthrough](tests.html) explains the API calls and assertions. The [evidence index](evidence/README.md) describes how each receipt was produced.
