import base64
import json
import mimetypes
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://api.openai.com/v1"
SOL = "gpt-6.2-sol"
ASTRA = "gpt-6.2-astra"
RATES = {SOL: (2, 10, 0.10), ASTRA: (8, 40, 0.40)}


def project_key(env_file=ROOT / ".env"):
    key = dotenv_values(env_file, interpolate=False).get("OPENAI_API_KEY", "")
    if not key or not key.startswith("sk-"):
        raise RuntimeError("Set OPENAI_API_KEY in the selected local environment file.")
    return key


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def write_text(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")
    return path


def output_text(response):
    return "".join(
        part["text"]
        for item in response.get("output", [])
        if item["type"] == "message"
        for part in item["content"]
        if part["type"] == "output_text"
    )


def annotations(response):
    return [
        annotation
        for item in response.get("output", [])
        if item["type"] == "message"
        for part in item["content"]
        for annotation in part.get("annotations", [])
    ]


def image_input(path):
    mime = mimetypes.guess_type(path.name)[0]
    if mime not in {"image/png", "image/jpeg", "image/webp", "image/gif"}:
        raise ValueError(f"Unsupported image format: {path.suffix}")
    if path.stat().st_size > 5_000_000:
        raise ValueError(f"Image exceeds this lab's 5 MB input limit: {path.name}")
    encoded = base64.b64encode(path.read_bytes()).decode()
    return {"type": "input_image", "image_url": f"data:{mime};base64,{encoded}"}


def model_cost(model, usage, batch=False):
    if model not in RATES or not usage:
        return None
    input_rate, output_rate, cached_rate = RATES[model]
    incoming, outgoing = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
    # Long-context rate applies to the full request.
    long_context = incoming > 272_000
    cost = (
        ((incoming - cached) * input_rate + cached * cached_rate) * (2 if long_context else 1)
        + outgoing * output_rate * (1.5 if long_context else 1)
    ) / 1_000_000
    return cost / 2 if batch else cost


class APIError(RuntimeError):
    def __init__(self, method, path, status, code):
        self.status = status
        super().__init__(f"{method} {path}: HTTP {status} ({code})")


class API:
    def __init__(self, key, out, *, transport=None):
        self.key = key
        self.out = out
        self.client = httpx.Client(
            base_url=BASE, headers={"Authorization": f"Bearer {key}"},
            timeout=90, transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.client.close()

    def request(self, method, path, **kwargs):
        started = time.monotonic()
        response = self.client.request(method, path, **kwargs)
        data = (response.json()
                if response.content and "application/json" in response.headers.get("content-type", "")
                else None)
        usage = data.get("usage") if isinstance(data, dict) else None
        body = kwargs.get("json") or {}
        model = body.get("model") or (kwargs.get("data") or {}).get("model")
        record = {
            "method": method, "path": path, "model": model, "status": response.status_code,
            "seconds": round(time.monotonic() - started, 3), "usage": usage,
            "estimated_text_model_usd": model_cost(model, usage),
        }
        self.out.mkdir(parents=True, exist_ok=True)
        with (self.out / "usage.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(record) + "\n")
        if response.is_error:
            code = ((data or {}).get("error") or {}).get("code") or "request_failed"
            raise APIError(method, path, response.status_code, code)
        return response

    def json(self, method, path, **kwargs):
        return self.request(method, path, **kwargs).json()

    def response(self, input, *, model=SOL, schema=None, tokens=1400, **options):
        payload = {"model": model, "input": input, "max_output_tokens": tokens, "store": False, **options}
        if schema:
            payload["text"] = {"format": {"type": "json_schema", "name": "lab_result", "strict": True, "schema": schema}}
        result = self.json("POST", "/responses", json=payload)
        if result.get("status") != "completed":
            raise RuntimeError(f"Response did not complete: {result.get('status')} {result.get('incomplete_details') or ''}")
        return result

    def file(self, path, purpose):
        with path.open("rb") as stream:
            return self.json("POST", "/files", data={"purpose": purpose}, files={"file": (path.name, stream)})["id"]


def object_schema(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


STRING = {"type": "string"}
IDENTIFIER = {"type": "integer"}
