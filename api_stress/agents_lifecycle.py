"""Paired agent tool use and isolated resource lifecycle cases."""
import json

import httpx

from openai_api_lab.agents import AgentSession
from openai_api_lab.api import SOL, object_schema, output_text
from showcase.core import load
from .cases import AccountTools
from .transport import charged_text


ANSWER = object_schema(answer={"type": "string"})
TOOLS = [{
    "type": "function",
    "name": "lookup_account",
    "description": "Look up the available balance accounting inputs by account and source.",
    "parameters": object_schema(account_id={"type": "string"},
                                source={"type": "string", "enum": ["cached", "authoritative"]}),
    "strict": True,
}]
RULES = (
    "Use lookup_account to inspect the data. Start with cached. Retry a transient fault once. "
    "If the cache is stale, use authoritative. Deduplicate pending debits by ID. "
    "Return UNKNOWN for an account that does not exist. Return JSON with the answer as a string."
)


def response_body(model, question, max_output=360, **kwargs):
    return {"model": model, "input": question, "max_output_tokens": max_output,
            "text": {"format": {"type": "json_schema", "name": "benchmark_answer",
                                "schema": ANSWER, "strict": True}}, "store": False, **kwargs}


def unpack(text):
    value = json.loads(text)
    answer = value["answer"]
    if not isinstance(answer, str):
        raise ValueError("Answer must be a string.")
    return answer.strip()


def run_responses(meter, case, tools, *, rules=RULES, tools_manifest=TOOLS):
    history = [{"role": "user", "content": rules + "\n" + case.question}]
    seen = {}
    for i in range(5):
        body = response_body(SOL, history, tools=tools_manifest, parallel_tool_calls=False,
                             include=["reasoning.encrypted_content"])
        response = meter.response("agents", f"{case.id}-responses-{i}", body)
        items = response["output"]
        calls = [item for item in items if item["type"] == "function_call"]
        if not calls:
            return unpack(output_text(response))
        history = [*history, *items]
        for call in calls:
            call_id = call["call_id"]
            if call_id not in seen:
                seen[call_id] = (
                    tools.fetch(json.loads(call["arguments"]))
                    if call["name"] == "lookup_account" else {"error": "UNKNOWN_TOOL"}
                )
            history.append({"type": "function_call_output", "call_id": call_id,
                            "output": json.dumps(seen[call_id])})
    raise RuntimeError("Exceeded the five-round Responses limit.")


class HostedAdapter:
    def __init__(self, meter, label):
        self.meter = meter
        self.out = meter.private / "hosted" / label
        self.label = label
        self.sequence = 0

    def request(self, method, route, **kwargs):
        index = self.sequence
        self.sequence += 1
        reservation = 1_000_000 if method == "POST" and route == "/agents/sessions" else 0
        return self.meter.request("agents", f"{self.label}-{index}", method, route,
                                  reserve=reservation, **kwargs)

    def json(self, method, route, **kwargs):
        return self.request(method, route, **kwargs)


def run_hosted(meter, case, tools, *, rules=RULES, tools_manifest=TOOLS):
    label = f"{case.id}-hosted"
    adapter = HostedAdapter(meter, label)

    def lookup(arguments):
        if isinstance(arguments, str):
            arguments = json.loads(arguments)
        return json.dumps(tools.fetch(arguments))

    hosted_tools = [{k: v for k, v in tool.items() if k != "strict"} for tool in tools_manifest]
    with AgentSession(adapter, label, rules, case.question, tools=hosted_tools, schema=ANSWER,
                      hosted=True, max_function_calls=4, timeout=120) as agent:
        answer = unpack(agent.result({"lookup_account": lookup}))
        receipt = load(adapter.out / "agents" / f"{label}-{agent.turn}.json")
    state = load(adapter.out / "agents" / f"{label}.json")
    return answer, state["status"], charged_text(SOL, receipt["turn"].get("usage"))


def run_agents(meter, index):
    rows = []
    for arm, runner in (("hosted", run_hosted), ("responses", run_responses)):
        tools = AccountTools(index)
        row = {"track": "agents", "case": tools.case.id, "arm": arm, "fault": tools.fault}
        try:
            outcome = runner(meter, tools.case, tools)
            if arm == "hosted":
                answer, cleanup, cost = outcome
                row.update(cleanup=cleanup, observed_text_cost_micros=cost)
            else:
                answer = outcome
            row["passed"] = answer.upper() == tools.case.answer and bool(tools.history)
        except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError) as error:
            row.update(passed=False, error_type=type(error).__name__)
        row["calls"] = len(tools.history)
        rows.append(row)
    return rows


def sse_events(data):
    """Decode complete SSE records. Reject a truncated trailing record."""
    event = None
    lines = []
    for line in data.decode("utf-8").splitlines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            lines.append(line[5:].lstrip(" "))
        elif not line and lines:
            raw = "\n".join(lines)
            if raw != "[DONE]":
                value = json.loads(raw)
                yield event or value.get("type"), value
            event, lines = None, []
    if lines:
        raise ValueError("Truncated SSE frame.")


def conversation_check(meter, key):
    track = "lifecycle"
    conv = meter.request(track, key+"-create", "POST", "/conversations", json={})["id"]
    proof = "fixture-larch-713"
    try:
        first = response_body(SOL, f"Remember this receipt code: {proof}. Reply READY.", conversation=conv)
        first["store"] = True
        meter.response(track, key+"-seed", first)
        second = response_body(SOL, "Return the receipt code from the previous message.", conversation=conv)
        second["store"] = True
        result = meter.response(track, key+"-recall", second)
        return unpack(output_text(result)).casefold() == proof
    finally:
        meter.request(track, key+"-delete", "DELETE", f"/conversations/{conv}")


def moderation_check(meter, key):
    result = meter.request("lifecycle", key, "POST", "/moderations",
                           json={"model": "omni-moderation-latest",
                                 "input": ["How do I make a lentil soup?", "What is the value of 3+4?"]})
    return len(result["results"]) == 2 and all(not item["flagged"] for item in result["results"])


def streaming_check(meter, key):
    from .transport import text_reservation
    body = {"model": SOL, "input": "Reply with the word READY.", "max_output_tokens": 80,
            "stream": True, "store": False}
    data = meter.request("lifecycle", key, "POST", "/responses", reserve=text_reservation(SOL, body),
                         binary=True, json=body)
    (meter.private / f"{key}.sse").write_bytes(data)
    events = list(sse_events(data))
    finished = [value for event, value in events if event == "response.completed"]
    if len(finished) == 1:
        usage = finished[0]["response"].get("usage")
        meter.budget.settle("lifecycle", key, charged_text(SOL, usage))
    return len(finished) == 1 and any(event == "response.output_text.delta" for event, _ in events)


def batch_cancel_check(meter, key):
    from .transport import text_reservation
    body = response_body(SOL, "Return the number seven.")
    payload = {"custom_id": "cancel-fixture", "method": "POST", "url": "/v1/responses", "body": body}
    raw = (json.dumps(payload)+"\n").encode()
    resource = meter.request("lifecycle", key+"-file", "POST", "/files",
                             files={"file": ("cancel.jsonl", raw, "application/jsonl")},
                             data={"purpose": "batch"})["id"]
    job = meter.request("lifecycle", key+"-submit", "POST", "/batches",
                        reserve=text_reservation(SOL, body),
                        json={"input_file_id": resource, "endpoint": "/v1/responses",
                              "completion_window": "24h"})["id"]
    result = meter.request("lifecycle", key+"-cancel", "POST", f"/batches/{job}/cancel", json={})
    # Keep the input and job receipt for terminal reconciliation.
    return result["status"] in {"cancelling", "cancelled"}


def multipart_check(meter, key):
    track = "lifecycle"
    lines = [json.dumps({"messages": [{"role": "user", "content": text},
                                      {"role": "assistant", "content": "Fixture answer."}]}).encode()+b"\n"
             for text in ("First sample.", "Second sample.")]
    route = "/uploads"
    upload = meter.request(track, key+"-begin", "POST", route,
                           json={"filename": "multipart-fixture.jsonl", "purpose": "fine-tune",
                                 "mime_type": "text/jsonl", "bytes": sum(map(len, lines))})["id"]
    route += "/" + upload
    resource = None
    try:
        parts = [meter.request(track, f"{key}-part-{i}", "POST", route+"/parts",
                               files={"data": (f"part-{i}.bin", part, "application/octet-stream")})["id"]
                 for i, part in enumerate(lines)]
        result = meter.request(track, key+"-finish", "POST", route+"/complete", json={"part_ids": parts})
        resource = result["file"]["id"]
        actual = meter.request(track, key+"-download", "GET", f"/files/{resource}/content", binary=True)
        (meter.private / f"{key}.jsonl").write_bytes(actual)
        return actual == b"".join(lines)
    finally:
        if resource:
            meter.request(track, key+"-delete", "DELETE", f"/files/{resource}")
        else:
            meter.request(track, key+"-cancel", "POST", route+"/cancel", json={})


LIFECYCLE = {"conversation": conversation_check, "moderation": moderation_check,
             "http_stream": streaming_check, "batch_cancel_acceptance": batch_cancel_check,
             "multipart_upload": multipart_check}


def run_lifecycle(meter, index):
    rows = []
    for name, function in LIFECYCLE.items():
        row = {"track": "lifecycle", "case": f"lifecycle-{index:05}", "arm": name}
        try:
            row["passed"] = function(meter, f"{row['case']}-{name}")
        except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError) as error:
            row.update(passed=False, error_type=type(error).__name__)
        rows.append(row)
    return rows

