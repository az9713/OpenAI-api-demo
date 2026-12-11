
"""Compare three retrieval strategies on the same corpus and questions."""
import json
import time
from contextlib import contextmanager

from openai_api_lab.api import SOL, annotations, object_schema, output_text
from .agents_lifecycle import response_body
from .campaign_fixtures import normalized_permit, permit_corpus, permit_query, safe_answer
from .experiments import cosine, embedding_rows
from .transport import charged_text, text_reservation

ENTITIES = 80
COUNT = ENTITIES * 3
SCHEMA = object_schema(answer={"type": "string"}, source={"type": "string"})


@contextmanager
def indexed(meter, documents, rows):
    files = []
    store = meter.request("retrieval", "store", "POST", "/vector_stores", reserve=100_000,
                          json={"name": "permit-benchmark",
                                "expires_after": {"anchor": "last_active_at", "days": 1}})["id"]
    try:
        for name, content in documents.items():
            files.append(meter.request("retrieval", "upload", "POST", "/files",
                                       files={"file": (name, content.encode(), "text/plain")},
                                       data={"purpose": "assistants"})["id"])
        route = f"/vector_stores/{store}/file_batches"
        batch = meter.request("retrieval", "index", "POST", route, json={"file_ids": files})
        for _ in range(80):
            if batch["status"] != "in_progress":
                break
            time.sleep(3)
            batch = meter.request("retrieval", "poll", "GET", f"{route}/{batch['id']}")
        if batch["status"] != "completed" or batch["file_counts"]["completed"] != len(files):
            raise RuntimeError("Vector-store ingestion incomplete")
        yield store
    finally:
        for path in [f"/vector_stores/{store}", *[f"/files/{file}" for file in files]]:
            try:
                meter.request("retrieval", "cleanup", "DELETE", path)
            except Exception as exc:
                rows.append({"case": "corpus", "arm": "cleanup", "error_type": type(exc).__name__})


def score(case, arm, candidate, filenames, retrieved, cited):
    answer = normalized_permit(candidate["answer"])
    source = candidate["source"]
    source_correct = source == case.source
    annotation_correct = not case.source or case.source in cited
    return {"case": case.id, "arm": arm, "expected": case.answer, "answer": safe_answer(candidate["answer"]),
            "expected_source": case.source, "source": source if source == "" or source in filenames else "<omitted>",
            "answer_correct": answer == case.answer, "source_correct": source_correct,
            "gold_in_retrieved": case.source in retrieved if case.source and retrieved is not None else None,
            "gold_in_file_citations": annotation_correct if arm == "file_search" and case.source else None,
            "passed": answer == case.answer and source_correct and (arm != "file_search" or annotation_correct)}


def run(meter, rows):
    documents = permit_corpus(ENTITIES)
    cases = [permit_query(i, ENTITIES) for i in range(COUNT)]
    names = list(documents)

    def context(selected):
        return "\n".join(f"{name}: {documents[name]}" for name in selected)

    full = context(names)
    doc_vectors = embedding_rows(meter, "corpus", list(documents.values()))
    query_vectors = embedding_rows(meter, "queries", [case.question for case in cases])
    with indexed(meter, documents, rows) as store:
        for case, vector in zip(cases, query_vectors):
            ranked = sorted(zip(names, doc_vectors), key=lambda item: cosine(vector, item[1]), reverse=True)
            selected = [name for name, _ in ranked[:5]]
            for arm in ("full_context", "embeddings", "file_search"):
                key = f"{case.id}-{arm}"
                prompt = ("Use only the provided permit documents. Apply the version effective on the "
                          "date asked. Return an integer number of days, or UNKNOWN with an empty source "
                          "if the requested field is missing. Return the exact supporting filename.\n"
                          + case.question + "\n")
                body = response_body(SOL, prompt, 350)
                body["text"]["format"]["schema"] = SCHEMA
                try:
                    if arm == "file_search":
                        body.update(tools=[{"type": "file_search", "vector_store_ids": [store], "max_num_results": 5}],
                                    tool_choice={"type": "file_search"}, max_tool_calls=1,
                                    include=["file_search_call.results"])
                        result = meter.request(
                            "retrieval", key, "POST", "/responses",
                            reserve=text_reservation(SOL, body)+50_000,
                            price=lambda data: None if charged_text(SOL, data.get("usage")) is None else
                            charged_text(SOL, data["usage"])+2500*sum(
                                item.get("type") == "file_search_call" for item in data.get("output", [])),
                            json=body
                        )
                        retrieved = [hit.get("filename") for item in result.get("output", [])
                                     if item.get("type") == "file_search_call" for hit in item.get("results") or []]
                    else:
                        retrieved = names if arm == "full_context" else selected
                        body = response_body(SOL, prompt+(full if arm == "full_context" else context(selected)), 350)
                        body["text"]["format"]["schema"] = SCHEMA
                        result = meter.response("retrieval", key, body)
                    candidate = json.loads(output_text(result))
                    rows.append(score(case, arm, candidate, documents, retrieved,
                                      [item.get("filename") for item in annotations(result)]))
                except Exception as exc:
                    rows.append({"case": case.id, "arm": arm, "passed": False, "error_type": type(exc).__name__})
