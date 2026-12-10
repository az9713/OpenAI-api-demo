import base64
import json
import shutil
import subprocess
import tempfile
import wave
from contextlib import ExitStack
from pathlib import Path

from .api import IDENTIFIER, STRING, object_schema, output_text, write_json, write_text

CHAPTERS = object_schema(
    chapters={"type": "array", "items": object_schema(segment=IDENTIFIER, title=STRING, summary=STRING)},
    narration=STRING,
)
IMAGE_MODEL = "gpt-image-2.6-flare"
SHOT_LIST = [
    "Wide establishing shot of a quiet Estonian coastal forest at dawn, with a red fox by a pine stump.",
    "Medium view of the same red fox sniffing dew-covered moss.",
    "Low close-up showing the fox's ears pricking toward the beach.",
    "Wider tracking viewpoint as the same fox walks toward the dunes.",
    "Long lens composition with the fox pausing between reeds.",
    "Final silhouette of the same fox against a muted dawn sky.",
]


def wav_segments(audio, scratch, *, seconds=30, max_minutes=20):
    if not 1 <= seconds <= 120 or not 1 <= max_minutes <= 120:
        raise ValueError("Use 1–120 seconds per segment and a 1–120 minute duration limit.")
    ffmpeg = shutil.which("ffmpeg")
    pcm = audio
    if ffmpeg:
        pcm = scratch / "input.wav"
        command = [ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(audio),
                   "-vn", "-t", str(max_minutes * 60 + 1), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(pcm)]
        subprocess.run(command, check=True, capture_output=True, timeout=150)
    try:
        source = wave.open(str(pcm), "rb")
    except (wave.Error, EOFError) as error:
        if not ffmpeg:
            raise RuntimeError("Use an uncompressed PCM WAV recording or install FFmpeg to convert this audio.") from error
        raise
    with source as src:
        rate = src.getframerate()
        if src.getnframes() > max_minutes * 60 * rate:
            raise ValueError("Recording is longer than the selected duration limit.")
        if not src.getnframes():
            raise ValueError("Recording has no audio.")
        # Leave room for the WAV header under the transcription upload limit.
        bytes_per_second = rate * src.getnchannels() * src.getsampwidth()
        segment_seconds = min(seconds, 24_000_000 // bytes_per_second)
        if not segment_seconds:
            raise ValueError("Recording has an unsupported PCM data rate. Convert it with FFmpeg.")
        frames_per_segment = segment_seconds * rate
        for start in range(0, src.getnframes(), frames_per_segment):
            path = scratch / f"segment-{start:09}.wav"
            with wave.open(str(path), "wb") as target:
                target.setparams(src.getparams())
                target.writeframes(src.readframes(frames_per_segment))
            yield start // rate, path


def audio_chapters(api, audio, max_minutes=20):
    segments = []
    with tempfile.TemporaryDirectory() as directory:
        for start, path in wav_segments(audio, Path(directory), max_minutes=max_minutes):
            with path.open("rb") as source:
                result = api.json("POST", "/audio/transcriptions",
                                  data={"model": "gpt-transcribe", "response_format": "json"},
                                  files={"file": (path.name, source, "audio/wav")})
            segments.append({"id": len(segments) + 1, "start_seconds": start, "text": result["text"]})
    if not any(row["text"].strip() for row in segments):
        raise ValueError("The recording produced no speech transcript.")
    write_json(api.out / "audio-transcript.json", segments)
    result = api.response(
        "Create timestamped chapters from these numbered audio chunks. Reference each chapter's starting segment. "
        "Use only the transcript and write a short spoken brief, under 255 words. Transcript: " + json.dumps(segments),
        schema=CHAPTERS, tokens=2200,
    )
    chapters = json.loads(output_text(result))
    stamps = {row["id"]: row["start_seconds"] for row in segments}
    ids = [chapter["segment"] for chapter in chapters["chapters"]]
    if not ids or ids != sorted(set(ids)) or any(i not in stamps for i in ids):
        raise ValueError("Chapter segment IDs must exist and be in increasing order.")
    for chapter in chapters["chapters"]:
        chapter["start_seconds"] = stamps[chapter["segment"]]
    write_json(api.out / "audio-chapters.json", chapters)
    audio_out = api.request("POST", "/audio/speech", json={
        "model": "gpt-4o-mini-tts", "voice": "coral", "response_format": "mp3",
        "input": chapters["narration"][:3500],
    })
    path = api.out / "spoken-brief.mp3"
    path.write_bytes(audio_out.content)
    return path


def image_request(api, prompt, reference=None, *, quality="low", model=IMAGE_MODEL, mask=None):
    payload = {"model": model, "prompt": prompt, "quality": quality, "size": "1024x1024", "n": 1}
    if reference:
        with ExitStack() as stack:
            image = stack.enter_context(reference.open("rb"))
            files = [("image[]", (reference.name, image))]
            if mask:
                files.append(("mask", (mask.name, stack.enter_context(mask.open("rb")), "image/png")))
            result = api.json("POST", "/images/edits", data={**payload, "n": "1"}, files=files)
    else:
        result = api.json("POST", "/images/generations", json=payload)
    return base64.b64decode(result["data"][0]["b64_json"], validate=True)


def storyboard(api, count=6, reference=None, *, quality="low", model=IMAGE_MODEL, mask=None):
    if not 1 <= count <= len(SHOT_LIST):
        raise ValueError("Choose 1–6 storyboard shots.")
    if mask and not reference:
        raise ValueError("A mask requires a reference image.")
    output = api.out / "storyboard"
    output.mkdir(parents=True, exist_ok=True)
    continuity = "Maintain the same identifiable red fox, muted dawn lighting and Nordic wildlife documentary style."
    paths = []
    for index, shot in enumerate(SHOT_LIST[:count], 1):
        path = output / f"shot-{index:02}.png"
        path.write_bytes(image_request(api, f"{continuity} {shot}", reference, quality=quality, model=model,
                                       mask=mask if index == 1 else None))
        paths.append(path)
        if reference is None:
            reference = path
    write_text(output / "index.html", """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Wildlife storyboard</title>
<style>body{background:#16191b;color:#f2e9d7;font:1rem system-ui;padding:2rem}
main{display:grid;gap:1.4rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr))}
figure{margin:0}img{width:100%;display:block;margin-bottom:.6rem}</style>
<h1>Wildlife storyboard</h1><main>""" + "".join(
        f'<figure><img src="{path.name}" alt="{shot}"><figcaption>{shot}</figcaption></figure>'
        for path, shot in zip(paths, SHOT_LIST[:count], strict=True)) + "</main></html>")
    return output / "index.html"
