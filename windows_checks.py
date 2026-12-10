"""Run bounded live checks from the Windows laptop's regular terminal."""
import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def run_command(arguments, directory, env_file, label):
    command = [
        sys.executable, "-m", "openai_api_lab", "--out", str(directory),
        "--env-file", str(env_file), *map(str, arguments),
    ]
    print(f"\nRunning {label}...", flush=True)
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log = directory / f"{label}.log"
    log.write_bytes(result.stdout)
    print(result.stdout.decode("utf-8", errors="replace").rstrip(), flush=True)
    return {"check": label, "exit_code": result.returncode, "log": log.name}


def make_windows_recording(path):
    try:
        from win32com.client import Dispatch

        voice = Dispatch("SAPI.SpVoice")
        stream = Dispatch("SAPI.SpFileStream")
        stream.Open(str(path), 3)  # SSFMCreateForWrite
        try:
            voice.AudioOutputStream = stream
            voice.Speak("This synthetic Windows recording is for an API check. "
                        "The lesson compares how two clocks measure time in special relativity.")
        finally:
            stream.Close()
    except Exception as error:
        print(f"Windows speech synthesis unavailable ({type(error).__name__}).", flush=True)
        return None
    return path if path.is_file() and path.stat().st_size > 44 else None


def smoke(directory, env_file, recording):
    if (directory / "benchmark" / "jobs.json").exists():
        raise ValueError("This directory already has a Batch manifest. Use collect or a new run directory.")
    fixture = directory / "fixtures"
    generated = run_command(["fixtures", fixture], directory, env_file, "fixtures")
    if generated["exit_code"]:
        return generated["exit_code"]
    corpus = directory / "smoke-archive"
    corpus.mkdir(exist_ok=True)
    shutil.copyfile(fixture / "archive" / "ocean.txt", corpus / "ocean.txt")
    questions = directory / "smoke-questions.json"
    questions.write_text(json.dumps([
        {"query": "What is the surface wave resolution?", "expected": "ocean.txt"},
    ]), encoding="utf-8")
    if not recording:
        recording = make_windows_recording(directory / "windows-speech-fixture.wav")
    commands = [
        ("01-deep-dive", ["deep-dive", fixture / "transcript.txt"]),
        ("02-archive", ["archive", corpus, questions]),
        ("03-evidence", ["evidence", fixture / "claims.txt", "--count", "1"]),
        ("04-audio", ["audio", recording, "--max-minutes", "2"] if recording else None),
        ("05-vision", ["vision", "--count", "1"]),
        ("06-analyst", ["analyst", fixture / "grid.csv"]),
        ("07-storyboard", ["storyboard", "--count", "2"]),
        ("08-voice", None),
        ("09-maintain", ["maintain", fixture / "repo"]),
        ("10-batch-submit", ["batch-submit", fixture / "benchmark.json", "--count", "1"]),
    ]
    reasons = {
        "04-audio": "Provide a short PCM WAV recording with --recording.",
        "08-voice": "Use the voice subcommand and speak to the tutor in the browser.",
    }
    summary = directory / "windows-checks.json"
    results = []
    for label, command in commands:
        if command:
            results.append(run_command(command, directory, env_file, label))
        else:
            print(f"PENDING {label}: {reasons[label]}", flush=True)
            results.append({"check": label, "exit_code": None, "detail": reasons[label]})
        summary.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"\nReport: {summary}")
    if (directory / "benchmark" / "jobs.json").exists():
        print(f'Collect Batch status later with: python windows_checks.py collect --run-dir "{directory}"')
    return int(any(row["exit_code"] not in (0, None) for row in results))


def collect(directory, env_file):
    manifest = directory / "benchmark" / "jobs.json"
    if not manifest.is_file():
        raise ValueError("No Batch manifest in the supplied run directory.")
    result = run_command(["batch-collect", manifest], directory, env_file, "batch-collect")
    if not result["exit_code"]:
        scorecard = json.loads((directory / "benchmark" / "scorecard.json").read_text(encoding="utf-8"))
        for model, details in scorecard["models"].items():
            print(f"{model}: {details['status']}")
    return result["exit_code"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="doctor", choices=["doctor", "smoke", "collect", "voice"])
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--recording", type=Path, help="Short spoken recording for the audio check")
    parser.add_argument("--port", type=int, help="Local tutor port. Omit to select a free port.")
    args = parser.parse_args()
    if args.mode == "collect" and args.run_dir is None:
        parser.error("collect requires --run-dir from a previous smoke run")
    if args.port is not None and args.mode != "voice":
        parser.error("--port is only used with voice")
    env_file = args.env_file.resolve()
    if not env_file.is_file():
        parser.error("the project environment file was not found; use --env-file with the existing file")
    recording = args.recording.resolve() if args.recording else None
    if recording and not recording.is_file():
        parser.error("the recording was not found")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    directory = (args.run_dir or ROOT / "lab-output" / f"windows-{stamp}").resolve()
    directory.mkdir(parents=True, exist_ok=True)
    print(f"Run directory: {directory}", flush=True)
    try:
        if args.mode == "collect":
            return collect(directory, env_file)
        health = run_command(["doctor"], directory, env_file, "doctor")
        if health["exit_code"] or args.mode == "doctor":
            return health["exit_code"]
        if args.mode == "voice":
            return subprocess.call(
                [sys.executable, "-m", "openai_api_lab", "--env-file", str(env_file),
                 "--out", str(directory), "tutor", "--port", str(args.port if args.port is not None else 0)], cwd=ROOT,
            )
        return smoke(directory, env_file, recording)
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
