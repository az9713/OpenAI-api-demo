# OpenAI API scale experiments

These three experiments extend the [ten API demos](../README.md). See the [run report](report.md), the [machine-readable summary](evidence/run-summary.json), and the [test suite](../tests/test_showcase.py).

| Experiment | OpenAI APIs | Question | Run allowance |
| --- | --- | --- | ---: |
| Workflow reliability | Files, Batch, Responses structured outputs | Does deterministic retrieval reduce token cost while preserving answer and citation accuracy? | $40 |
| Automated Tutor-in-a-Box | Speech synthesis, GPT Live over WebSocket, Responses | Can scripted learners exercise speech, delegated computation, and graceful shutdown without a person at the microphone? | $30 |
| 3DAEL camera evaluation | Responses with image inputs and structured outputs | Does selecting cameras improve classification at the same final image count? | $25 |

## Run locally

Use Python 3.11 or later. The live run used Python 3.13 on Windows. Install from the repository root. Put your OpenAI API key in a local environment variable or in the ignored .env file. The commands use the model IDs listed in core.py. Your project needs access to those models and APIs.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p test_showcase.py -v
python -m showcase batch-plan
python -m showcase status
~~~

Planning and unit tests make no OpenAI requests. Explicitly pass --live for API operations. Use the same output directory for every command in a run. The default is lab-output/scale. To use a different directory, insert --out PATH before the subcommand. Each directory has a separate SQLite allowance ledger. These limits cover the harness's modeled charges for that ledger. Check official usage for actual billing, shared-project charges, and any difference in current rates. Failed or interrupted operations can leave a reservation pending. Inspect the saved receipts before retrying. Preserve the run directory, especially the Batch job manifest.

## Workflow reliability

The generator creates a deterministic 180-row synthetic ledger for each case. Four task types cover sums, counts, latest status, and maximum priority. Each case runs under three conditions. Direct includes the full table. Lookup narrows the table by a local filter. Verified cross-checks the retrieved IDs against an independently built index. Each arm still asks the model for a structured answer and evidence IDs. The comparison isolates context packaging and query logic in an agent-style workflow. The benchmark uses application-controlled retrieval, so it does not measure agent tool selection.

~~~python
{"custom_id": case_key, "method": "POST", "url": "/v1/responses",
 "body": {"model": model, "input": prompt,
          "text": {"format": {"type": "json_schema", "name": "audit_answer",
                              "strict": True, "schema": answer_schema}}}}
~~~

One JSONL input file per model is uploaded with Batch purpose. A Batch job runs that file against Responses. Collection joins output rows by custom ID, checks the answer locally, and requires at least one citation and no IDs outside the selected group. Citation completeness and whether each citation proves the answer are outside this metric. Failed or missing rows stay in the scheduled denominator. Each held-out fixture is repeated twice, so report request-level accuracy and treat the underlying 180 cases as the independent units for statistical inference.

~~~powershell
python -m showcase --live batch-submit
python -m showcase --live batch-collect
python -m showcase batch-plan --tag heldout --start 4 --cases 180 --repeats 2
python -m showcase --live batch-submit --tag heldout --start 4 --cases 180 --repeats 2
python -m showcase --live batch-collect --tag heldout
~~~

Run collection again after jobs reach a terminal state. Each job has a 24-hour completion window. The benchmark saves input JSONL, job manifests, output/error JSONL, usage logs, and scored results. See the [Batch API guide](https://developers.openai.com/api/docs/guides/batch).

## Automated Tutor-in-a-Box

Six synthetic prompts cover conceptual and quantitative parts of special relativity. Speech synthesis supplies the learner audio. The runner sends PCM frames to GPT Live, captures the audio and transcript, and handles delegations with a Responses backend and SymPy. The test checks transcripts exist, audio starts, a requested symbolic answer matches the oracle, and the server confirms session closure. It also records latency and reported usage fields. A conceptual answer can pass the transport checks even if its teaching quality is weak. Assess conceptual correctness and quality separately before making claims about tutoring.

~~~python
await websocket.send(json.dumps({
    "type": "session.input_audio.append",
    "audio": base64.b64encode(pcm_frame).decode(),
}))
~~~

~~~powershell
python -m showcase --live voice --sessions 1 --start 1 --turns 2 --workers 1
~~~

This test uses the [OpenAI voice WebSocket protocol](https://developers.openai.com/api/docs/guides/voice-websockets?api=live). The original browser and WebRTC demo remains available through the existing [tutor instructions](../README.md). The automated runner saves synthetic input PCM, response WAV when received, transcript and scoring JSON, and a timestamped event log. No human microphone or FFmpeg is required for the automated path.

## 3DAEL active cameras

Built-in fixtures are locally rendered cuboids with known defect labels, seeded camera-relative rotations, and lighting variation. A material question tests whether the judge abstains when images cannot establish numeric roughness. First, an image-only marker canary confirms the selected models can see extra inputs. Then the fixed arm gets front, rear, and top views. The active arm receives the front view and selects two supplemental views in successive model calls. The final scoring request in both arms has exactly three images. The selector has extra API calls, so compare cost separately from final view count.

~~~python
content = [
    {"type": "input_text", "text": "Camera: rear."},
    image_input(rear_png),
]
~~~

~~~powershell
python -m showcase --live vision-canary
python -m showcase --live vision --cases 4 --workers 1
python -m showcase --live vision --start 4 --cases 48 --workers 3
~~~

For actual [3DAEL](https://github.com/az9713/3dael) artifacts, render each mesh or scene from front, rear, side, and top with stable settings. Have a reviewer assign a ground-truth label and optionally a specific question. Store the four PNGs below the manifest's directory. A manifest is a JSON array with entries like the following.

~~~json
[
  {
    "id": "scene-001",
    "label": "missing_face",
    "images": {
      "front": "scene-001/front.png",
      "rear": "scene-001/rear.png",
      "side": "scene-001/side.png",
      "top": "scene-001/top.png"
    }
  }
]
~~~

Supported labels are intact, missing_face, detached_part, and indeterminate. Before introducing new defect categories, update both the schema and the oracle. Run with --manifest PATH. Report matched pairs, discordant pairs, abstentions, image delivery, and failures. A successful canary exercises ordinary Responses image delivery. The same test does not validate attachments through hosted agent tools.

## Keep and publish evidence

Keep the full run directory privately. Files from the provider may contain request identifiers. Generated fixtures and speech prompts are synthetic. Public evidence includes redacted outcomes and usage estimates and omits request identifiers, secrets, local paths, and raw logs. The output directories from earlier runs are recorded in the report. The current 3DAEL CLI places generated fixtures and scored cases under vision-geometry or vision-corpus.

