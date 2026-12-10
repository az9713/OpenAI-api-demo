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

The agent session's JSON Schema format now sends the two documented fields, `type` and `schema`. Session input event handling now accepts an empty HTTP 202 response. The local suite passed after these changes and exercises both request shapes. The corrected live agent paths still need a rerun.
