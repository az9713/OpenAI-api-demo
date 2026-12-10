import base64
import io
import json
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import httpx
from PIL import Image

from openai_api_lab.agents import evidence_tracker, maintain_repo, validate_repo_index
from openai_api_lab.api import API, ASTRA, SOL, model_cost
from openai_api_lab.experiments import batch_collect, batch_submit, experiment_analyst, score_batch
from openai_api_lab.fixtures import create_fixtures
from openai_api_lab.grid_analysis import analyze
from openai_api_lab.media_labs import audio_chapters, storyboard, wav_segments
from openai_api_lab.text_labs import archive, deep_dive, render_deep_dive, transcript_lines
from openai_api_lab.tutor import create_app, gamma
from openai_api_lab.vision import make_cases, render, vision_trial


def response(text, *items, note=(), model=SOL):
    return {"status": "completed", "model": model, "usage": {"input_tokens": 50, "output_tokens": 10},
            "output": [*items, {"type": "message", "role": "assistant",
                                "content": [{"type": "output_text", "text": text, "annotations": list(note)}]}]}


def png():
    target = io.BytesIO()
    Image.new("RGB", (32, 32), "blue").save(target, format="PNG")
    return target.getvalue()


class LabTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.fixture = create_fixtures(self.root / "fixtures")
        self.out = self.root / "out"
        self.requests = []

    def api(self, routes):
        def dispatch(request):
            self.assertTrue(request.url.path.startswith("/v1/"))
            path = request.url.path[3:]
            key = (request.method, path)
            self.requests.append(key)
            self.assertEqual(request.headers["Authorization"], "Bearer sk-fixture")
            self.assertIn(key, routes, f"Unexpected API request: {key}")
            result = routes[key]
            if callable(result):
                result = result(request)
            if isinstance(result, httpx.Response):
                return result
            if isinstance(result, bytes):
                return httpx.Response(200, content=result)
            return httpx.Response(200, json=result)

        return API("sk-fixture", self.out, transport=httpx.MockTransport(dispatch))

    def test_01_deep_dive_renders_source_link(self):
        payload = {"title": "Test <b>", "sections": [{"title": "Evidence", "takeaway": "Valid", "evidence_ids": [2]}]}
        with self.api({("POST", "/responses"): response(json.dumps(payload))}) as api:
            result = deep_dive(api, self.fixture / "transcript.txt", "https://example.org/watch?v=demo&t=3")
        report = result.read_text(encoding="utf-8")
        self.assertIn("v=demo&amp;t=32", report)
        self.assertIn("Test &lt;b&gt;", report)

    def test_01_rejects_invalid_evidence(self):
        blocks = transcript_lines("[00:15] First.")
        with self.assertRaises(ValueError):
            render_deep_dive({"title": "Test", "sections": [{"evidence_ids": [2]}]}, blocks)
        with self.assertRaises(ValueError):
            transcript_lines("[00:15] First.\n[00:05] Second.")

    def test_02_archive_runs_both_paths_and_cleans_up(self):
        corpus = self.root / "mini"
        corpus.mkdir()
        (corpus / "fact.txt").write_text("Max load is 6.", encoding="utf-8")
        cases = self.root / "cases.json"
        cases.write_text('[{"query":"What is max load?","expected":"fact.txt"}]', encoding="utf-8")
        with self.api({
            ("POST", "/embeddings"): {"data": [{"index": 0, "embedding": [1, 0]}]},
            ("POST", "/files"): {"id": "file-test"},
            ("POST", "/vector_stores"): {"id": "vs_test"},
            ("POST", "/vector_stores/vs_test/file_batches"): {"id": "batch", "status": "completed"},
            ("DELETE", "/vector_stores/vs_test"): {"deleted": True},
            ("DELETE", "/files/file-test"): {"deleted": True},
            ("POST", "/responses"): response("6", {"type": "file_search_call", "results": [{"filename": "fact.txt"}]}),
        }) as api:
            report = json.loads(archive(api, corpus, cases).read_text(encoding="utf-8"))
        self.assertEqual(report["embeddings"]["document_recall_at_5"], 1)
        self.assertEqual(report["file_search"]["document_recall_at_5"], 1)
        self.assertIn(("DELETE", "/files/file-test"), self.requests)

    def agent_routes(self, text, action=None, followup=None):
        state = {"turn": "turn_1", "status": "waiting" if action else "completed"}
        path = "/agents/sessions/agent_test"

        def start(request):
            self.assertEqual(request.headers["openai-beta"], "agents=v1")
            body = json.loads(request.content)
            self.assertFalse(body["stream"])
            if action:
                self.assertEqual(set(body["agent"]["text"]["format"]), {"type", "schema"})
            return {"id": "agent_test"}

        def session(_):
            if state["status"] == "waiting":
                return {"status": "requires_action", "required_actions": [action]}
            return {"status": "idle", "required_actions": []}

        def events(request):
            for event in json.loads(request.content)["events"]:
                if event["type"] == "agent.session.input.tool_result":
                    self.assertEqual(event["call_id"], action["call_id"])
                    self.assertTrue(event["success"])
                    if action["name"] == "render_view":
                        self.assertTrue(event["output"][1]["image_url"].startswith("data:image/png;base64,"))
                    state["status"] = "completed"
                elif event["type"] == "agent.session.input.message":
                    state["turn"] = "turn_2"
                else:
                    self.fail(f"Unexpected event: {event['type']}")
            return httpx.Response(202, headers={"Content-Type": "application/json"})

        return {
            ("POST", "/agents/sessions"): start,
            ("GET", path): session,
            ("GET", path + "/turns"): lambda _: {"data": [{"id": state["turn"], "status": state["status"]}]},
            ("GET", path + "/turns/turn_1/items"): {"data": response(text)["output"]},
            ("GET", path + "/turns/turn_2/items"): {"data": response(followup or "Review complete")["output"]},
            ("POST", path + "/events"): events,
            ("DELETE", path): {"deleted": True},
        }

    def test_03_evidence_with_agent_tool_and_citation_validation(self):
        url = "https://example.org/release"
        web = response("A release note supports this.", note=[{"type": "url_citation", "url": url}])
        action = {"type": "function_call", "call_id": "search_1", "turn_id": "turn_1",
                  "name": "search_evidence", "arguments": {"query": "Check the release."}}
        routes = self.agent_routes(json.dumps({"verdict": "supported", "reasoning": "Release notes",
                                               "urls": [url, "https://example.org/unseen"]}), action)
        routes["POST", "/responses"] = web
        with self.api(routes) as api:
            result = json.loads(evidence_tracker(api, ["Release was documented."]).read_text(encoding="utf-8"))
        self.assertEqual(result[0]["agent"]["uncorrelated_urls"], ["https://example.org/unseen"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg unavailable")
    def test_04_audio_ffmpeg_chunk_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            windows = list(wav_segments(self.fixture / "audio-test-tone.wav", Path(directory), seconds=1))
            self.assertEqual([i for i, _ in windows], [0, 1])

    def test_04_pcm_audio_without_ffmpeg(self):
        source = self.fixture / "audio-test-tone.wav"
        with patch("openai_api_lab.media_labs.shutil.which", return_value=None):
            with tempfile.TemporaryDirectory() as directory:
                windows = list(wav_segments(source, Path(directory), seconds=1))
                self.assertEqual([i for i, _ in windows], [0, 1])
                with wave.open(str(windows[1][1]), "rb") as segment:
                    self.assertEqual(segment.getframerate(), 16000)
                    self.assertEqual(segment.getnframes(), 16000)
            self.assert_audio_pipeline(source)

    def assert_audio_pipeline(self, source):
        chapters = {"chapters": [{"segment": 1, "title": "Intro", "summary": "Mock"}], "narration": "Test."}
        with self.api({
            ("POST", "/audio/transcriptions"): {"text": "Test recording."},
            ("POST", "/responses"): response(json.dumps(chapters)),
            ("POST", "/audio/speech"): b"ID3smoke-test",
        }) as api:
            result = audio_chapters(api, source)
        self.assertTrue(result.read_bytes().startswith(b"ID3"))
        report = json.loads((self.out / "audio-chapters.json").read_text(encoding="utf-8"))
        self.assertEqual(report["chapters"][0]["start_seconds"], 0)

    def test_05_vision_uses_render_tool_and_scores(self):
        self.assertEqual(len(make_cases()), 12)
        scene = make_cases()[1]
        front = render(scene, "front", self.root / "front.png").read_bytes()
        back = render(scene, "rear", self.root / "rear.png").read_bytes()
        self.assertNotEqual(front, back)
        action = {"type": "function_call", "call_id": "render_1", "turn_id": "turn_1",
                  "name": "render_view", "arguments": {"view": "rear"}}
        text = json.dumps({"label": "intact", "evidence": "No defect", "uncertainty": "low"})
        routes = self.agent_routes(text, action)
        routes["POST", "/responses"] = response(text)
        with self.api(routes) as api:
            result = json.loads(vision_trial(api, count=1).read_text(encoding="utf-8"))
        self.assertEqual(result["entries"][0]["active_views"], ["front", "rear"])
        self.assertEqual(result["accuracy"], {"single": 1, "fixed": 1, "active": 1})

    def test_06_remote_grid_ranking_matches_local(self):
        csv = self.fixture / "grid.csv"
        reference = self.root / "reference"
        analyze(csv, reference)
        files = iter(({"id": "file-script"}, {"id": "file-grid"}))
        citations = [{"type": "container_file_citation", "container_id": "cntr_test",
                      "file_id": "ref_" + name, "filename": name} for name in ("ranking.json", "heatmap.png")]
        with self.api({
            ("POST", "/files"): lambda _: next(files),
            ("POST", "/responses"): response("Ranked the data.", {
                "type": "code_interpreter_call", "container_id": "cntr_test"
            }, note=citations),
            ("GET", "/containers/cntr_test/files/ref_ranking.json/content"): (reference / "ranking.json").read_bytes(),
            ("GET", "/containers/cntr_test/files/ref_heatmap.png/content"): (reference / "heatmap.png").read_bytes(),
            ("DELETE", "/files/file-script"): b"",
            ("DELETE", "/files/file-grid"): b"",
            ("DELETE", "/containers/cntr_test"): b"",
        }) as api:
            result = experiment_analyst(api, csv)
        leader = json.loads(result.read_text(encoding="utf-8"))[0]
        self.assertEqual((leader["temperature"], leader["soft_weight"]), (4, 0.4))

    def test_07_storyboard_uses_reference_edit_after_first_shot(self):
        image = {"data": [{"b64_json": base64.b64encode(png()).decode()}]}
        with self.api({("POST", "/images/generations"): image, ("POST", "/images/edits"): image}) as api:
            gallery = storyboard(api, count=2)
        self.assertIn("shot-02.png", gallery.read_text(encoding="utf-8"))
        with Image.open(gallery.parent / "shot-02.png") as result:
            self.assertEqual(result.size, (32, 32))
        self.assertEqual(len(self.requests), 2)

    def test_08_voice_session_and_symbolic_delegation(self):
        routes = {
            ("POST", "/live/sessions"): {"session": {"id": "live_test"}, "transport": {"sdp": "v=0\r\n"}},
            ("POST", "/responses"): response('{"beta":"0.8"}'),
            ("POST", "/live/sessions/live_test/hangup"): b"",
        }
        with create_app(lambda: self.api(routes)).test_client() as client:
            page = client.get("/").text
            access = page.split('name="lab-access" content="')[1].split('"')[0]
            headers = {"X-Lab-Access": access}
            self.assertEqual(client.post("/session", json={"sdp": "v=0"}).status_code, 403)
            connected = client.post("/session", json={"sdp": "v=0"}, headers=headers)
            self.assertEqual(connected.status_code, 200)
            token = connected.json["token"]
            result = client.post("/solve", json={"token": token, "transcript": "Compute gamma at 0.8 c."}, headers=headers)
            self.assertIn("5/3", result.json["result"])
            self.assertEqual(client.post("/end", json={"token": token}, headers=headers).status_code, 204)
        self.assertEqual(gamma("3/5")["exact_gamma"], "5/4")
        with self.assertRaises(ValueError):
            gamma("1/1")

    def test_09_repository_verifies_downloaded_patch_and_followup(self):
        fixture = self.fixture / "repo"
        html = (fixture / "index.html").read_text(encoding="utf-8").replace("draft-", "")
        path = "/agents/sessions/agent_test/artifacts"
        routes = self.agent_routes("Validated three local links.")
        routes.update({
            ("GET", path): {"data": [{"path": "/workspace/outputs/index.html", "id": "a_index"},
                                     {"path": "/workspace/outputs/validation.txt", "id": "a_validate"}]},
            ("GET", path + "/a_index/content"): html.encode(),
            ("GET", path + "/a_validate/content"): b"OK",
        })
        with self.api(routes) as api:
            result = maintain_repo(api, fixture)
        self.assertIn('+<li><a href="audio.html">', result.read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            validate_repo_index('<a href="a">x</a><a href="a">y</a>', ["a", "b"])

    def test_10_batch_submit_collect_and_price(self):
        files = iter(({"id": "file-sol"}, {"id": "file-astra"}))
        batches = iter(({"id": "batch-sol"}, {"id": "batch-astra"}))
        body = response("64 by 64")
        good = {"custom_id": "extraction-01", "response": {"status_code": 200, "body": body}}
        rows = (json.dumps(good) + "\n").encode()
        with self.api({
            ("POST", "/files"): lambda _: next(files),
            ("POST", "/batches"): lambda _: next(batches),
            ("GET", "/batches/batch-sol"): {"status": "completed", "output_file_id": "done-sol"},
            ("GET", "/batches/batch-astra"): {"status": "in_progress"},
            ("GET", "/files/done-sol/content"): rows,
        }) as api:
            manifest = batch_submit(api, self.fixture / "benchmark.json", 1)
            result = json.loads(batch_collect(api, manifest).read_text(encoding="utf-8"))
        self.assertEqual(result["models"][SOL]["accuracy_all_cases"], 1)
        self.assertEqual(result["models"][ASTRA]["status"], "in_progress")
        usage = {"input_tokens": 3000, "output_tokens": 1000}
        self.assertAlmostEqual(100 * (model_cost(SOL, usage, True) + model_cost(ASTRA, usage, True)), 4)
        with self.assertRaises(ValueError):
            score_batch([{"id": "extraction-01", "expected": "64 by 64"}], [good, good])


if __name__ == "__main__":
    unittest.main()
