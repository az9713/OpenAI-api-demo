# First live Windows smoke run

The model-list check authenticated successfully. The outcomes below are from the runner's report and per-check logs. Paths and API resource identifiers have been removed.

| Check | Outcome |
|---|---|
| Timestamped deep-dive | Passed and produced HTML. |
| Archive search | Passed. |
| AI release evidence | A baseline response completed. Agent session creation rejected an unknown parameter. |
| Audio-to-chapters | Skipped because no usable recording was available to the smoke runner. |
| 3D vision | Baseline responses completed. Agent session creation rejected an unknown parameter. |
| Experiment analyst | Passed, including retrieving the hosted analysis outputs. |
| Wildlife storyboard | Passed, including one image generation and one image edit. |
| Voice tutor | Pending a manual microphone check. |
| Hosted repository maintenance | The first turn produced an index patch and validation artifact. The follow-up received HTTP 202 and the client attempted to decode the empty response. |
| Batch benchmark | Both jobs were submitted. Collection is pending. |

The agent session's JSON Schema format now sends the two documented fields, `type` and `schema`. Session input event handling now accepts an empty HTTP 202 response. The local suite exercises both request shapes.

## Live follow-up

| Check | Outcome |
|---|---|
| AI release evidence | Passed and wrote the agent's evidence report. |
| 3D vision | Completed and saved the requested camera views and report. The prediction was `indeterminate` and the known label was `intact`, giving 0 correct of 1. The model reported that it could not inspect the extra views. [Vision report](live/vision-report.json) |
| Hosted repository maintenance | Passed and saved the index patch, validation output, and follow-up review. |
| Batch benchmark | Both jobs completed. Sol and Astra each passed the one scored smoke case. |
| Audio-to-chapters | Passed live with the PCM WAV fallback. Transcription and speech synthesis both returned successful responses. Verified one nonempty transcript segment, one chapter, and a decodable 155,520-byte MP3. |
| Voice tutor | The microphone connected and the tutor gave the expected factor 5/3 at 0.8c. [Scrubbed log](live/voice-session-scrubbed.json) · [Scrubbed screenshot](live/voice-tutor-scrubbed.png) |

[Redacted result summary](live/results.json) · [API test walkthrough](../tests.html)
