"""Varied development queries over pooled loopback HTTP. Validate outside the clock."""

import json
import math
import platform
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from app.workspace.contracts import Projection, SearchResponse
from examples.workspace_http import V1, server

from .check_record import stored
from .fixture import MODES, inputs, require
from .http import COMPARE, upload
from .metrics import key


def stats(values):
    require(
        len(values) == 75 and all(math.isfinite(x) and x >= 0 for x in values), "Incomplete samples"
    )
    return dict(
        n=len(values),
        median=median(values),
        p95=quantiles(values, n=100, method="inclusive")[94],
        maximum=max(values),
    )


def measured(api, route, body=None):
    method = "POST" if body is not None else "GET"
    start = perf_counter_ns()
    response = api.client.request(method, V1 + route, json=body)
    data = response.json()
    elapsed = (perf_counter_ns() - start) / 1e6
    require(
        response.status_code == 200 and response.headers["cache-control"] == "no-store",
        f"Benchmark failed {response.status_code}",
    )
    return data, dict(ms=elapsed, bytes=len(response.content), stages=data.get("timing_ms", {}))


def request(api, split, ref, i, mode):
    label = split.labels[i]
    payload = dict(
        query=label["query"], mode=mode, top_k=3, index="exact", save_history=False, explain=False
    )
    if mode == "hybrid":
        payload["alpha"] = 0.5
    data, sample = measured(api, "search", payload)
    typed = SearchResponse.model_validate(data, strict=True)
    require(
        typed.mode == mode
        and typed.alpha == payload.get("alpha")
        and typed.collection_revision == 12
        and typed.history_id is None
        and typed.index == ("bm25" if mode == "lexical" else "exact"),
        "Unexpected timing response",
    )
    expected = ref["queries"][i]["results"][mode]["order"][:3]
    require(data["returned"] == {mode: len(expected)} and typed.requested == 3, "Unexpected k")
    for rank, (hit, (idx, score)) in enumerate(
        zip(data["rankings"][mode], expected, strict=True), 1
    ):
        require(
            hit["rank"] == rank
            and hit["explanation"] is None
            and key(hit["evidence"]) == key(ref["sources"][idx])
            and abs(hit["score"] - score) < 1e-5,
            "Wrong benchmark answer",
        )
    return dict(query_id=label["id"], **sample)


def warm(path, split, ref, mode, raw):
    with server(path) as (api, startup):
        samples = []
        for turn in range(6):
            for j in range(15):
                item = request(api, split, ref, (j + turn) % 15, mode)
                print(json.dumps(dict(method=mode, turn=turn, **item)), file=raw, flush=True)
                if turn:
                    samples.append(item)
            if turn == 0:
                before = api.status()["runtime"]
        status = api.status()
        after = status["runtime"]
        neural = int(mode != "lexical")
        require(
            status["history"] == 0
            and status["indexed_revision"] == status["collection_revision"] == 12,
            "Unexpected state",
        )
        require(
            after["snapshot_builds"] == 1
            and after["encoder_initializations"]
            == after["exact_builds"]
            == after["vector_builds"]
            == neural
            and after["graph_builds"] == after["projection_builds"] == 0,
            "Unexpected builds",
        )
        require(
            after["query_calls"] == 90 * neural
            and after["document_calls"] == 2 * neural
            and after == {**before, "query_calls": before["query_calls"] + 75 * neural},
            "Unexpected forwards",
        )
        return dict(
            http=stats([x["ms"] for x in samples]),
            stages={k: stats([x["stages"][k] for x in samples]) for k in samples[0]["stages"]},
            failures=0,
            retries=0,
            startup_ms=startup,
            rss_mib=api.rss_mib(),
            runtime=after,
        )


def extras(api, query):
    before = api.runtime()
    result, compare = measured(api, "search", dict(query=query, top_k=10, **COMPARE))
    require(
        result["returned"] == dict.fromkeys(MODES, 10) and result["alpha"] == 0.5, "Invalid Compare"
    )
    e = result["rankings"]["semantic"][0]["evidence"]
    ref = dict(
        collection_revision=result["collection_revision"],
        snapshot_id=result["snapshot_id"],
        query=query,
        occurrence_id=e["occurrence_id"],
        include=list(
            dict.fromkeys(
                h["evidence"]["occurrence_id"] for hits in result["rankings"].values() for h in hits
            )
        ),
    )
    counters = [before, api.runtime()]
    first, opening = measured(api, "workspace/projection", ref)
    counters.append(api.runtime())
    second, reuse = measured(api, "workspace/projection", ref)
    counters.append(api.runtime())
    Projection.model_validate(first)
    require(
        first["points"] == second["points"]
        and second["timing_ms"]["fit"] == 0
        and first["displayed"] == 15
        and first["points"][0]["occurrence_id"] == e["occurrence_id"],
        "Geometry changed",
    )
    route = "documents/" + e["document_id"]
    doc, detail = measured(api, route)
    page, lookup = measured(api, route + f"/pages/{e['page_number']}?version={e['version']}")
    require(
        doc["id"] == e["document_id"]
        and doc["version"] == e["version"]
        and doc["collection_revision"] == 12
        and doc["pages"][0]["page_id"] == e["page_id"]
        and page["number"] == e["page_number"]
        and all(
            page[k] == e[k]
            for k in ("document_id", "page_id", "page_text_revision", "file_revision", "version")
        )
        and page["text"][e["source_start"] : e["source_end"]] == e["excerpt"],
        "Source mismatch",
    )
    counters.append(api.runtime())
    for row, calls, fits in zip(counters, [0, 1, 2, 3, 3], [0, 0, 1, 1, 1], strict=True):
        require(
            row
            == {**before, "query_calls": before["query_calls"] + calls, "projection_builds": fits},
            "Unexpected work",
        )
    require(api.status()["history"] == 0, "Unexpected history")
    return dict(
        compare=compare, first=opening, reused=reuse, detail=detail, page=lookup, counters=counters
    )


def run(output):
    ref = stored()["splits"]["development"]
    split = inputs()[0]
    cold = []
    with TemporaryDirectory() as tmp, (output / "samples.jsonl").open("x") as raw:
        path = Path(tmp) / "latency.db"
        with server(path) as (api, _):
            upload(api, split)
        for trial in range(3):
            with server(path) as (api, startup):
                first = request(api, split, ref, 0, "semantic")
                count = api.runtime()
                require(
                    count["vector_builds"]
                    == count["exact_builds"]
                    == count["snapshot_builds"]
                    == count["query_calls"]
                    == 1
                    and count["document_calls"] == 2
                    and api.status()["history"] == 0,
                    "Unexpected cold builds",
                )
                cold.append(dict(startup_ms=startup, rss_mib=api.rss_mib(), **first))
                if trial == 2:
                    other = extras(api, split.labels[3]["query"])
        results = {mode: warm(path, split, ref, mode, raw) for mode in MODES}
    report = dict(
        platform=[platform.system(), platform.release(), platform.machine()],
        cold=cold,
        cold_median=median(c["ms"] for c in cold),
        warm=results,
        extras=other,
    )
    (output / "latency.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print("Cold", cold)
    print("Warm", {k: v["http"] for k, v in results.items()})
    print("Extra", {k: v["ms"] for k, v in other.items() if k != "counters"})
