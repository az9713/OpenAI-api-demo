# Seven OpenAI API projects, explained

This walkthrough explains what each endpoint contributed, how the harness scored its output, and how to verify the result from GitHub. It describes the **completion run**, then points back to the earlier Batch benchmark where relevant. The code blocks are shortened from the linked source. Fixture calculations are reproducible locally.

**Completion run** recorded **96 passes across 116 scored rows** on GitHub Actions. A row can be a model answer, a local oracle result, or a simulated routing decision. Several rows can come from one fixture. The workflow recorded no technical case errors. The accompanying offline test log shows 36 discovered, 35 passed, and one skipped because FFmpeg was unavailable. The file-audio benchmark uses PCM WAV and did run. [Actions job and artifact](https://github.com/az9713/OpenAI-api-demo/actions/runs/48732300328) · [Case-level JSON and budget](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json) · [Offline receipt](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/offline-tests.txt) · [Original HTML scorecard](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/report.html)

## 1. Hosted Agents versus Responses tool calling

**API roles.** Hosted Agents manages an agent session, tracks its turns, and reports pending tool calls. Python still owns the invoice tool and submits a tool-result event tied to the correct turn and call. In the Responses arm, Python explicitly retains the conversation trajectory and sends the model output and tool result back in a new request. The hosted environment is OpenAI-hosted. The invoice writes are synthetic and occur in memory in the test process. [Hosted session reference](https://developers.openai.com/api/reference/resources/beta/subresources/agents/subresources/sessions/methods/create) · [Function calling](https://developers.openai.com/api/docs/guides/function-calling)

~~~python
# Hosted session. The event binds an application result to one tool call.
{
    "type": "agent.session.input.tool_result",
    "turn_id": turn_id,
    "call_id": call_id,
    "success": True,
    "output": json.dumps(tool_result),
}

# Responses. Retain the returned model items and append a function result.
history = [*history, *response["output"]]
history.append({
    "type": "function_call_output",
    "call_id": call_id,
    "output": json.dumps(tool_result),
})
~~~

**Test.** Each arm receives the same four invoices and instructions. The Python tool injects an initial timeout, a partial read, a stale cache response, or a timeout after a write has already happened. A write is allowed only after a current invoice was read and the ID and amount match. The application indexes writes by request ID, so replaying that same ID cannot add a second debit. The pass predicate requires the model to return the exact amount and the fixture to contain one correct write. Call counts let the reader inspect extra calls. A correct final amount plus one write is the predicate. It does not independently certify that the model acknowledged every retried operation.

~~~python
known = args["request_id"] in self.writes
self.writes.setdefault(args["request_id"], args["amount"])
if self.fault == "duplicate" and not known:
    return {"error": "timeout_after_commit", "retryable": True}
~~~

**Result.** Both arms passed **4/4**. The test verifies recovery in a small simulated application. The Python tool's idempotency key is what prevents a duplicate write. Treating the model as the idempotency mechanism would be a different design. The four cases do not establish equivalent reliability at scale. [Fault injection and scoring](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/completion.py#L36-L84) · [Two agent loops](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/agents_lifecycle.py#L43-L101) · [Agent receipts](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json#L1-L83)

## 2. Sol versus Astra on harder exact-answer reasoning

**API roles.** Responses accepts the question and a JSON schema. The answer is a string so fractions can retain exact precision. Structured Outputs constrains the response shape. The local oracle checks the mathematics. The earlier experiment put independent Responses requests in JSONL for Batch, then matched returned results by custom ID. The harder comparison made individual Responses requests for both models on each question, which lets the same run evaluate a hypothetical routing policy. [Responses reference](https://developers.openai.com/api/reference/resources/responses/methods/create) · [Batch guide](https://developers.openai.com/api/docs/guides/batch)

~~~python
# The local exact-answer predicate accepts equivalent fractions.
correct = Fraction(candidate["answer"]) == Fraction(case.answer)

# The experiment runs both models. This evaluates which one a policy would use.
escalate = predictions[SOL][1] < 80
chosen = ASTRA if escalate else SOL
~~~

The harder fixtures include conditional selection from a three-color urn and a qubit with a probabilistic X gate after a Hadamard. For the urn, conditioning on exactly two green balls leaves three draws from the red/blue population. The oracle divides the count of two-red/one-blue and three-red combinations by the total three-draw combinations. This makes the comparison exact even if the response expresses the ratio with a different denominator.

**Result.** The earlier Batch set tied at **20/20 each**. On the main harder set, Sol scored **12/12** and Astra **6/12**. Sol's confidence was never below 80, so the router made **zero escalations**. Its projected score and estimated cost were therefore Sol's. The experiment paid for both model outputs and provides no evidence about whether an escalation helps on a low-confidence case. The run tests the chosen models and settings on these fixtures, with no sweep over reasoning-effort settings. [Reasoning generator and scoring](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/completion.py#L86-L117) · [Batch implementation](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/reason_batch.py) · [Earlier Batch scores](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/coverage-wave-1/README.md) · [Completion results](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/README.md#confidence-routing)

## 3. Conflicting-source retrieval

Each question has two documents for the target permit and eight distractors from four neighboring permits. The 2026 document supersedes its 2025 counterpart for the as-of date. Two questions ask for a renewal fee absent from the corpus. The expected output in those cases is the literal string UNKNOWN with an empty source.

| Arm | What the model receives | Evidence that counts | Passed |
| --- | --- | --- | ---: |
| Full context | All ten named documents inline in Responses | Exact source filename, or empty for UNKNOWN | 6/8 |
| Direct Embeddings | The top four documents selected by local cosine similarity after POST /embeddings | Same filename rule as full context | 8/8 |
| Hosted File Search | A Responses tool searches the ten documents uploaded with Files into a Vector Store. The tool is forced and can return up to five results. | Exact source filename plus a matching file annotation when a source is expected | 3/8 |

The hosted evidence requirement is stricter. Its end-to-end score therefore cannot isolate retrieval recall or rank it on the same citation criterion as the other arms. The files and test Vector Store are deleted after each case where cleanup succeeds. [File Search guide](https://developers.openai.com/api/docs/guides/tools-file-search) · [Retrieval implementation](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/experiments.py#L38-L115)

~~~python
evidence = (
    value["source"] == reference
    and (
        arm != "hosted" or not reference
        or any(item.get("filename") == reference for item in annotations(result))
    )
)
answer_correct = value["answer"].strip().upper() == case.answer
passed = answer_correct and evidence
~~~

### Why full context scored 6/8

Both failed rows had the **correct source field and a failed answer comparison**. Neither was an abstention case. Since full context supplied every file, neither failure resulted from a retrieval stage omitting the required document. The evaluator requires the stripped string to equal the expected number exactly, so an erroneous value and a correct value with extra units would both fail. The public receipt does not include the raw answer string. It cannot distinguish a date-selection error, an extraction error, or a formatting mismatch. The old values below are fixture distractors, not observed model answers.

| Failed row | Question and expected value | Correct source | Older conflicting value | Receipt |
| --- | --- | --- | ---: | --- |
| retrieval-00090 | Validity for permit-00090 as of Dec 1, 2026. Expected 44 days, output string 44. | permit-00090-2026.txt | 69 days | [answer false, evidence true](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json#L327-L335) |
| retrieval-00096 | Same question for permit-00096. Expected 50 days, output string 50. | permit-00096-2026.txt | 75 days | [answer false, evidence true](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json#L471-L479) |

This separation is useful in practice. A correct citation field does not establish that the value in the answer agrees with the document. For this synthetic dataset, a stronger evaluator would retain normalized and raw answer fields and independently extract the number from the cited sentence. [Deterministic permit fixtures](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/cases.py#L100-L116)

## 4. Image generation, editing, and visual judging

**API roles.** POST /images/generations makes a PNG with a red shape on the left and black star on the right. POST /images/edits sends that PNG as multipart data and requests a blue replacement while preserving the other objects and layout. Responses receives both images and asks a model whether all requested constraints hold. A local Pillow check independently counts red and blue pixels in the left half. A separate local generator draws four labeled bars with known heights, then asks Responses to identify the tallest. [Image API guide](https://developers.openai.com/api/docs/guides/image-generation) · [Generation, edit and vision request code](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/experiments.py#L187-L209)

~~~python
# Exact chart answer comes from the locally generated heights.
expected = str(values.index(max(values)) + 1)

# Deterministic pixel predicate for the left-side edit.
color_pass = red > 50 and blue > 50 and red_after < red / 3
~~~

**Result.** The vision model approved **3/3** edits. The color predicate independently passed **3/3**, and the chart oracle passed **4/4**. The independent edit check covers color and approximate location. Shape identity and star preservation were judged by the model in this run. The public archive keeps the scores. Generated before/after PNGs stayed in the workflow's private output directory and were not in the uploaded artifact. [Local oracles](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/completion.py#L119-L147) · [Image result rows](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json#L520-L580)

## 5. Audio robustness and the 5/8 result

**API roles.** POST /audio/speech turns a synthetic written question into WAV at the requested speed. Local Python adds deterministic PCM noise and rebuilds the WAV frame length when needed. POST /audio/transcriptions turns that noisy question into text. Responses solves the resulting text. Speech reads the answer aloud, Transcription reads it back, and a second Responses call extracts the fraction from that transcript. A local Fraction comparison grades both checkpoints. This is the file-based HTTPS fallback from the plan. [Speech API guide](https://developers.openai.com/api/docs/guides/text-to-speech) · [Transcription guide](https://developers.openai.com/api/docs/guides/transcription) · [Audio code](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/experiments.py#L118-L178)

~~~python
prompt_wav = noise_wav(synth(meter, key, case.question, speed=speed), index)
heard = transcribe(meter, heard_key, prompt_wav)
answer = unpack(output_text(meter.response("audio", solve_key, solve_body)))
# The workflow speaks this answer, transcribes the WAV, then extracts a fraction.
solve_correct = rational_correct(answer, case.answer)
spoken_correct = rational_correct(heard_answer, case.answer)
passed = solve_correct and spoken_correct
~~~

Both flags compare against the original fixture oracle. The second flag does not compare with the solver's own answer. If the solver calculated the wrong fraction and the later audio stages faithfully preserved it, both flags would still be false. Therefore the three double failures do not prove that answer audio corrupted correct math.

| Requested speed | Noise amplitude in PCM units | Question family in this run | Passed |
| ---: | ---: | --- | ---: |
| 0.75× | 0 | Drawing without replacement | 2/2 |
| 1.00× | 130 | Hadamard measurement | 2/2 |
| 1.30× | 390 | Relativistic velocity addition | 1/2 |
| 1.60× | 1,300 | Conditional coin probability | 0/2 |

Speed, noise, and question family were all selected by the case index modulo four. They are **confounded**. The scores describe four combined conditions on two items each. They cannot tell us whether faster speech, stronger noise, or the mathematical question family drove the failures. The noise is added to the question WAV. Speed is requested for both the question WAV and the spoken answer.

| Failed row | Reconstructed input | Exact answer | Receipt |
| --- | --- | --- | --- |
| reason-00142 | Combine speeds 2/37 c and 17/41 c in the same direction using relativistic velocity addition. | 237/517 | [solver false, read-back false](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json#L595-L603) |
| reason-00143 | Exactly two heads in 21 fair tosses conditional on at least one head. | 30/299593 | [solver false, read-back false](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json#L603-L611) |
| reason-00147 | Exactly two heads in 10 fair tosses conditional on at least one head. | 15/341 | [solver false, read-back false](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json#L635-L643) |

The earliest recorded failure is the solved-answer checkpoint. It combines question synthesis, noise, transcription, and model reasoning, so it cannot locate the underlying failure within that chain. The public artifact omits intermediate transcripts and audio. A diagnostic follow-up could cross all speeds and noise amplitudes on the **same questions**, check the numeric tokens in the question transcript, run a text-only control, and compare answer read-back against both the solver output and the oracle. [Question generator and exact math](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/cases.py#L17-L53) · [Speed-to-fixture mapping](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/completion.py#L163-L175)

**Earlier audio failure was different.** Wave #1 hit a local WAV-header exception before any audio case was scored. The fix wrote the actual PCM frame count into the new header, and a separate retry passed all four original cases. The completion run's three wrong-answer cases finished the pipeline. [Wave #1 diagnosis](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/coverage-wave-1/README.md) · [Audio retry HTML and receipts](https://github.com/az9713/OpenAI-api-demo/tree/main/api_stress/evidence/audio-retry)

## 6. API lifecycle and failure checks

| Check | API sequence | What qualified as a pass |
| --- | --- | --- |
| Conversation state | Create a Conversation, issue two Responses tied to it, delete the Conversation | The second response recovers the exact code from the first exchange. |
| Moderation | POST /moderations with two benign examples | Two results and neither is flagged. This is a benign-input smoke check. |
| HTTP streaming | POST /responses with stream true and parse the server-sent events | At least one text delta and one completed event. This test parses a buffered stream receipt. |
| Batch cancellation acceptance | Upload JSONL, create a Batch, POST its cancel route | The cancellation response reports cancelling or cancelled. |
| Multipart upload | Create an Upload, send two parts, complete using ordered part IDs, download via Files and delete | The fetched bytes exactly match the concatenation of the two inputs. |
| Terminal Batch cancellation | Submit a separate cancellation fixture and poll GET /batches/{id} | The runner observes cancelled. An accepted request alone is insufficient. |

~~~python
events = list(sse_events(response_bytes))
finished = [body for kind, body in events if kind == "response.completed"]
passed = len(finished) == 1 and any(kind == "response.output_text.delta"
                                   for kind, _ in events)
~~~

**Result.** All **6/6** passed. The run verifies terminal cancellation for one fixture, plus real upload completion and byte-for-byte retrieval. It does not exercise SSE reconnects or webhook delivery/replay. [Lifecycle implementation](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/agents_lifecycle.py#L123-L242) · [Terminal polling](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/completion.py#L149-L160) · [Streaming guide](https://developers.openai.com/api/docs/guides/streaming-responses) · [Lifecycle receipts](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json)

## 7. Independent replication

The completion run applies the same Responses schema, oracle and confidence threshold to eight separate deterministic fixture indices. This tests fresh samples from the same two harder problem families. The exact model judges are Python formulas. The run uses the replication option in the project plan. It did not submit a fine-tuning job or a hosted Evals run.

~~~python
# Original learned-model evaluations and the replication use disjoint indices.
("reasoning",   lambda m, i: routed(m, i, "reasoning"),   range(840, 852))
("replication", lambda m, i: routed(m, i, "replication"), range(1900, 1908))
~~~

**Result.** Sol scored **8/8** and Astra **4/8** on replication. The same direction as the main set repeated on these samples. It is evidence within these fixture families, with too few cases to generalize to arbitrary physics, logic, or reasoning settings. No case escalated in replication either. [Run design](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/completion.py#L163-L175) · [Replication receipts](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json#L695-L900)

## Reading the receipts and cost ledger

In the JSON file, inspect **track**, **case**, and **arm** before comparing scores. Read **passed** alongside each available component flag. For comparing model cost, **cost_micros** is measured in millionths of a US dollar. The routing row estimates the subset of calls that a deployed policy would select. Summing the routing rows together with both model rows would double-count those calls.

The ledger recorded **$0.179534** in text estimates, plus **$0.172968** in separately identifiable hosted model text estimates, for **$0.352502** in identified text usage estimates. **$9.196032** in local reservations overlap some of those hosted estimates and also cover unsettled or unpriced operations. Reservations are not provider debits. The receipts do not establish the exact total charge or credit balance. [Budget object in the case receipt](https://github.com/az9713/OpenAI-api-demo/blob/main/api_stress/evidence/project-completion/public-results.json) · [Measurement and reservations code](https://github.com/az9713/OpenAI-api-demo/blob/3351c08381163882d841dca2f5d5ce48cccd4b54/api_stress/transport.py)

For reproduction, the final job installs the repo dependencies, runs offline tests, and invokes the completion harness with explicit live mode. The final job uploads scrubbed artifacts only. Raw stdout payloads, generated media, and individual upstream request bodies are not included in the public evidence package. Running the live command again sends new billable requests. [Workflow](https://github.com/az9713/OpenAI-api-demo/blob/main/.github/workflows/openai-api-completion.yml)

~~~powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m api_stress.completion --live --out lab-output/completion
~~~

## What's next

The two high-information improvements are a retrieval grader that separates **value**, **format**, and **claim-to-source agreement**, and a crossed audio experiment that can distinguish transcription errors from reasoning errors. Those would make the next set of receipts explain failures as well as count them.
