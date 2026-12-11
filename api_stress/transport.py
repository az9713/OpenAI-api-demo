"""Meter live requests, retain local receipts, and generate only scrubbed exports."""
import json
import os
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from showcase.core import Budget, RATES, api_key, load, save

BASE = "https://api.openai.com/v1"
WAVE_CAPS = {
    "agents": 22, "reasoning": 18, "retrieval": 14, "image": 13,
    "audio": 12, "lifecycle": 11, "replication": 10,
}


def configure(root, remaining):
    if remaining is None:
        raise ValueError("Supply the unused credit verified against billing.")
    try:
        cap_micros = int(Decimal(str(remaining)) * 1_000_000)
    except (InvalidOperation, ValueError, OverflowError) as exc:
        raise ValueError("Credit must be a numeric dollar amount.") from exc
    if not 0 < cap_micros <= 100_000_000:
        raise ValueError("Credit must be greater than zero and at most USD 100.")
    caps = {key: cap_micros * weight // 100 for key, weight in WAVE_CAPS.items()}
    path = root / "credit.json"
    value = {"remaining_verified_micros": cap_micros, "allocations_micros": caps}
    if path.exists() and load(path) != value:
        raise ValueError("This run already has an immutable credit allocation.")
    save(path, value)
    return caps


def check_path(path):
    parts = urlsplit(path)
    if not path.startswith("/") or path.startswith("//") or parts.netloc or parts.scheme:
        raise ValueError("API routes must be relative to the official OpenAI API endpoint.")
    if any(segment in {".", ".."} for segment in parts.path.split("/")):
        raise ValueError("Dotted API path segments are disallowed.")
    return path


def text_reservation(model, body):
    inp, out = RATES[model]
    # Raw context is sent on each turn, so count all tool and transcript data.
    return (len(json.dumps(body, ensure_ascii=False).encode("utf-8")) + 1600)*inp + body["max_output_tokens"]*out


def charged_text(model, usage):
    # Bill all tokens at the uncached rate for conservative accounting.
    if not isinstance(usage, dict) or not {"input_tokens", "output_tokens"} <= usage.keys():
        return None
    inp, out = RATES[model]
    return usage["input_tokens"]*inp + usage["output_tokens"]*out


class Meter:
    def __init__(self, root, caps, *, transport=None):
        self.root = root
        self.budget = Budget(root, caps=caps)
        self.client = httpx.Client(base_url=BASE, timeout=90, follow_redirects=False,
                                   headers={"Authorization": "Bearer " + (api_key() if transport is None else "mock")},
                                   transport=transport)
        self.serial = 0
        self.private = root / "private"
        self.private.mkdir(parents=True, exist_ok=True)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.client.close()

    def receipt(self, track, key, path, method, status, elapsed, payload=None, provider_id=None):
        self.serial += 1
        save(self.private / "receipts" / f"{track}-{key}-{time.time_ns()}-{self.serial}.json",
             {"route": path, "method": method, "status": status, "elapsed_seconds": elapsed,
              "provider_request_id": provider_id, "response": payload})

    def request(self, track, key, method, path, *, reserve=0, price=None, binary=False, **kwargs):
        route = check_path(path)
        if reserve:
            self.budget.reserve(track, key, reserve)
        begin = time.monotonic()
        try:
            response = self.client.request(method, route, **kwargs)
        except httpx.TransportError:
            self.receipt(track, key, route, method, "transport_error", time.monotonic()-begin)
            raise
        is_json = response.headers.get("content-type", "").startswith("application/json")
        result = response.json() if is_json else None
        self.receipt(track, key, route, method, response.status_code, time.monotonic()-begin,
                     result if not binary or not response.is_success else {"bytes": len(response.content)},
                     response.headers.get("x-request-id"))
        if reserve and price is not None and response.is_success:
            self.budget.settle(track, key, price(result or {}))
        response.raise_for_status()
        return response.content if binary else result

    def response(self, track, key, body):
        model = body["model"]
        return self.request(track, key, "POST", "/responses", reserve=text_reservation(model, body),
                            price=lambda data: charged_text(model, data.get("usage")), json=body)

