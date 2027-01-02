"""Run a sealed known-span evaluation. Every invocation gets a new local directory."""

import json
import platform
import subprocess
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from app.retrieval.weights import verify_model
from examples.search_corpus import FIXTURE_SHA256

from .fixture import BASE, HERE, MODEL, MODES, ROOT, SETTINGS, SHA, inputs, preflight, require
from .http import observe
from .metrics import key, measure, parity, source_table, totals

RECORD = HERE / "quality-v1.json"
PROBES = {
    "cricket": "Who won the 2011 World Cup final?",
    "engineering": "How much does an Atlas subscription cost per month?",
}


def dump(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n"


def git(*args):
    return subprocess.check_output(["git", "-C", ROOT, *args], text=True).strip()


def provenance():
    if RECORD.exists():
        return json.loads(RECORD.read_bytes())["provenance"]
    head = git("rev-parse", "HEAD")
    require(
        not git("status", "--porcelain") and git("rev-parse", "HEAD^") == BASE,
        "First run needs a clean protocol freeze",
    )
    for item in [
        *HERE.glob("*.py"),
        HERE / "holdout-v1.json",
        HERE / "PROTOCOL.md",
        ROOT / "scripts/evaluate.sh",
    ]:
        require(
            subprocess.check_output(
                ["git", "-C", ROOT, "show", head + ":" + item.relative_to(ROOT).as_posix()]
            )
            == item.read_bytes(),
            "Uncommitted input",
        )
    libraries = [
        "numpy",
        "faiss-cpu",
        "torch",
        "sentence-transformers",
        "tokenizers",
        "transformers",
        "fastapi",
        "httpx2",
    ]
    return dict(
        baseline=BASE,
        freeze=head,
        tree="clean",
        fixture=SHA,
        development=FIXTURE_SHA256,
        model_revision=MODEL,
        settings=SETTINGS,
        python=platform.python_version(),
        packages={name: version(name) for name in libraries},
    )


def development(output):
    raw = subprocess.check_output(
        [ROOT / "scripts/demo-search.sh", "--evaluate", "--compare", "--json"]
    )
    (output / "development.json").write_bytes(raw)
    result = json.loads(raw)["evaluation"]
    for name, expected in zip(
        MODES, [(4, 6, 0.422487), (8, 10, 0.636349), (6, 11, 0.561376)], strict=True
    ):
        m = result["modes"][name]
        require(
            (m["hit_at_1"], m["hit_at_3"], round(m["mrr"], 6)) == expected
            and m["queries"] == m["covered"] == 15,
            "Development baseline changed",
        )
    print("Development CLI", result["modes"], flush=True)
    return result["results"]


def canonical(engine, split, observed, previous, log):
    table = source_table(split)
    require(
        len(table) == len(engine.search.index.records) == split.depth, "Incomplete source table"
    )
    rows = []
    audit = {"ties": [], "permutations": [], "http_max_error": 0.0, "numpy_max_error": 0.0}
    for label in split.labels:
        qid = label["id"]
        result = engine.score(label["query"], verify=True)
        audit["numpy_max_error"] = max(audit["numpy_max_error"], result.parity["max_abs_error"])
        ranks = result.rankings(alpha=0.50, k=split.depth)
        results = {}
        for mode in MODES:
            hits = ranks[mode]
            order = [[engine.search.index.records.index(h.record), h.score] for h in hits]
            for (idx, _), hit in zip(order, hits, strict=True):
                r = hit.record
                require(
                    key(table[idx])
                    == (
                        r.source.filename,
                        r.source.file_revision,
                        r.source.page_number,
                        r.source_start,
                        r.source_end,
                    ),
                    "Canonical source mismatch",
                )
            results[mode] = measure(order, table, label["target"], mode)
            values = [v for _, v in order]
            if len(set(values)) < len(values):
                audit["ties"].append([qid, mode])
            actual = observed[qid][mode]
            diff = parity(order, actual, split.depth, mode)
            audit["http_max_error"] = max(audit["http_max_error"], diff["max_error"])
            if diff["moved"]:
                audit["permutations"].append(
                    dict(id=qid, mode=mode, http_order=[i for i, _ in actual], **diff)
                )
            if split.name == "development":
                require(results[mode]["rank"] == previous[qid][mode], "Development rank mismatch")
        row = dict(id=qid, label=list(key(label["target"])), results=results)
        log(qid, row)
        rows.append(row)
    return dict(
        manifest_sha256=split.fingerprint,
        coverage=len(rows),
        sources=table,
        queries=rows,
        audit=audit,
        **totals(rows),
    )


def repeat(original, current):
    for name, old in original["splits"].items():
        new = current["splits"][name]
        require(
            old["sources"] == new["sources"] and old["manifest_sha256"] == new["manifest_sha256"],
            "Source drift",
        )
        for a, b in zip(old["queries"], new["queries"], strict=True):
            require((a["id"], a["label"]) == (b["id"], b["label"]), "Label drift")
            for method in MODES:
                diff = parity(
                    a["results"][method]["order"],
                    b["results"][method]["order"],
                    len(old["sources"]),
                    method,
                )
                require(not diff["moved"], "Canonical tie order changed")
        require(old["metrics"] == new["metrics"] and old["pairs"] == new["pairs"], "Metrics drift")
    require(current["probes"].keys() == original["probes"].keys(), "Probe inventory drift")
    for name, probe in current["probes"].items():
        for m in MODES:
            old = original["probes"][name][m]
            require(len(old) == len(probe[m]), "Probe count drift")
            for (i, v), (j, w) in zip(old, probe[m], strict=True):
                require(i == j and abs(v - w) <= 1e-5, "Probe drift")


def run(output):
    from .check_record import check

    metadata = provenance()
    preflight()
    verify_model()
    splits = inputs()
    if RECORD.exists():
        check(json.loads(RECORD.read_bytes()))
    previous = {q["id"]: q for q in development(output)}

    def trace(qid, record):
        with (output / "evidence.jsonl").open("a") as f:
            f.write(dump([qid, record]))

    # All HTTP children exit before the parent imports the native ranker.
    with TemporaryDirectory() as tmp:
        received = {s.name: observe(s, Path(tmp) / (s.name + ".db"), trace) for s in splits}
    from app.retrieval.comparison import CompareSearch
    from app.retrieval.encoder import MiniLM
    from app.retrieval.index import Search

    encoder = MiniLM()
    engines = {}
    report = dict(schema="vectorseek.quality.v1", provenance=metadata, splits={}, probes={})
    for split in splits:
        if split.fingerprint not in engines:
            engines[split.fingerprint] = CompareSearch(Search.build(split.pages, encoder))
        data = canonical(engines[split.fingerprint], split, received[split.name], previous, trace)
        report["splits"][split.name] = data
        print(split.name, data["metrics"], data["pairs"], data["audit"], flush=True)
    # Only after every primary ranking has been collected.
    for split in splits[1:]:
        engine = engines[split.fingerprint]
        ranked = engine.score(PROBES[split.name], verify=True).rankings(alpha=0.50, k=3)
        report["probes"][split.name] = {
            m: [[engine.search.index.records.index(h.record), h.score] for h in ranked[m]]
            for m in MODES
        }
    (output / RECORD.name).write_text(dump(report), encoding="utf8")
    check(report)
    if RECORD.exists():
        repeat(json.loads(RECORD.read_bytes()), report)
        print("Reproduced the frozen quality evidence.")
    else:
        print("Initial record verified. Preserve this run before repeating.")
