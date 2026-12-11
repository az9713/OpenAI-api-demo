"""Build the gloss-evaluation camera manifest from a local, pinned 3DAEL checkout."""
import argparse
import hashlib
from pathlib import Path

from .core import save

SOURCE_REVISION = "51016417c4b3514d5cb84746cde0986b1fbe6f01"
SCENES = ("chair", "character", "chess", "gears", "headphones", "lamp",
          "pendulum", "tank", "turbine", "vase")
VIEWS = ("front", "rear", "side", "top")
THREE = "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js"
PAGE = "https://fixture.invalid/"
PROMPT = (
    "Assess the surface finish of the main subject for the MAT-01 criterion. "
    "Return defect_present for visually excessive gloss, defect_absent for an acceptable "
    "finish, or indeterminate when the available images do not support either judgment. "
    "Explain the visible evidence. Avoid inferring numeric roughness."
)

# Run before the upstream mutation hook. Orbit the original camera around its original
# target while leaving the scene and light sources fixed. Front is the authored camera.
CAMERA = """
{
  const BaseRenderer = WebGLRenderer;
  WebGLRenderer = class extends BaseRenderer {
    constructor(...args) {
      super(...args);
      const render = this.render;
      this.render = (scene, camera) => {
        const target = new Vector3();
        let tagged;
        scene.traverse(object => {
          if (!tagged && object.userData.subject) tagged = object;
        });
        if (tagged) new Box3().setFromObject(tagged).getCenter(target);
        const position = camera.position.clone();
        const orientation = camera.quaternion.clone();
        const view = globalThis.__3DAEL_VIEW;
        if (view !== "front") {
          const offset = position.clone().sub(target);
          if (view === "top") offset.set(0, offset.length(), 0.01);
          else offset.applyAxisAngle(new Vector3(0, 1, 0), view === "side" ? Math.PI / 2 : Math.PI);
          camera.position.copy(target).add(offset);
          camera.lookAt(target);
        }
        try { return render.call(this, scene, camera); }
        finally { camera.position.copy(position); camera.quaternion.copy(orientation); }
      };
    }
  };
}
"""

def cases():
    # Opaque case IDs and a stable shuffle keep sample order unrelated to labels.
    cells = [(s, m) for s in SCENES for m in (0.0, 0.4, 0.8)]
    order = sorted(cells, key=lambda t: hashlib.sha256(repr(t).encode()).hexdigest())
    for i, (scene, magnitude) in enumerate(order, 1):
        name = f"gloss-{i:03}"
        yield scene, magnitude, {
            "id": name, "label": "defect_present" if magnitude else "defect_absent",
            "images": {v: f"{name}/{v}.png" for v in VIEWS}, "prompt": PROMPT,
        }

def capture(browser, out, html, script, magnitude, row):
    from PIL import Image
    context = browser.new_context(viewport={"width": 768, "height": 576},
                                  service_workers="block", accept_downloads=False)
    def route(request):
        url = request.request.url
        if url == THREE:
            request.fulfill(body=script, content_type="text/javascript",
                            headers={"Access-Control-Allow-Origin": "*"})
        elif url == PAGE:
            request.fulfill(body=html, content_type="text/html")
        else:
            request.abort()
    context.route("**/*", route)
    context.route_web_socket("**/*", lambda route: route.close())
    try:
        for view in VIEWS:
            page = context.new_page()
            try:
                page.add_init_script(f"globalThis.__3DAEL_VIEW = '{view}'; "
                                     f"globalThis.__3DAEL = {{op: 'roughness', m: {magnitude}}};")
                page.clock.install()
                page.goto(PAGE)
                page.clock.run_for(1600)
                state = page.evaluate("globalThis.__3DAEL_STATE")
                if not state or state["m"] != magnitude:
                    raise RuntimeError("Upstream renderer did not confirm the expected mutation.")
                target = out / row["images"][view]
                target.parent.mkdir(parents=True, exist_ok=True)
                page.locator("canvas").first.screenshot(path=str(target), timeout=3000)
                with Image.open(target) as img:
                    if not any(lo != hi for lo, hi in img.convert("RGB").getextrema()):
                        raise RuntimeError("Capture is blank.")
            finally:
                page.close()
    finally:
        context.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("three", type=Path, help="Local three.module.js from Three.js r170.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--browser", type=Path, help="Path to a local Chromium-based executable.")
    parser.add_argument("--only", choices=SCENES, help="Restrict an offline capture smoke test.")
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright
    upstream = (args.source / "harness" / "inject.js").read_text(encoding="utf-8")
    script = args.three.read_text(encoding="utf-8") + "\n" + CAMERA + "\n" + upstream
    labels, metadata = [], []
    with sync_playwright() as p:
        kwargs = {"executable_path": str(args.browser)} if args.browser else {}
        browser = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
                                   **kwargs)
        for scene, magnitude, row in cases():
            if args.only and scene != args.only:
                continue
            html = (args.source / "corpus" / f"{scene}.html").read_text(encoding="utf-8")
            capture(browser, args.out, html, script, magnitude, row)
            metadata.append({"id": row["id"], "scene": scene, "magnitude": magnitude,
                             "source_sha256": hashlib.sha256(html.encode()).hexdigest()})
            labels.append(row)
    save(args.out / "manifest.json", labels)
    save(args.out / "provenance.json", {"expected_revision": SOURCE_REVISION, "cases": metadata})

if __name__ == "__main__":
    main()

