import io
import json
import struct
import tempfile
import unittest
import wave
from pathlib import Path

import httpx

from api_stress.agents_lifecycle import multipart_check, run_agents, sse_events
from api_stress.cases import AccountTools, policy_case, rational_correct, reasoning
from api_stress.experiments import cosine, noise_wav
from api_stress.reason_batch import design, grade
from api_stress.report import render, sanitized
from api_stress.transport import Meter, check_path, configure
from openai_api_lab.api import ASTRA, SOL
from showcase.core import Budget


class StressTests(unittest.TestCase):
    def test_budget_weighting_and_immutability(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            caps = configure(path, "80")
            self.assertEqual(sum(caps.values()), 80_000_000)
            with self.assertRaises(ValueError):
                configure(path, "81")
            budget = Budget(path, caps=caps)
            budget.reserve("agents", "case", caps["agents"])
            with self.assertRaises(RuntimeError):
                budget.reserve("agents", "other", 1)
            self.assertEqual(budget.report()["agents"]["unsettled_upper_estimate_usd"], 17.6)

    def test_path_validation(self):
        self.assertEqual(check_path("/responses"), "/responses")
        for route in ("https://example.com/responses", "//example.com", "/../escape"):
            with self.assertRaises(ValueError):
                check_path(route)

    def test_paid_response_receipt_is_private(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def transport(request):
                self.assertEqual(str(request.url), "https://api.openai.com/v1/responses")
                return httpx.Response(200, json={"usage": {"input_tokens": 30, "output_tokens": 40}},
                                      headers={"x-request-id": "receipt-fixture"})

            with Meter(root, configure(root, "1"), transport=httpx.MockTransport(transport)) as meter:
                meter.response("reasoning", "key", {"model": SOL, "input": "fixture", "max_output_tokens": 50})
                self.assertEqual(meter.budget.report()["reasoning"]["observed_token_cost_usd"], 0.00046)
            receipt = next((root / "private" / "receipts").glob("*.json"))
            self.assertIn("receipt-fixture", receipt.read_text(encoding="utf-8"))

    def test_fault_scenarios(self):
        transient = AccountTools(1)
        self.assertTrue(transient.lookup(transient.code, "cached")["retryable"])
        self.assertTrue(transient.lookup(transient.code, "cached")["current"])
        stale = AccountTools(2)
        self.assertFalse(stale.lookup(stale.code, "cached")["current"])
        self.assertTrue(stale.lookup(stale.code, "authoritative")["current"])
        duplicate = AccountTools(3)
        pending = duplicate.lookup(duplicate.code, "cached")["pending"]
        self.assertEqual(len({row["id"] for row in pending}), 1)
        self.assertEqual(AccountTools(4).case.answer, "UNKNOWN")

    def test_paired_agent_contract_preserves_tool_results_and_cleanup(self):
        account = AccountTools(2)
        answer_text = json.dumps({"answer": account.case.answer})
        body = {"input_tokens": 5, "output_tokens": 10}
        content = [{"type": "output_text", "text": answer_text}]
        call = {"type": "function_call", "name": "lookup_account", "call_id": "call-test",
                "arguments": json.dumps({"account_id": account.code, "source": "authoritative"})}
        state = {"tool_reply": False, "closed": False}

        def transport(request):
            path = request.url.path.removeprefix("/v1")
            payload = json.loads(request.content) if request.content else {}
            if request.method == "POST" and path == "/agents/sessions":
                self.assertEqual(payload["environment"]["type"], "openai_hosted")
                return httpx.Response(200, json={"id": "agent-test"})
            if path == "/agents/sessions/agent-test" and request.method == "GET":
                action = {**call, "turn_id": "turn-test"}
                return httpx.Response(200, json={"status": "idle", "required_actions": [action]})
            if path.endswith("/events"):
                sent = payload["events"][0]
                self.assertEqual(sent["type"], "agent.session.input.tool_result")
                self.assertTrue(json.loads(sent["output"])["current"])
                state["tool_reply"] = True
                return httpx.Response(200, json={})
            if path.endswith("/turns"):
                self.assertTrue(state["tool_reply"])
                return httpx.Response(200, json={"data": [{"id": "turn-test", "status": "completed",
                                                          "usage": body}]})
            if path.endswith("/items"):
                return httpx.Response(200, json={"data": [{"type": "message", "role": "assistant",
                                                           "content": content}]})
            if request.method == "DELETE":
                state["closed"] = True
                return httpx.Response(200, json={"deleted": True})
            if path == "/responses":
                items = payload["input"]
                if len(items) == 1:
                    return httpx.Response(200, json={"output": [call], "usage": body})
                self.assertEqual(items[-1]["type"], "function_call_output")
                self.assertTrue(json.loads(items[-1]["output"])["current"])
                return httpx.Response(200, json={"output": [{"type": "message", "content": content}],
                                                  "usage": body})
            raise AssertionError(f"Unexpected mock path {path}")

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with Meter(root, configure(root, "10"), transport=httpx.MockTransport(transport)) as meter:
                rows = run_agents(meter, 2)
        self.assertTrue(state["closed"])
        self.assertEqual([row["passed"] for row in rows], [True, True])
        self.assertEqual(rows[0]["cleanup"], "deleted")

    def test_streaming_decoder_and_truncation(self):
        frames = b'event: response.completed\r\ndata: {"response":\r\ndata: {"id":"demo"}}\r\n\r\n'
        self.assertEqual(list(sse_events(frames))[0][1]["response"]["id"], "demo")
        with self.assertRaises(ValueError):
            list(sse_events(frames.rstrip()))

    def test_reasoning_and_batch(self):
        self.assertTrue(rational_correct("3/9", "1/3"))
        self.assertFalse(rational_correct("1/0", "1/3"))
        left, right = (list(design(4, 100, model)) for model in (SOL, ASTRA))
        self.assertEqual([r["custom_id"] for r in left], [r["custom_id"] for r in right])
        self.assertNotIn('"answer": "'+reasoning(100).answer+'"', json.dumps(left))
        self.assertEqual([x["passed"] for x in grade(SOL, [], 100, 4)], [False]*4)
        with self.assertRaises(ValueError):
            grade(SOL, [{"custom_id": "wrong"}], 100, 4)

    def test_retrieval_distractors_and_abstention(self):
        case, files, source = policy_case(0)
        self.assertIn(source, files)
        self.assertIn(case.answer+" days", files[source])
        self.assertEqual(policy_case(3)[0].answer, "UNKNOWN")
        self.assertEqual(cosine([2, 0], [0, 2]), 0.0)

    def test_multipart_upload_orders_parts_and_deletes_file(self):
        class FixtureTransport:
            def __init__(self, root):
                self.private = root
                self.parts = []
                self.deleted = False

            def request(self, track, key, method, path, **data):
                if path == "/uploads":
                    self.total = data["json"]["bytes"]
                    return {"id": "upload-mock"}
                if path.endswith("/parts"):
                    self.parts.append(data["files"]["data"][1])
                    return {"id": f"part-{len(self.parts)}"}
                if path.endswith("/complete"):
                    if data["json"]["part_ids"] != ["part-1", "part-2"]:
                        raise AssertionError("Multipart ordering was lost.")
                    return {"file": {"id": "file-mock"}}
                if path.endswith("/content"):
                    return b"".join(self.parts)
                if method == "DELETE":
                    self.deleted = True
                    return {}
                raise AssertionError("Unexpected multipart request.")

        with tempfile.TemporaryDirectory() as folder:
            client = FixtureTransport(Path(folder))
            self.assertTrue(multipart_check(client, "multipart"))
            self.assertEqual(client.total, sum(map(len, client.parts)))
            self.assertTrue(client.deleted)

    def test_noise_preserves_pcm_format_and_duration(self):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as output:
            output.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            output.writeframes(struct.pack("<5h", 1, 2, 3, 4, 5))
        noisy = noise_wav(buffer.getvalue(), 1)
        with wave.open(io.BytesIO(noisy), "rb") as response:
            self.assertEqual((response.getnframes(), response.getframerate()), (5, 24000))
        self.assertEqual(noisy, noise_wav(buffer.getvalue(), 1))

    def test_noise_rewrites_streaming_wav_length_placeholders(self):
        buffer = io.BytesIO()
        samples = struct.pack("<5h", 1, 2, 3, 4, 5)
        with wave.open(buffer, "wb") as output:
            output.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            output.writeframes(samples)
        data = bytearray(buffer.getvalue())
        struct.pack_into("<I", data, 4, 0xFFFFFFFF)
        struct.pack_into("<I", data, data.index(b"data") + 4, 0xFFFFFFFF)
        repaired = noise_wav(bytes(data), 0)
        with wave.open(io.BytesIO(repaired), "rb") as result:
            self.assertEqual(result.getnframes(), 5)
            self.assertEqual(result.readframes(5), samples)

    def test_report_omits_private_fields(self):
        public = {"track": "agents", "case": "agent-001", "arm": "hosted", "passed": True}
        row = {**public, "provider_id": "do-not-publish", "raw": "do-not-publish"}
        self.assertEqual(sanitized([row]), [public])
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "report.html"
            render([row], {}, "Offline tests", report)
            text = report.read_text(encoding="utf-8")
            self.assertNotIn("do-not-publish", text)
            self.assertIn("Live case results", text)

