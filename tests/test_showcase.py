import asyncio
import base64
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from showcase import benchmark, core, vision_eval, voice_eval

class ShowcaseTests(unittest.TestCase):
    def test_budget_shared_across_instances_and_reserved_failures(self):
        with tempfile.TemporaryDirectory() as f:
            path=Path(f)
            a,b=core.Budget(path),core.Budget(path)
            a.reserve("vision","case",24_000_000)
            with self.assertRaises(RuntimeError):
                b.reserve("vision","case",1)
            with self.assertRaises(RuntimeError):
                b.reserve("vision","next",2_000_000)
            a.settle("vision","case",100)
            b.reserve("vision","next",1_000_000)
            self.assertEqual(b.report()["vision"]["unsettled_upper_estimate_usd"],1)

    def test_benchmark_blinds_answers_and_keeps_paired_ids(self):
        a=list(benchmark.requests(6,2,core.MODELS["sol"],start=4))
        b=list(benchmark.requests(6,2,core.MODELS["astra"],start=4))
        self.assertEqual([x["custom_id"] for x in a],[x["custom_id"] for x in b])
        self.assertEqual(len(a),36)
        self.assertEqual(a[0]["custom_id"],"004-0-direct")
        self.assertEqual(len({x["custom_id"] for x in a}),36)
        self.assertNotIn("expected",json.dumps(a))
        self.assertEqual(benchmark.fixture(11),benchmark.fixture(11))
        for i in range(1000):
            case=benchmark.fixture(i)
            self.assertTrue(case["expected"])

    def test_benchmark_counts_missing_duplicate_and_unrelated_evidence(self):
        f=benchmark.fixture(4)
        item=next(row for row in f["rows"] if row["group"]==f["selector"])
        def response(method,evidence):
            return {"custom_id":f"004-0-{method}","response":{"body":
                    {"status":"completed","output":[{"type":"message","content":[{"type":"output_text",
                    "text":json.dumps({"answer":f["expected"],"evidence":evidence})}]}],
                     "usage":{"input_tokens":100,"output_tokens":20}}}}
        rows=[response("direct",[item["id"]]),response("lookup",["unrelated"])]
        result=benchmark.score(core.MODELS["sol"],rows,1,1,start=4)
        self.assertEqual(result["groups"]["direct"]["correct"],1)
        self.assertEqual(result["groups"]["lookup"]["correct"],0)
        self.assertEqual(result["groups"]["verified"]["scheduled"],1)
        self.assertEqual(result["groups"]["verified"]["accuracy"],0)
        with self.assertRaises(ValueError):
            benchmark.score(core.MODELS["sol"],[rows[0],rows[0]],1,1,start=4)

    def test_vision_captures_and_computes_paired_counts(self):
        with tempfile.TemporaryDirectory() as f:
            name,label,images,prompt=vision_eval.build_case(1,Path(f),[])
            self.assertEqual(label,"missing_face")
            self.assertEqual(set(images),set(vision_eval.VIEWS))
            self.assertTrue(all(v.stat().st_size>100 for v in images.values()))
            message=vision_eval.images_message("Judge the missing face",images)
            self.assertEqual(sum(v["type"]=="input_image" for v in message[0]["content"]),4)
            r=vision_eval.summary([{"model":"m","expected":label,"fixed":{"label":"intact"},
                                     "active":{"label":label}}])
            self.assertEqual(r["m"]["active_only"],1)
            self.assertEqual(r["m"]["fixed_correct"],0)

    def test_voice_uses_server_reported_billable_seconds(self):
        self.assertEqual(voice_eval.usage_cost({"seconds":60,"active_seconds":40,"paused_seconds":20}),40000)
        self.assertEqual(voice_eval.usage_cost({"seconds":60}),50000)
        self.assertIsNone(voice_eval.usage_cost({}))

    def test_websocket_audio_transcript_close_and_receipt(self):
        class Socket:
            def __init__(self):
                self.events=asyncio.Queue()
                self.calls=[]
            async def __aenter__(self):return self
            async def __aexit__(self,*exc):pass
            async def send(self,data):
                item=json.loads(data)
                typ=item["type"]
                self.calls.append(typ)
                if typ=="session.start":
                    await self.events.put({"type":"session.started","session":{"id":"private"}})
                elif typ=="session.input_audio.append" and self.calls.count(typ)==1:
                    for row in [
                        {"type":"session.input_transcript.delta","delta":"Which clock measures proper time?"},
                        {"type":"session.output_transcript.delta","delta":"The comoving clock."},
                        {"type":"session.output_audio.delta","delta":base64.b64encode(b"\0\1"*320).decode()},
                    ]:
                        await self.events.put(row)
                elif typ=="session.close":
                    await self.events.put({"type":"session.closed","usage":{"seconds":3}})
            async def recv(self):
                return json.dumps(await self.events.get())
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"prompts").mkdir()
            (root/"prompts"/"2.pcm").write_bytes(b"\0\1"*960)
            sock=Socket()
            with patch.object(voice_eval,"connect",return_value=sock),patch.object(voice_eval,"api_key",return_value="fixture"):
                result=asyncio.run(voice_eval.run_case(root,core.Budget(root),0,[2],silence_seconds=.08))
            self.assertTrue(result["passed"])
            self.assertEqual(result["audio_bytes"],640)
            self.assertEqual(result["voice_duration_receipt"],{"seconds":3})
            self.assertEqual(sock.calls[-1],"session.close")
            self.assertNotIn("private",(root/"session-000/events.json").read_text())

