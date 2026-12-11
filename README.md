# OpenAI API Demo

Ten runnable prototypes for exploring OpenAI APIs on a $100 credit budget. Projects share a small Python command-line runner. Tutor-in-a-Box has a local browser interface.

Browse the [GitHub Pages index of tests and reports](https://az9713.github.io/OpenAI-api-demo/reports.html).

## Start here

From the project directory in PowerShell, use Python 3.11 or later. Project 4 accepts uncompressed PCM WAV directly and can use FFmpeg to convert other audio. Install the declared dependencies in a project-specific environment if they are missing.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m openai_api_lab fixtures lab-output/fixtures
.\.venv\Scripts\python.exe -m openai_api_lab analyst lab-output/fixtures/grid.csv --local
```

Set `OPENAI_API_KEY` in a local `.env` file. The file is ignored by Git. Use `--env-file PATH` to select a file outside this directory. The runner uses the official API and provides a model-list connectivity check.

The examples below use `python`. Use `.\.venv\Scripts\python.exe` if you created the environment above. Run only the prototypes you intend to exercise. Aside from `fixtures`, `doctor`, and `analyst --local`, the commands can make billable API calls.

## Scale experiments

The [API stress-test harness](api_stress/README.md) covers paired hosted Agents and Responses tool calls, API lifecycle tests, and reasoning, retrieval, image, and audio experiments. See the [HTML scorecard](api_stress/report.html) for coverage and evidence.

The [OpenAI API credit campaign](https://az9713.github.io/OpenAI-api-demo/api_stress/evidence/credit-campaign/index.html) publishes the four capped experiments with case results, API receipts, and reproduction steps.

The [scale experiment guide](showcase/README.md) covers Batch workflow reliability, automated live voice testing, and paired 3D camera evaluation. The [run report](showcase/report.md) links to reproducible tests and public receipts.

## The ten projects

| # | Project | Default result | Revised ceiling |
|---|---|---|---:|
| 1 | Timestamped deep-dive writer | Structured JSON and HTML with timestamp evidence | $4 |
| 2 | Archive search | Embeddings versus hosted File Search with recall and abstention checks | $6 |
| 3 | AI release evidence | Baseline and an agent with up to two evidence requests, plus citation URL checks | $10 |
| 4 | Audio-to-chapters | Transcript segments, chapters, and a spoken MP3 brief | $6 |
| 5 | 3D vision lab | Single, fixed, and agent-selected view scores on procedural 3D fixtures | $10 |
| 6 | Experiment analyst | Reproducible script, ranked CSV configurations, heatmap, and hosted agreement check | $7 |
| 7 | Wildlife storyboard | Local gallery of image generations and reference edits | $10 |
| 8 | Tutor-in-a-Box | WebRTC microphone lesson, delegated SymPy calculation, and downloadable session log | $12 |
| 9 | Hosted repository maintenance | Downloaded, locally validated index patch plus a follow-up on the same session | $14 |
| 10 | Sol versus Astra benchmark | Two asynchronous Batch jobs and a paired scorecard | $9 |
| | **Reserve** | A second iteration on the strongest experiment | **$12** |

The ceilings are planning allocations. Use an enforced project spending limit in the API dashboard when available, and check the actual balance and expiration. `usage.jsonl` records request latency, returned usage and estimated **text model** cost where the model rates are known. Image and audio billing, containers, hosted tools and storage can add to the estimate. Batch collection reports token cost for scored responses. Verify the API dashboard for actual charges.

## Windows live checks

Run these commands in PowerShell from the checkout. Use the virtual environment's Python executable if you installed dependencies there.

```powershell
python windows_checks.py doctor
python windows_checks.py smoke
python windows_checks.py voice
```

`doctor` checks connectivity before the smoke run makes billable calls. `smoke` runs a small fixture for each applicable workflow and writes `windows-checks.json` plus per-check logs. Run the printed `collect` command after Batch completes. The voice workflow starts a localhost server on a free port and prints the address to open. For audio input, the runner can generate a synthetic Windows speech sample when SAPI is accessible. You can also pass `--recording PATH`.

## Run individual prototypes

```powershell
python -m openai_api_lab doctor
python -m openai_api_lab deep-dive lab-output/fixtures/transcript.txt
python -m openai_api_lab archive lab-output/fixtures/archive lab-output/fixtures/archive-questions.json
python -m openai_api_lab evidence lab-output/fixtures/claims.txt --count 1
python -m openai_api_lab audio path/to/recording.wav --max-minutes 10
python -m openai_api_lab vision --count 1
python -m openai_api_lab analyst lab-output/fixtures/grid.csv
python -m openai_api_lab storyboard --count 2
python -m openai_api_lab tutor
python -m openai_api_lab maintain lab-output/fixtures/repo
python -m openai_api_lab batch-submit lab-output/fixtures/benchmark.json --count 10
python -m openai_api_lab batch-collect lab-output/benchmark/jobs.json
```

- **1. Deep Dive.** Use lines such as `[00:32] The speaker introduces the method.` Optionally add `--source URL` to generate timestamp links. Confirm that each cited passage actually supports its takeaway. Invalid IDs and unsorted timestamps fail locally.
- **2. Archive.** Supply up to 25 flat HTML, Markdown, or text reports with distinct base names. The evaluation JSON is an array of `{"query":".","expected":"file.txt"}` cases. Set `expected` to null for questions outside the corpus. `--mode local` uses OpenAI embeddings and local ranking. Full mode also runs hosted File Search and deletes its uploaded resources after use. Cleanup exceptions appear in `archive-cleanup.json`.
- **3. Evidence.** One claim per line, up to five per run. `--mode baseline` exercises Responses web search only. Review the search citations for primary-source support and inspect `uncorrelated_urls` for links the agent did not retrieve.
- **4. Audio.** Use recordings you can share with the API. Chapter timestamps correspond to input chunk boundaries. Chunks are up to 30 seconds and can be shorter to fit the upload limit. The generated fixture tone is for decoding tests and contains no speech. The Windows smoke runner can produce a separate synthetic speech recording. Disclose synthetic narration if sharing the MP3.
- **5. Vision.** Use `--count 12` for the full procedural fixture. The geometry varies by case and angle. The material cases probe whether numeric roughness is identifiable without a calibrated lighting setup. The fixed policy uses front, rear, and top. The agent gets the front and at most two more renders. The resulting accuracy is a fixture-specific measurement.
- **6. Analyst.** The CSV must contain `temperature,soft_weight,accuracy`. Repeated cells are averaged, missing cells remain blank, and the original accuracy units are preserved. The interpreter runs the same script and the runner compares its output with the local ranking. Use `--local` for a credit-free analysis.
- **7. Storyboard.** `--count 6` renders the full shot list. The first image becomes the reference for subsequent edits. Optionally provide `--reference PATH` and `--mask PATH` for a localized edit on the first shot. Use the gallery to inspect identity, composition, and lighting consistency.
- **8. Tutor.** Open the address printed by the server. To choose a specific port, pass `--port 8766` to the tutor or Windows voice command. Allow microphone access and ask for gamma at 0.8c. Then explain the reference frame and try a different speed. The server ends the call after three minutes and permits up to five backend calculations. Use **Save session log** to inspect transcript timing and delegation events. The log stays local until you share it.
- **9. Maintenance.** The hosted agent receives a bounded fixture and publishes an index and validation text. The runner verifies that every expected HTML link appears exactly once and builds a patch locally. It sends a review follow-up before deleting the hosted session. The lab does not write to a repository remote.
- **10. Batch.** Submission writes a persistent manifest. Collect with the same output directory. A queued manifest can be collected repeatedly. Use a fresh output directory for a separate 100-case run after the 10-case smoke test. The bundled cases are intentionally simple. Replace them with hand-graded real failure cases to make a routing decision. The report counts missing and failed rows against total accuracy.

`--out lab-output/my-run` before the subcommand separates runs. Check whether a Batch submission completed before submitting again after an ambiguous network error. For manual cleanup, inspect IDs in the manifest or the corresponding cleanup record.

## Tests and open issues

Open the [tests and results guide on GitHub Pages](https://az9713.github.io/OpenAI-api-demo/tests.html) for a walkthrough of all ten live workflows and thirteen local tests. The guide pairs annotated API calls with the observed results and links to the assertions in source. See [VERIFICATION.md](VERIFICATION.md) for the verification summary and [evidence/](evidence/) for scrubbed receipts and sample outputs.

