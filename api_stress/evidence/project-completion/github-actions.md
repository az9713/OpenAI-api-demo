# How GitHub Actions ran these tests

## The starting point

The repository is the collection of code, test fixtures, and reports on GitHub. GitHub Actions is GitHub's automation service. It can take a revision of that repository, start a temporary machine, run commands from a recipe kept with the code, and store the logs and outputs. Your laptop can be closed after GitHub accepts the run. [GitHub Actions concepts](https://docs.github.com/en/actions/concepts)

| Term | Plain-English meaning | In this project |
| --- | --- | --- |
| Workflow | The recipe for running work. It is stored as a YAML file under .github/workflows. | The pilot, coverage, audio retry, and project completion recipes. |
| Trigger | An event that starts a workflow. | The pilot and coverage started from the Run workflow button. The dedicated audio retry and completion workflows also allowed a narrowly scoped push to launch one run. |
| Run | One execution of a workflow at a particular code revision with particular inputs. | Coverage #1 and #2 are separate runs, even though they used the same fixture IDs. |
| Job | A group of steps scheduled together. | The completion job checks out code, installs Python packages, tests, and uploads evidence. |
| Runner | The machine doing the work. | GitHub provided an Ubuntu machine and the workflow set up Python 3.12. |
| Step | A command or reusable Action inside a job. | Checking out the code, running unittest, and uploading results are separate steps. |
| Secret | A protected setting made available to eligible workflow steps. | OPENAI_API_KEY was set in the repository's Actions secrets. |
| Artifact | A file bundle retained after a job ends. | The scrubbed JSON, HTML summary, and offline-test log for a run. |

## Why we needed it

The API harness can run locally. The issue was where our **automated** runs were executing. Ordinary Windows PowerShell had previously reached OpenAI with the key, but the managed Codex Windows process had a host allowlist without api.openai.com. Simplifying the tests to HTTPS removed the browser, microphone, and WebSocket requirements from the first pass. An HTTPS client still needed a route to OpenAI.

We chose a separately authorized GitHub-hosted runner for the paid HTTPS tests. The successful pilot proved that this runner could authenticate to OpenAI with the supplied secret and complete real requests. The older live-voice path had a separate runtime and transport issue. The final audio experiment intentionally used file-based speech and transcription. GitHub success on HTTPS does not establish that GPT Live or Realtime worked. [Pilot evidence](https://github.com/az9713/OpenAI-api-demo/actions/runs/48724328796) · [GitHub-hosted runner networking](https://docs.github.com/en/actions/concepts/runners/private-networking)

## How the repository was configured

1. **Put the test code and workflow in GitHub.** The Python harness loads deterministic fixtures, calls the API, checks results, and writes receipts. The YAML tells GitHub which runner to use and which Python command to run.
2. **Store the project key as a repository secret.** Under Settings → Secrets and variables → Actions, the owner created OPENAI_API_KEY. A workflow expression passes that value to eligible API steps. It is not stored in Python, YAML, or the public report. The job's GitHub token and the OpenAI key are separate credentials.
3. **Start with an explicit pilot.** The owner opened Actions → OpenAI API Pilot → Run workflow on main. Offline unit tests came first. An authenticated HTTPS model-list request checked connectivity and credentials, then the pilot ran one paired Agents case and one lifecycle case. It passed seven live checks.
4. **Run coverage with an entered balance.** Coverage accepted an explicit verified balance, reserved 10%, and split the remainder using the seven planning shares. It submitted two model Batch jobs, ran the other tracks, and collected Batch results. The amount entered was an accounting limit for the harness. OpenAI billing determines actual charges.
5. **Retry narrowly and close in one job.** Coverage #1 exposed a WAV header bug, so an audio-only run repeated four cases. Coverage #2 used the same fixture range and served as a repeatability check. The final completion workflow ran the fresh cases and additional checks for all seven projects. That workflow used fixed per-track local reservation limits totaling $18. None of these limits was a provider billing guarantee. [Actions secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets) · [Manual triggers](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)

### Read the workflow as a recipe

The excerpt below highlights the important pieces. The real workflow pins the reusable Actions to specific revisions, limits the GitHub token to read access, and uploads only named scrubbed output files.

~~~yaml
on:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  completion:
    runs-on: ubuntu-latest
    steps:
      # The real file first checks out the repo, sets up Python, and runs unittest.
      - name: Run remaining scope once
        env:
          OPENAI_API_KEY: REPOSITORY_SECRET_EXPRESSION
        run: python -m api_stress.completion --live --out lab-output/completion
~~~

In the real YAML, REPOSITORY_SECRET_EXPRESSION is GitHub's expression for the repository secret. The step consumes it as an environment variable. It does not need the user's Windows registry, shell session, microphone, or browser. The benchmark's successful job and a passing test row mean different things. A model can answer incorrectly while the software successfully records that failure. [Actual completion workflow](https://github.com/az9713/OpenAI-api-demo/blob/main/.github/workflows/openai-api-completion.yml)

## Follow a run from start to evidence

| Run | What to look for |
| --- | --- |
| [Pilot #2](https://github.com/az9713/OpenAI-api-demo/actions/runs/48724328796) | A green HTTPS preflight and seven live checks. This is the shortest run to learn from. |
| [Coverage #1](https://github.com/az9713/OpenAI-api-demo/actions/runs/48726402883) | Red overall because the audio step crashed, while both Batch jobs completed and GitHub uploaded partial results. |
| [Audio retry](https://github.com/az9713/OpenAI-api-demo/actions/runs/48728605991) | Four audio cases completed after the WAV fix. The other tracks were not repeated. |
| [Coverage #2](https://github.com/az9713/OpenAI-api-demo/actions/runs/48729887046) | A successful repeat of the original coverage fixtures. |
| [Project completion](https://github.com/az9713/OpenAI-api-demo/actions/runs/48732300328) | The final run, with 116 scored rows and 96 passes. Its green status confirms the harness completed. |

Open the completion run and click the job under **Jobs**. Expand **Run remaining scope once** to see its log. Then return to **Summary**, look for **Artifacts**, and download **openai-api-project-completion**. Extract the ZIP and open report.html. Use public-results.json when you want the case IDs and the exact recorded pass/fail flags. Actions artifacts expire. We committed the scrubbed report, case results, and offline log to the repository to keep the evidence available. [GitHub documentation on run artifacts](https://docs.github.com/en/actions/how-tos/manage-workflow-runs) · [Durable output directory](https://github.com/az9713/OpenAI-api-demo/tree/main/api_stress/evidence/project-completion)
