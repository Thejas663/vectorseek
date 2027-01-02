"""Render only marked regions from checked evidence. No inference or local run discovery."""

import json
import sys
from statistics import median

from .check_record import stored
from .fixture import HERE, ROOT, require

DOC = ROOT / "docs" / "EVALUATION.md"
METHODS = {"lexical": "Keyword", "semantic": "Meaning", "hybrid": "Hybrid"}


def table(header, rows):
    columns = header.split("|")

    def line(values):
        require(len(values) == len(columns), "Bad table shape")
        return "| " + " | ".join(map(str, values)) + " |"

    return "\n".join([line(columns), line(["---"] * len(columns)), *map(line, rows)])


def results(split):
    rows = []
    for mode, title in METHODS.items():
        m = split["metrics"][mode]
        n = m["n"]
        rows.append(
            [
                title,
                f"{m['hit1']}/{n}",
                f"**{m['hit3']}/{n}**",
                f"{m['mrr']:.6f}",
                m["miss3"],
                f"{split['coverage']}/{n}",
                f"{m['found']}/{n}",
                m["empty"],
            ]
        )
    counts = table("Method|Hit@1|Hit@3|Full MRR|Miss@3|Covered|Found|Empty", rows)
    pairs = []
    for mode in ("semantic", "lexical"):
        p = split["pairs"][mode]
        groups = [p[k] for k in ("both", "gained", "lost", "neither")]
        pairs.append(
            [
                METHODS[mode],
                *map(len, groups),
                ", ".join(p["gained"]) or "—",
                ", ".join(p["lost"]) or "—",
            ]
        )
    paired = table("Against|Both|Hybrid only|Other only|Neither|Gained|Lost", pairs)
    ranks = table(
        "ID|Keyword|Meaning|Hybrid",
        [[q["id"], *(q["results"][m]["rank"] or "—" for m in METHODS)] for q in split["queries"]],
    )
    return (
        f"{counts}\n\n{paired}\n\n<details>\n<summary>First qualifying ranks</summary>"
        f"\n\n{ranks}\n\n</details>"
    )


def latency(data):
    rows = []
    for mode, title in METHODS.items():
        w = data["warm"][mode]
        t = w["http"]
        require(t["n"] == 75 and 0 < t["median"] <= t["p95"] <= t["maximum"], "Invalid times")
        rows.append(
            [
                title,
                t["n"],
                *(f"{t[k]:.3f}" for k in ("median", "p95", "maximum")),
                w["failures"],
                w["retries"],
                f"{w['rss_mib']:.1f}",
            ]
        )
    warm = table("Method|n|Median|p95|Max|Failed|Retries|RSS MiB", rows)
    cold = data["cold"]
    require(len(cold) == 3 and median(r["ms"] for r in cold) == data["cold_median"], "Cold median")
    stages = table(
        "Q01 trial|Startup|First Meaning|Encoder init|Index|Ranking|RSS MiB",
        [
            [
                i,
                f"{r['startup_ms']:.2f}",
                f"{r['ms']:.2f}",
                *(f"{r['stages'][k]:.2f}" for k in ("encoder_init", "index", "ranking")),
                f"{r['rss_mib']:.1f}",
            ]
            for i, r in enumerate(cold, 1)
        ],
    )
    return f"{warm}\n\n{stages}\n\nProcess-cold median **{data['cold_median']:.2f} ms**."


def additional(data):
    names = {
        "compare": "Compare",
        "first": "First map",
        "reused": "Reused map",
        "detail": "Document",
        "page": "Source page",
    }
    rows = []
    before, *steps = data["counters"]
    # Detail and page share one counter observation after the verified lookup.
    for (k, name), step in zip(names.items(), [*steps[:3], None, *steps[3:]], strict=True):
        rows.append(
            [
                name,
                f"{data[k]['ms']:.3f}",
                data[k]["bytes"],
                step["query_calls"] - before["query_calls"] if step else "—",
                step["projection_builds"] - before["projection_builds"] if step else "—",
            ]
        )
    return table("Operation|ms|Body bytes|Queries since start|Fits since start", rows)


def recovery(data):
    require(data["same"][:4] == data["restart"][:4], "Divergent initial steps")
    rows = []
    for path, events in [
        ("Both", data["same"][:4]),
        ("Retry", data["same"][4:]),
        ("Restart", data["restart"][4:]),
    ]:
        for event in events:
            ready = event["ready"]
            methods = "All" if "hnsw" in ready else ("Exact" if ready else "—")
            builds = " / ".join(str(event[k]) for k in ("vectors", "exact", "graph", "maps"))
            rows.append(
                [
                    path,
                    event["step"],
                    event["result"],
                    event["revision"],
                    event["indexed"] or "—",
                    event["history"],
                    methods,
                    builds,
                ]
            )
    return table("Path|Step|HTTP|DB|Index|History|Ready|V / E / G / P", rows)


def render(text):
    report = stored()
    measurements = json.loads((HERE / "measurements-v1.json").read_bytes())
    require(measurements["schema"] == "vectorseek.measurements.v1", "Wrong measurements")
    blocks = {k: results(s) for k, s in report["splits"].items()}
    blocks["latency"] = latency(measurements["latency"])
    blocks["extras"] = additional(measurements["latency"]["extras"])
    blocks["recovery"] = recovery(measurements["recovery"])
    for name, content in blocks.items():
        start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
        require(text.count(start) == text.count(end) == 1, "Missing or duplicate marker " + name)
        before, rest = text.split(start)
        _, after = rest.split(end)
        text = f"{before}{start}\n\n{content}\n\n{end}{after}"
    return text


def update(path, *, write):
    original = path.read_text(encoding="utf-8")
    generated = render(original)
    if write:
        path.write_text(generated, encoding="utf-8")
    else:
        require(original == generated, "Stale tables. Run ./scripts/evaluate.sh --report")


if __name__ == "__main__":
    update(DOC, write=sys.argv[1] == "--report")
    print("Checked v1 evidence and rendered tables.")
