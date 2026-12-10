import struct
import wave
from math import pi, sin

from .api import write_json, write_text

TOPICS = [
    ("ocean", "surface wave resolution", "64 by 64"),
    ("retrieval", "archive retrieval depth", "5"),
    ("benchmark", "offline window", "24 hours"),
    ("distillation", "temperature sweep", "1, 2, 4, 8"),
    ("voice", "relativity demo speed", "0.8c"),
    ("agents", "repository check count", "3"),
    ("caching", "synthetic cache identifier", "amber"),
    ("timings", "practice video duration", "15 minutes"),
    ("materials", "neutral fixture name", "copper cube"),
    ("vision", "camera count", "4"),
    ("wildlife", "storyboard location", "coastal forest"),
    ("audio", "transcript segment length", "30 seconds"),
    ("sources", "primary reference label", "release notes"),
    ("plots", "heatmap colormap", "viridis"),
    ("solver", "symbolic solver", "SymPy"),
    ("links", "index filename", "index.html"),
    ("routing", "model escalation label", "review"),
    ("code", "workload language", "Python"),
    ("privacy", "practice redaction status", "pending"),
    ("tests", "smoke test fixture", "mock transport"),
    ("speech", "narration voice", "coral"),
    ("patch", "patch format", "unified diff"),
    ("tooling", "local execution label", "sandbox"),
    ("output", "brief format", "HTML"),
    ("latency", "measurement unit", "milliseconds"),
]


def create_fixtures(root):
    corpus = root / "archive"
    questions = []
    for slug, property, value in TOPICS:
        write_text(corpus / f"{slug}.txt", f"Mock experiment record\nThe {property} is {value}.\n")
        if len(questions) < 18:
            questions.append({"query": f"What is the {property}?", "expected": f"{slug}.txt"})
    questions.extend([
        {"query": "What was the file size of the example dataset?", "expected": None},
        {"query": "What font was used in the demo slides?", "expected": None},
    ])
    write_json(root / "archive-questions.json", questions)
    write_text(root / "transcript.txt", (
        "[00:00] This lab uses a synthetic comparison of text extraction methods.\n"
        "[00:32] The first method reads the report and emits plain text.\n"
        "[01:12] The second method attaches transcript anchors to each takeaway.\n"
        "[01:49] Anchors help the reviewer validate the original claim.\n"
        "[02:31] For each method record review time and the fraction of supported claims.\n"
    ))
    write_text(root / "claims.txt", (
        "OpenAI's Batch API advertises a 24-hour completion window.\n"
        "OpenAI's Batch API model rates are listed at half the Standard rates for supported models.\n"
        "GPT-Live's documentation describes a WebRTC connection for browser audio.\n"
        "OpenAI File Search can use a vector store attached to a Responses request.\n"
        "OpenAI's Structured Outputs guide describes JSON Schema-based output.\n"
    ))
    write_text(root / "grid.csv", "temperature,soft_weight,accuracy\n" + "".join(
        f"{t},{w / 10:.1f},{78 - abs(w - 4) * 0.8 - abs(t - 4) * 0.6:.2f}\n"
        for t in (1, 2, 4, 8) for w in range(1, 10)
    ))
    pages = ["audio.html", "models.html", "tools.html"]
    write_text(root / "repo" / "index.html", "<h1>Lab fixture</h1>\n<ul>\n" + "".join(
        f'<li><a href="draft-{name}">{name[:-5].capitalize()}</a></li>\n' for name in pages
    ) + "</ul>\n")
    for name in pages:
        write_text(root / "repo" / name, f"<h1>{name[:-5].capitalize()}</h1>\n")
    cases = []
    for i, (slug, property, value) in enumerate(TOPICS, 1):
        records = [
            ("extraction", f"Record: The {property} is {value}. Return the value only.", value),
            ("source_selection",
             f"File {slug}.txt says the {property} is {value}. File unrelated.txt describes weather. "
             f"Which filename has evidence for the {property}? Return the filename only.", f"{slug}.txt"),
            ("grounding", f"The only datum is '{property}: {value}'. Is the author identity stated? "
             "Return exactly yes or no.", "no"),
            ("numeric", f"Run A took {i + 5} seconds and run B took {i * 4 + 14} seconds. "
             "Return B minus A as an integer only.", str(i * 3 + 9)),
        ]
        cases.extend({"id": f"{category}-{i:02}", "category": category, "prompt": prompt, "expected": answer}
                     for category, prompt, answer in records)
    write_json(root / "benchmark.json", cases)
    # A deterministic signal for testing decoding and segmentation without a real recording.
    with wave.open(str(root / "audio-test-tone.wav"), "wb") as target:
        target.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        target.writeframes(b"".join(struct.pack("<h", round(2000 * sin(2 * pi * 440 * i / 16000)))
                                    for i in range(32000)))
    return root
