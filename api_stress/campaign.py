
"""Run one credit-capped track and export allowlisted evidence."""
import argparse
import re
from pathlib import Path

from showcase.core import load, save
from . import campaign_agents, campaign_media, campaign_reason, campaign_retrieval
from .transport import Meter

CAPS = {"reasoning": 30_000_000, "retrieval": 25_000_000,
        "media": 20_000_000, "agents": 15_000_000}
TRACKS = {"reasoning": campaign_reason.run, "retrieval": campaign_retrieval.run,
          "media": campaign_media.run, "agents": campaign_agents.run}
ROUTES = {"responses", "embeddings", "files", "batches", "vector_stores", "agents",
          "audio", "images"}


class CampaignMeter(Meter):
    def request(self, track, *args, **kwargs):
        return super().request("media" if track in {"image", "audio"} else track, *args, **kwargs)


def endpoint(route):
    parts = route.split("/")[1:]
    if not parts or parts[0] not in ROUTES:
        return "/other"
    family = parts[0]
    if family in {"images", "audio"} and len(parts) == 2 and parts[1] in {
        "generations", "edits", "speech", "transcriptions"
    }:
        return f"/{family}/{parts[1]}"
    if family == "files" and len(parts) == 3 and parts[2] == "content":
        return "/files/{file}/content"
    if family == "vector_stores" and len(parts) >= 3 and parts[2] == "file_batches":
        return "/vector_stores/{store}/file_batches" + ("/{batch}" if len(parts) > 3 else "")
    if family == "agents" and len(parts) >= 2 and parts[1] == "sessions":
        action = next((word for word in parts[3:] if word in {"turns", "close", "cancel"}), "")
        return "/agents/sessions" + ("/{session}" if len(parts)>2 else "") + ("/"+action if action else "")
    return "/"+family+("/{id}" if len(parts) > 1 else "")


def export_receipts(meter, track):
    receipts = []
    for path in sorted((meter.private/"receipts").glob("*.json"), key=lambda item: item.stat().st_mtime_ns):
        data = load(path)
        usage = (data["response"] or {}).get("usage") if isinstance(data["response"], dict) else {}
        counters = {key: usage[key] for key in ("input_tokens", "output_tokens", "total_tokens",
                                                 "prompt_tokens", "completion_tokens")
                    if isinstance(usage, dict) and type(usage.get(key)) is int}
        label = re.sub(r"-\d{16,}-\d+\.json$", "", path.name).removeprefix(track+"-")
        # All labels come from local fixtures. Provider resource IDs only occur in routes.
        if not re.fullmatch(r"[a-zA-Z0-9.-]{1,100}", label):
            label = "<omitted>"
        receipts.append({"sequence": len(receipts)+1, "case_or_operation": label,
                         "endpoint": endpoint(data["route"]), "method": data["method"],
                         "status": data["status"], "seconds": round(data["elapsed_seconds"], 3),
                         "usage": counters})
    return receipts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--track", choices=TRACKS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    root, track = args.out, args.track
    rows = []
    errors = []
    with CampaignMeter(root, {track: CAPS[track]}) as meter:
        try:
            TRACKS[track](meter, rows)
        except Exception as exc:
            errors.append(type(exc).__name__)
        finally:
            budget = meter.budget.report().get(track, {})
            save(root/"results.json", {"track": track, "cap_usd": CAPS[track]/1_000_000,
                                       "budget": budget, "fatal_error_types": errors, "cases": rows})
            receipts = export_receipts(meter, track)
            save(root/"receipts.json", {"track": track, "requests": receipts})
            print(f"{track} exported {len(rows)} result rows and {len(receipts)} HTTP receipts.", flush=True)
    return int(bool(errors) or any(row.get("error_type") for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
