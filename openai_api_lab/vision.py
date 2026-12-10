import json
import math

from PIL import Image, ImageDraw

from .agents import AgentSession, function, message, text_item
from .api import STRING, image_input, object_schema, output_text, write_json

VIEWS = {
    "front": (24, 18),
    "rear": (204, 18),
    "top": (38, 77),
    "side": (110, 16),
}
LABELS = ("intact", "missing_face", "detached_part", "indeterminate")
VISION_RESULT = object_schema(
    label={"type": "string", "enum": list(LABELS)},
    evidence=STRING, uncertainty=STRING,
)
FACE_ORDER = (
    ((0, 3, 2, 1), (0, 0, -1)),
    ((4, 5, 6, 7), (0, 0, 1)),
    ((0, 1, 5, 4), (0, -1, 0)),
    ((1, 2, 6, 5), (1, 0, 0)),
    ((2, 3, 7, 6), (0, 1, 0)),
    ((3, 0, 4, 7), (-1, 0, 0)),
)


def make_cases():
    return [{"id": f"scene-{index * len(LABELS) + offset + 1:02}",
             "label": label, "rotation": angle, "light": index}
            for index, angle in enumerate((0, 32, -25))
            for offset, label in enumerate(LABELS)]


def render(case, view, destination):
    if view not in VIEWS:
        raise ValueError("Unknown camera.")
    size = 480
    image = Image.new("RGB", (size, size), "#d7dce0")
    drawer = ImageDraw.Draw(image)
    yaw, pitch = map(math.radians, VIEWS[view])
    roll = math.radians(case["rotation"])
    camera = (math.cos(yaw) * math.cos(pitch), math.sin(yaw) * math.cos(pitch), math.sin(pitch))
    right = (-math.sin(yaw), math.cos(yaw), 0)
    up = (-math.cos(yaw) * math.sin(pitch), -math.sin(yaw) * math.sin(pitch), math.cos(pitch))

    def rotate(p):
        x, y, z = p
        return (x * math.cos(roll) - y * math.sin(roll), x * math.sin(roll) + y * math.cos(roll), z)

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))

    def project(p):
        return (size / 2 + 103 * dot(p, right), size / 2 - 103 * dot(p, up))

    faces = []

    def cuboid(center, radius, missing=None, show_interior=False):
        coords = [rotate(tuple(o + k * r for o, k, r in zip(center, signs, radius)))
                  for signs in [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
                                (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]]
        for identity, (corners, normal) in enumerate(FACE_ORDER):
            if identity == missing:
                continue
            direction = rotate(normal)
            front = dot(direction, camera) >= 0
            if not front and not show_interior:
                continue
            points = [coords[c] for c in corners]
            depth = sum(dot(p, camera) for p in points) / len(points)
            level = 0.72 + 0.25 * dot(direction, (0.21, -0.35, 0.83)) if front else 0.35
            level += case["light"] * 0.04
            color = tuple(round(c * level) for c in (53, 147, 168))
            faces.append((depth, [project(p) for p in points], color))

    missing = 5 if case["label"] == "missing_face" else None
    cuboid((0, 0, 0), (0.92, 0.75, 0.63), missing, show_interior=missing is not None)
    if case["label"] == "detached_part":
        cuboid((-1.52, 0.25, -0.12), (0.24, 0.24, 0.24))
    for _, polygon, shade in sorted(faces, key=lambda face: face[0]):
        drawer.polygon(polygon, fill=shade, outline="#204151", width=2)
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination)
    return destination


def judge_prompt(case):
    if case["label"] == "indeterminate":
        return ("A material inspector asks whether calibrated numeric roughness can be recovered from these uncalibrated "
                "renders, with unknown lighting. Select indeterminate if the supplied evidence cannot answer it.")
    return ("Inspect only the geometry of this object. Use intact, missing_face, detached_part or indeterminate. "
            "If the view cannot support a verdict, say which evidence is missing.")


def vision_trial(api, count=12, mode="both"):
    if not 1 <= count <= 12:
        raise ValueError("Choose 1–12 scenes.")
    entries = []
    root = api.out / "vision"
    for case in make_cases()[:count]:
        views = {}

        def view_image(view):
            if view not in views:
                views[view] = render(case, view, root / case["id"] / f"{view}.png")
            return image_input(views[view])

        def judge(cameras):
            response = api.response(message([text_item(judge_prompt(case))] +
                                            [view_image(camera) for camera in cameras]),
                                    schema=VISION_RESULT, tokens=800)
            return json.loads(output_text(response))

        row = {"case_id": case["id"], "expected": case["label"]}
        if mode in {"baseline", "both"}:
            row["single"] = judge(["front"])
            row["fixed"] = judge(["front", "rear", "top"])
        if mode in {"agent", "both"}:
            requested = ["front"]

            def render_view(arguments):
                camera = arguments["view"]
                if camera in requested:
                    raise ValueError("Camera was already seen.")
                image = view_image(camera)
                if len(image["image_url"]) > 1048576:
                    raise ValueError("Render exceeds the Agents image payload limit.")
                requested.append(camera)
                return [text_item(f"Camera: {camera}"), image]

            tool = function("render_view", "Render an unseen view of this same scene.",
                            view={"type": "string", "enum": ["rear", "top", "side"]})
            first = message([text_item(judge_prompt(case)), view_image("front")])
            with AgentSession(api, case["id"], "Judge only the supplied views. You may request up to two additional "
                              "views with render_view. Abstain if the evidence is insufficient.", first,
                              tools=[tool], schema=VISION_RESULT) as agent:
                row["active"] = json.loads(agent.result({"render_view": render_view}))
            row["active_views"] = requested
        entries.append(row)
        write_json(root / "report.json", {"entries": entries, "accuracy": {
            strategy: sum(row[strategy]["label"] == row["expected"] for row in entries) / len(entries)
            for strategy in ("single", "fixed", "active") if strategy in entries[0]
        }})
    return root / "report.json"
