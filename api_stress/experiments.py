"""Reasoning, retrieval, vision and audio benchmark tracks."""
import base64
import io
import json
import math
import random
import struct
import time
import wave
from pathlib import Path

from PIL import Image

from openai_api_lab.api import ASTRA, SOL, annotations, image_input, object_schema, output_text
from showcase.core import load, save
from .agents_lifecycle import response_body, unpack
from .cases import policy_case, rational_correct, reasoning
from .transport import charged_text, text_reservation


def run_reasoning(meter, index, track="reasoning"):
    case = reasoning(index)
    results = []
    first = None
    for model in (SOL, ASTRA):
        key = f"{case.id}-{model}"
        body = response_body(model, case.question + " Return an exact reduced rational number.", 950)
        payload = meter.response(track, key, body)
        correct = rational_correct(unpack(output_text(payload)), case.answer)
        row = {"track": track, "case": case.id, "arm": model, "passed": correct,
               "cost_micros": charged_text(model, payload.get("usage"))}
        results.append(row)
        if first is None:
            first = row
    return results


def cosine(x, y):
    norm = math.sqrt(sum(v*v for v in x)*sum(v*v for v in y))
    return sum(a*b for a, b in zip(x, y)) / norm if norm else 0.0


def embedding_rows(meter, key, corpus):
    body = {"model": "text-embedding-3-small", "input": corpus}
    result = meter.request("retrieval", key+"-embed", "POST", "/embeddings", reserve=3000, json=body)
    rows = sorted(result["data"], key=lambda x: x["index"])
    if [row["index"] for row in rows] != list(range(len(corpus))):
        raise ValueError("Embedding input/output indices do not match.")
    return [row["embedding"] for row in rows]


def run_retrieval(meter, index):
    case, files, reference = policy_case(index)
    instructions = (
        "Use the supplied documents. Effective dates control supersession. "
        "Return UNKNOWN if the requested field is absent. Return the source filename, empty if absent. "
    )
    citations = object_schema(answer={"type": "string"}, source={"type": "string"})
    rows = []

    def answer(arm, context, **options):
        body = response_body(SOL, instructions + case.question + "\n" + context, **options)
        body["text"]["format"]["schema"] = citations
        if arm == "hosted":
            reserve = text_reservation(SOL, body) + 150_000
            result = meter.request("retrieval", f"{case.id}-{arm}", "POST", "/responses",
                                   reserve=reserve, json=body)
        else:
            result = meter.response("retrieval", f"{case.id}-{arm}", body)
        value = json.loads(output_text(result))
        evidence = (value["source"] == reference and
                    (arm != "hosted" or not reference or
                     any(item.get("filename") == reference for item in annotations(result))))
        rows.append({"track": "retrieval", "case": case.id, "arm": arm,
                     "answer_correct": value["answer"].strip().upper() == case.answer,
                     "evidence_correct": evidence,
                     "passed": value["answer"].strip().upper() == case.answer and evidence})

    # Distractors intentionally share vocabulary and differ in dates and entity IDs.
    documents = files | {k: v for offset in (1, 2, 3, 4) for k, v in policy_case(index+offset)[1].items()}
    render = lambda selected: "\n".join(f"{name}: {documents[name]}" for name in selected)
    answer("full_context", render(documents))
    query, *vectors = embedding_rows(meter, case.id, [case.question, *documents.values()])
    ranked = sorted(zip(documents, vectors), key=lambda x: cosine(query, x[1]), reverse=True)
    answer("direct_embeddings", render([name for name, _ in ranked[:4]]))

    ids = []
    store = meter.request("retrieval", case.id+"-store", "POST", "/vector_stores", reserve=100_000,
                          json={"name": case.id, "expires_after": {"anchor": "last_active_at", "days": 1}})["id"]
    try:
        for name, content in documents.items():
            saved = meter.request("retrieval", case.id+"-upload", "POST", "/files",
                                  files={"file": (name, content.encode(), "text/plain")},
                                  data={"purpose": "assistants"})
            ids.append(saved["id"])
        route = f"/vector_stores/{store}/file_batches"
        batch = meter.request("retrieval", case.id+"-index", "POST", route, json={"file_ids": ids})
        for i in range(45):
            if batch["status"] != "in_progress":
                break
            time.sleep(1)
            batch = meter.request("retrieval", f"{case.id}-poll-{i}", "GET", route+"/"+batch["id"])
        if batch["status"] != "completed" or batch["file_counts"]["failed"]:
            raise RuntimeError("Vector store ingestion did not finish successfully.")
        answer("hosted", "", tools=[{"type": "file_search", "vector_store_ids": [store],
                                    "max_num_results": 5}], tool_choice={"type": "file_search"},
               include=["file_search_call.results"], max_tool_calls=1)
    finally:
        for path in [f"/vector_stores/{store}", *[f"/files/{identity}" for identity in ids]]:
            try:
                meter.request("retrieval", case.id+"-cleanup", "DELETE", path)
            except Exception as error:
                rows.append({"track": "retrieval", "case": case.id, "arm": "cleanup",
                             "passed": False, "error_type": type(error).__name__})
    return rows


def noise_wav(data, index):
    """Add reproducible low-level noise without external audio software."""
    src = io.BytesIO(data)
    output = io.BytesIO()
    randomizer = random.Random(index)
    with wave.open(src, "rb") as source:
        params = source.getparams()
        if params.sampwidth != 2:
            raise ValueError("Expected 16-bit PCM speech.")
        frame_size = params.nchannels * params.sampwidth
        pcm = source.readframes(min(params.nframes, len(data) // frame_size))
    if not pcm or len(pcm) % frame_size:
        raise ValueError("Expected complete PCM frames.")
    gain = (0, 130, 390, 1300)[index % 4]
    samples = [max(-32768, min(32767, n + randomizer.randint(-gain, gain)))
               for (n,) in struct.iter_unpack("<h", pcm)]
    with wave.open(output, "wb") as target:
        # Streaming WAV headers may report a placeholder rather than the actual frame count.
        target.setparams(params._replace(nframes=len(pcm) // frame_size))
        target.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return output.getvalue()


def synth(meter, key, text, *, speed=1.0):
    return meter.request("audio", key, "POST", "/audio/speech", reserve=60_000, binary=True,
                         json={"model": "gpt-4o-mini-tts", "voice": "alloy", "input": text,
                               "response_format": "wav", "speed": speed})


def transcribe(meter, key, data):
    return meter.request("audio", key, "POST", "/audio/transcriptions", reserve=30_000,
                         files={"file": ("sample.wav", data, "audio/wav")},
                         data={"model": "gpt-4o-mini-transcribe"})["text"]


def run_audio(meter, index, *, speed=1.0):
    case = reasoning(index)
    folder = meter.private / "audio" / case.id
    folder.mkdir(parents=True, exist_ok=True)
    prompt_wav = noise_wav(synth(meter, case.id+"-question", case.question, speed=speed), index)
    (folder/"question.wav").write_bytes(prompt_wav)
    heard = transcribe(meter, case.id+"-heard", prompt_wav)
    body = response_body(SOL, heard + "\nReturn an exact rational number.", 500)
    answer = unpack(output_text(meter.response("audio", case.id+"-solve", body)))
    split = answer.split("/")
    spoken = ("Numerator " + split[0] + ". Denominator " + split[1] + "."
              if len(split) == 2 else "The answer is " + answer + ".")
    reply = synth(meter, case.id+"-explain", spoken, speed=speed)
    (folder/"answer.wav").write_bytes(reply)
    returned = transcribe(meter, case.id+"-roundtrip", reply)
    heard_answer = unpack(output_text(meter.response(
        "audio", case.id+"-parse-return", response_body(
            SOL, "Extract the exact rational number from this transcript. "
            "Join a numerator and denominator if both are stated. "
            "Return UNKNOWN if anything is missing.\n" + returned))))
    solve_correct = rational_correct(answer, case.answer)
    audio_correct = rational_correct(heard_answer, case.answer)
    return [{"track": "audio", "case": case.id, "arm": f"noise_{index % 4}",
             "solve_correct": solve_correct, "spoken_correct": audio_correct,
             "passed": solve_correct and audio_correct}]


def image_blob(data):
    raw = base64.b64decode(data["data"][0]["b64_json"], validate=True)
    with Image.open(io.BytesIO(raw)) as image:
        image.verify()
    return raw


def run_image(meter, index):
    label = f"image-{index:05}"
    folder = meter.private / "images" / label
    folder.mkdir(parents=True, exist_ok=True)
    shape = ("triangle", "circle", "square")[index % 3]
    model = "gpt-image-2.6-flare"
    draft = meter.request("image", label+"-generate", "POST", "/images/generations", reserve=250_000,
                          json={"model": model, "quality": "low", "size": "1024x1024", "n": 1,
                                "prompt": f"Plain white card with one large red {shape} on the left "
                                          "and one black star on the right. No letters."})
    first = image_blob(draft)
    (folder/"original.png").write_bytes(first)
    edit = meter.request("image", label+"-edit", "POST", "/images/edits", reserve=300_000,
                         files={"image": ("original.png", first, "image/png")},
                         data={"model": model, "quality": "low", "size": "1024x1024", "n": "1",
                               "prompt": "Change red to blue. Keep all other objects and layout the same."})
    path = folder/"edited.png"
    path.write_bytes(image_blob(edit))
    prompt = ("Are all conditions satisfied: the edit changes the left object from red to blue, "
              f"the left object remains a {shape}, and the black star remains on the right? "
              "Return YES or NO. The first input is the original and the second is the edit.")
    images = [{"role": "user", "content": [{"type": "input_text", "text": prompt},
               image_input(folder/"original.png"), image_input(path)]}]
    body = response_body(SOL, images)
    result = meter.request("image", label+"-vision", "POST", "/responses",
                           reserve=200_000, price=lambda data: charged_text(SOL, data.get("usage")), json=body)
    return [{"track": "image", "case": label, "arm": "model_judge", "passed": unpack(output_text(result)).upper() == "YES"}]

