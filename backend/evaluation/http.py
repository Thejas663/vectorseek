"""Loopback upload and source verification. No judgment enters an API request."""

from app.workspace.contracts import Detail, PageContent, SearchResponse
from examples.workspace_http import server

from .fixture import MODEL, MODES, require
from .metrics import key, source_table, validate

COMPARE = dict(mode="compare", alpha=0.5, index="exact", explain=True, save_history=False)


def upload(api, split):
    require(api.status()["collection_revision"] == 0, "Expected a fresh database")
    pages = {}
    for i, (filename, raw) in enumerate(split.files.items(), 1):
        saved = api.call(
            "POST", "documents/file", 201, files={"file": (filename, raw, "text/plain")}
        )
        route = "documents/" + saved["id"]
        metadata = api.call("GET", route)
        # ProcessingConfig.version is a computed response field, forbidden on input.
        policy = metadata["config"].pop("version")
        doc = Detail.model_validate(metadata)
        require(
            policy == doc.config.version == doc.processing_version, "Invalid processing version"
        )
        page = PageContent.model_validate(api.call("GET", route + "/pages/1?version=1"))
        require(
            saved["collection_revision"] == doc.collection_revision == i
            and saved["version"] == doc.version == page.version == 1,
            "Wrong version",
        )
        require(
            doc.id == saved["id"] == page.document_id
            and doc.filename == filename
            and doc.file_revision == page.file_revision == split.manifest[filename],
            "Invalid upload identity",
        )
        require(
            doc.byte_size == len(raw)
            and page.text.encode() == raw
            and page.number == doc.page_count == 1
            and doc.pages[0].page_id == page.page_id
            and doc.pages[0].page_text_revision == page.page_text_revision,
            "Invalid page",
        )
        require(
            doc.config.max_chunk_chars == 600
            and doc.config.overlap_chars == 100
            and doc.occurrences == len(split.pages[i - 1].passages),
            "Changed passage policy",
        )
        pages[filename] = (doc, page)
    state = api.status()
    require(
        state["collection_revision"] == state["documents"] == 12
        and state["occurrences"] == split.depth
        and state["history"] == 0,
        "Unexpected upload counts",
    )
    return pages


def verify_hit(hit, pages):
    e = hit["evidence"]
    doc, page = pages[e["filename"]]
    a, b = e["source_start"], e["source_end"]
    require(
        (
            doc.id,
            doc.file_id,
            doc.version,
            doc.file_revision,
            page.number,
            page.page_id,
            page.page_text_revision,
        )
        == tuple(
            e[k]
            for k in (
                "document_id",
                "file_id",
                "version",
                "file_revision",
                "page_number",
                "page_id",
                "page_text_revision",
            )
        ),
        "Stale evidence identity",
    )
    require(0 <= a < b <= len(page.text) and page.text[a:b] == e["excerpt"], "Stale excerpt")


def read_ranking(api, query, split, pages, snapshot):
    full, short = (api.search(query, top_k=k, **COMPARE) for k in (split.depth, 3))
    table = [key(s) for s in source_table(split)]
    orders = {}
    for k, response in ((split.depth, full), (3, short)):
        data = SearchResponse.model_validate(response, strict=True)
        require(
            data.collection_revision == 12
            and data.corpus_size == split.depth
            and data.model_revision == MODEL
            and data.mode == "compare"
            and data.index == "exact"
            and data.alpha == 0.5
            and data.history_id is None
            and data.requested == k
            and data.snapshot_id
            and data.snapshot_id == (snapshot or full["snapshot_id"]),
            "Unexpected search contract or mixed revision",
        )
        require(set(data.rankings) == set(data.returned) == set(MODES), "Missing method")
        for mode, hits in response["rankings"].items():
            require(
                len(hits) == data.returned[mode] and hits == full["rankings"][mode][:k],
                "Changed ranking prefix",
            )
    for mode, hits in full["rankings"].items():
        order = []
        for rank, h in enumerate(hits, 1):
            require(
                h["rank"] == rank == h["explanation"][mode + "_rank"]
                and h["score_type"]
                == dict(lexical="bm25", semantic="cosine", hybrid="hybrid")[mode],
                "Rank or unit mismatch",
            )
            verify_hit(h, pages)
            order.append([table.index(key(h["evidence"])), h["score"]])
        validate(order, split.depth, mode)
        orders[mode] = order
    return full["snapshot_id"], orders


def observe(split, path, log):
    observed = {}
    with server(path) as (api, _):
        pages = upload(api, split)
        snapshot = None
        for label in split.labels:
            qid = label["id"]
            snapshot, observed[qid] = read_ranking(api, label["query"], split, pages, snapshot)
            log(qid, observed[qid])
        state = api.status()
        runtime = api.runtime()
        require(
            state["history"] == 0
            and snapshot == state["snapshot_id"]
            and runtime["exact_builds"] == runtime["vector_builds"] == 1
            and runtime["graph_builds"] == 0
            and runtime["query_calls"] == 2 * len(split.labels),
            "Unexpected HTTP work",
        )
    return observed
