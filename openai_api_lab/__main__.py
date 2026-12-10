import argparse
import subprocess
import sys
from pathlib import Path

import httpx

from .agents import evidence_tracker, maintain_repo
from .api import API, ROOT, APIError, project_key
from .experiments import batch_collect, batch_submit, experiment_analyst
from .fixtures import create_fixtures
from .media_labs import audio_chapters, storyboard
from .text_labs import archive, deep_dive
from .tutor import serve_tutor
from .vision import vision_trial


def parser():
    cli = argparse.ArgumentParser(description="Run an OpenAI API lab prototype.")
    cli.add_argument("--out", type=Path, default=ROOT / "lab-output")
    cli.add_argument("--env-file", type=Path, default=ROOT / ".env")
    sub = cli.add_subparsers(dest="project", required=True)
    sub.add_parser("doctor", help="Check API connectivity and model listing without generating content.")
    fixtures = sub.add_parser("fixtures", help="Generate reproducible synthetic demo inputs offline.")
    fixtures.add_argument("directory", type=Path)
    transcript = sub.add_parser("deep-dive", help="1 · Transcript to timestamped HTML")
    transcript.add_argument("transcript", type=Path)
    transcript.add_argument("--source")
    retrieval = sub.add_parser("archive", help="2 · Embeddings versus hosted File Search")
    retrieval.add_argument("corpus", type=Path)
    retrieval.add_argument("cases", type=Path)
    retrieval.add_argument("--mode", choices=["local", "hosted", "both"], default="both")
    evidence = sub.add_parser("evidence", help="3 · Web search versus an evidence agent")
    evidence.add_argument("claims", type=Path)
    evidence.add_argument("--mode", choices=["baseline", "agent", "both"], default="both")
    evidence.add_argument("--count", type=int, default=1)
    audio = sub.add_parser("audio", help="4 · Audio to chapters and a spoken brief")
    audio.add_argument("audio", type=Path)
    audio.add_argument("--max-minutes", type=int, default=20)
    vision = sub.add_parser("vision", help="5 · Fixed and agent-selected camera tests")
    vision.add_argument("--mode", choices=["baseline", "agent", "both"], default="both")
    vision.add_argument("--count", type=int, default=1)
    analyst = sub.add_parser("analyst", help="6 · Local and hosted reproducible experiment analysis")
    analyst.add_argument("csv", type=Path)
    analyst.add_argument("--local", action="store_true")
    images = sub.add_parser("storyboard", help="7 · Consistent character image generation and edits")
    images.add_argument("--count", type=int, default=2)
    images.add_argument("--reference", type=Path)
    images.add_argument("--mask", type=Path)
    images.add_argument("--quality", choices=["low", "medium", "high"], default="low")
    images.add_argument("--model", default="gpt-image-2.6-flare")
    tutor = sub.add_parser("tutor", help="8 · Local browser voice tutor")
    tutor.add_argument("--port", type=int, default=0, help="Local TCP port (default: select a free port)")
    repo = sub.add_parser("maintain", help="9 · Hosted repository maintenance agent")
    repo.add_argument("fixture", type=Path)
    submit = sub.add_parser("batch-submit", help="10 · Submit Sol and Astra benchmark jobs")
    submit.add_argument("cases", type=Path)
    submit.add_argument("--count", type=int, default=10)
    collect = sub.add_parser("batch-collect", help="10 · Retrieve and score finished Batch jobs")
    collect.add_argument("jobs", type=Path)
    return cli


def run(args, api):
    match args.project:
        case "doctor":
            data = api.json("GET", "/models")
            return f"OpenAI reached. This key can list {len(data['data'])} models."
        case "deep-dive":
            return deep_dive(api, args.transcript, args.source)
        case "archive":
            return archive(api, args.corpus, args.cases, args.mode)
        case "evidence":
            claims = [line.strip() for line in args.claims.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
            if not 1 <= args.count <= min(5, len(claims)):
                raise ValueError("Choose 1–5 available claims.")
            return evidence_tracker(api, claims[:args.count], mode=args.mode)
        case "audio":
            return audio_chapters(api, args.audio, args.max_minutes)
        case "vision":
            return vision_trial(api, args.count, args.mode)
        case "analyst":
            return experiment_analyst(api, args.csv, remote=not args.local)
        case "storyboard":
            return storyboard(api, args.count, args.reference, quality=args.quality, model=args.model, mask=args.mask)
        case "maintain":
            return maintain_repo(api, args.fixture)
        case "batch-submit":
            return batch_submit(api, args.cases, args.count)
        case "batch-collect":
            return batch_collect(api, args.jobs)
    raise ValueError(f"Unknown project: {args.project}")


def main():
    args = parser().parse_args()
    try:
        if args.project == "fixtures":
            print(create_fixtures(args.directory))
        elif args.project == "tutor":
            serve_tutor(project_key(args.env_file), args.out, args.port)
        elif args.project == "analyst" and args.local:
            with API("offline", args.out) as api:
                print(run(args, api))
        else:
            with API(project_key(args.env_file), args.out) as api:
                print(run(args, api))
    except httpx.RequestError as error:
        cause = error.__cause__ or error
        print(f"OpenAI connection failed before a result was received ({type(cause).__name__}). "
              "Check local DNS/network connectivity before retrying a submission.", file=sys.stderr)
        return 1
    except (APIError, RuntimeError, ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
