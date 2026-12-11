# OpenAI API Coverage Wave 1

[GitHub Actions run](https://github.com/az9713/OpenAI-api-demo/actions/runs/48726402883) &middot; [HTML scorecard](report.html) &middot; [Case results and usage ledger](public-results.json) &middot; [Wave status](wave-status.json) &middot; [Offline test receipt](offline-tests.txt)

The workflow completed with a failing exit code. The runner passed the offline checks and HTTPS preflight and both reasoning Batch jobs completed. The file-based audio track exited before scoring its first case because the downloaded WAV header used a placeholder frame count. Four audio cases were scheduled. None reached scoring.

| Track | Passed / scored | Finding |
| --- | ---: | --- |
| Hosted Agents and Responses tools | 8 / 8 | Each arm passed four paired cases. Both needed a second call for transient and stale data. Hosted needed an extra call on the duplicate-record case. |
| Sol and Astra reasoning through Batch | 40 / 40 | Each model passed 20 exact-answer cases. |
| Independent reasoning replication | 8 / 8 | Each model passed four additional exact-answer cases. |
| Conflicting-source retrieval | 9 / 12 | Full context passed 4 / 4, direct Embeddings 3 / 4, and File Search 2 / 4. Two misses had a correct evidence field but a wrong answer. One had the right answer and a failed evidence check. |
| Image editing and model judging | 3 / 3 | The model judge approved all three edits. Independent visual grading is outside this score. |
| API lifecycle | 5 / 5 | Conversation, moderation, HTTP stream completion, cancellation request acceptance, and multipart upload passed. Cancellation acceptance leaves terminal status to be checked separately. |
| Audio | 0 scored | Speech synthesis started. The local WAV error stopped the audio pipeline before a result row was written. |

## Credit reconciliation

The usage ledger records **$0.078878** in estimated text charges. The case receipts show another **$0.105722** in hosted-agent text estimates for the two hosted cases that reported usage. That gives **$0.184600** in identifiable text estimates for this run.

The ledger shows **$6.763016** in unsettled reservations, including the hosted-session reservations that overlap with the separately reported hosted text estimates. It also reserves for image generation, retrieval and storage, audio synthesis, and the cancellation fixture. These reservations are bookkeeping and should not be added to the identified text estimates as charges. The **$86.40** allocation was the starting planning ceiling. The artifact does not contain the settled provider debit or the remaining credit balance.

## Audio correction

The correction writes a WAV header with the frame count derived from the PCM bytes actually read. The local regression test reproduces the placeholder-length header. All 20 offline tests passed after the correction. This archive preserves the original workflow evidence, which still records the live audio failure. The separate [audio retry](../audio-retry/README.md) completed all four cases successfully.

The archived HTML, JSON, and offline test receipt were copied from the scrubbed workflow artifact.
