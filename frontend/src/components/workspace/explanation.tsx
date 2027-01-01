import { methods, type Results, type Hit, type Ranking } from "@/lib/workspace/contracts";
import { details, blend, units, identity, findHit } from "@/lib/workspace/scores";
import { sourceName } from "./shared";

const fmt = (x: number, precision = 4) => x.toFixed(precision);
type Score = NonNullable<Hit["explanation"]>;
type Props = { r: Results; hit: Hit; method: Ranking; prior?: Results; retry: () => void };

function Calculation({
  r,
  e,
  lexical,
  semantic,
  interior,
}: {
  r: Results;
  e: Score;
  lexical: boolean;
  semantic: boolean;
  interior: boolean;
}) {
  const ranges = r.normalization;
  const alpha = r.alpha;
  const matches = e.matches?.toSorted((a, b) => b.contribution - a.contribution);
  return (
    <details className="vi-math">
      <summary>Show calculation</summary>
      {lexical && (
        <section>
          <h4>Keyword · {fmt(e.bm25!, 10)} BM25</h4>
          <p>
            Each distinct analyzed query term contributes once. Frequencies count passages,
            including separate copies.
          </p>
          <p>
            Passages N = {r.corpus_size} · Length = {e.length} · Average ={" "}
            {fmt(r.average_length!, 6)} · k₁ = {r.k1} · b = {r.b}
          </p>
          {matches?.length ? (
            matches.map((t) => (
              <details key={t.term} className="vi-term">
                <summary>
                  <span>{t.term}</span>
                  <b>+{fmt(t.contribution, 10)}</b>
                </summary>
                <p>
                  Here {t.tf} {t.tf === 1 ? "time" : "times"} (tf) · In {t.df} of {r.corpus_size}{" "}
                  passages (df)
                </p>
                <p>idf = ln(1 + (N − df + 0.5) / (df + 0.5)) ≈ {fmt(t.idf, 10)}</p>
                <p>
                  f = 1 − b + b × length / average ≈{" "}
                  {fmt(1 - r.b! + (r.b! * e.length!) / r.average_length!, 10)}
                </p>
                <p>Term = idf × tf × (k₁ + 1) / (tf + k₁ × f) ≈ {fmt(t.contribution, 10)}</p>
              </details>
            ))
          ) : (
            <p>No matching terms. BM25 is zero.</p>
          )}
        </section>
      )}
      {semantic && (
        <section>
          <h4>Meaning · {fmt(e.cosine!, 10)} cosine</h4>
          <p>
            MiniLM represents the question and passage as two 384-dimensional unit vectors. Their
            dot product gives cosine similarity, from −1 to 1.
          </p>
        </section>
      )}
      {interior && ranges && alpha !== null && (
        <section>
          <h4>Hybrid · {fmt(e.sum!, 10)}</h4>
          <p>Ranges use all {r.corpus_size} passages before the result limit.</p>
          <p>
            Keyword B ={" "}
            {ranges.bm25.max ? (
              <>
                BM25 / {fmt(ranges.bm25.max, 10)} (peak) ≈ {fmt(e.lexical_normalized!, 10)}
              </>
            ) : (
              "0 because the peak is zero."
            )}
          </p>
          <p>
            Meaning S ={" "}
            {ranges.cosine.constant ? (
              "0 because all cosines are equal."
            ) : (
              <> (cosine − min) / (max − min) ≈ {fmt(e.semantic_normalized!, 10)}</>
            )}
          </p>
          <p>
            Cosine min {fmt(ranges.cosine.min, 10)} · max {fmt(ranges.cosine.max, 10)}
          </p>
          <p>
            {fmt(1 - alpha, 2)} × B + {fmt(alpha, 2)} × S ≈ {fmt(e.lexical_weighted!, 10)} +{" "}
            {fmt(e.semantic_weighted!, 10)} ≈ {fmt(e.sum!, 10)}
          </p>
        </section>
      )}
    </details>
  );
}

function Race({ r, hit, prior }: Pick<Props, "r" | "hit" | "prior">) {
  const first = r.rankings.hybrid[0];
  if (!first) return null;
  const other =
    identity(first) !== identity(hit)
      ? first
      : [
          r.rankings.lexical[0],
          prior?.rankings.hybrid[0],
          r.rankings.semantic[0],
          r.rankings.hybrid[1],
        ].find((row) => row && identity(row) !== identity(hit));
  const rival = other && findHit(r, identity(other));
  const pair = rival ? [hit, rival] : [hit];
  return (
    <section className="vi-race">
      <h4>
        Hybrid ranking <span>Weight {fmt(r.alpha!, 2)}</span>
      </h4>
      {pair.map((h, i) => {
        const score = blend(r, h);
        if (!score) return null;
        const prev = prior && findHit(prior, identity(h));
        const old =
          prev &&
          JSON.stringify(prev.evidence) === JSON.stringify(h.evidence) &&
          blend(prior!, prev);
        const label = sourceName(h.evidence.title);
        const same = rival && rival.evidence.title === hit.evidence.title;
        return (
          <div key={identity(h)} className="vi-runner">
            <div>
              <span>
                {label}
                {same && " · p. " + h.evidence.page_number + " · offset " + h.evidence.source_start}
              </span>
              <small>
                {i === 0 ? "Selected" : ""}
                {i === 0 && score.rank === 1 ? " · " : ""}
                {score.rank === 1 ? "Leader" : i === 1 ? "Challenger" : ""}
                {r.alpha !== 0 &&
                  r.alpha !== 1 &&
                  score.matched != null &&
                  " · " + score.matched + (score.matched === 1 ? " term" : " terms")}
              </small>
            </div>
            <div>
              {score.rank ? (
                <strong>
                  #{score.rank} · {fmt(score.score!, 6)} {score.unit}
                </strong>
              ) : (
                <strong>Unranked</strong>
              )}
              {old && (
                <small>
                  At {fmt(prior!.alpha!, 2)}{" "}
                  {old.rank
                    ? "#" + old.rank + " · " + fmt(old.score!, 6) + " " + old.unit
                    : "unranked"}
                </small>
              )}
            </div>
          </div>
        );
      })}
    </section>
  );
}

export function Explanation({ r, hit, method, prior, retry }: Props) {
  const e = details(r, hit, method);
  const title = <h2>{sourceName(hit.evidence.title)}</h2>;
  const mixed = r.alpha !== null;
  const interior = mixed && r.alpha !== 0 && r.alpha !== 1;
  const lexical = interior || hit.score_type === "bm25";
  const semantic = interior || hit.score_type === "cosine";
  const approximate = r.index === "hnsw";
  return (
    <section className="vi-explain" aria-label="Score details" tabIndex={0}>
      {title}
      <div className="vi-sub">
        Page {hit.evidence.page_number} · {methods[method]} #{hit.rank}{" "}
        {approximate && "· Approximate HNSW"}
        <b>
          {fmt(hit.score, 6)} {units[hit.score_type]}
        </b>
      </div>
      {!e ? (
        <div className="vs-alert">
          <p>Score details unavailable</p>
          <button className="vs-link" onClick={retry}>
            Rerun without saving
          </button>
        </div>
      ) : (
        <>
          {interior ? (
            <>
              <p className="vi-finding">
                This passage ranked #{e.semantic_rank} for meaning{" "}
                {e.lexical_rank
                  ? "and #" + e.lexical_rank + " for keywords"
                  : "with no keyword matches"}
                . {e.semantic_weighted! >= e.lexical_weighted! ? "Meaning" : "Keyword"} contributed{" "}
                {fmt(Math.max(e.lexical_weighted!, e.semantic_weighted!))} of the {fmt(e.sum!)}{" "}
                hybrid score.
              </p>
              {r.mode === "compare" && prior && <Race r={r} hit={hit} prior={prior} />}
              <div className="vi-chart">
                <div className="vs-between">
                  <b>Hybrid score</b>
                  <strong>{fmt(e.sum!, 6)}</strong>
                </div>
                <div className="vi-bar" aria-hidden="true">
                  <i style={{ width: e.lexical_weighted! * 100 + "%" }} />
                  <i style={{ width: e.semantic_weighted! * 100 + "%" }} />
                </div>
                <div className="vs-between vi-scale">
                  <span>0</span>
                  <span>{fmt(1 - e.sum!)} unfilled</span>
                  <span>1</span>
                </div>
                <div className="vi-part">
                  <i />
                  Keyword <small>× {fmt(1 - r.alpha!, 2)}</small>
                  <b>{fmt(e.lexical_weighted!, 6)}</b>
                </div>
                <div className="vi-part">
                  <i />
                  Meaning <small>× {fmt(r.alpha!, 2)}</small>
                  <b>{fmt(e.semantic_weighted!, 6)}</b>
                </div>
              </div>
            </>
          ) : (
            <p className="vi-finding">
              {hit.score_type === "bm25"
                ? "The matched terms add up to " +
                  fmt(hit.score, 6) +
                  " BM25. More frequent matches in a passage and rarer terms across passages can raise the score."
                : "The question and passage have a cosine similarity of " +
                  fmt(hit.score, 6) +
                  ". " +
                  (approximate
                    ? "This rank is within the approximate results."
                    : "This rank uses all " + r.corpus_size + " passages.")}{" "}
              {mixed &&
                method === "hybrid" &&
                "At this endpoint Hybrid uses the raw " + units[hit.score_type] + " score."}
            </p>
          )}
          {lexical && (
            <div className="vi-terms">
              <span>Matched terms</span>
              {e.matches?.length
                ? e.matches
                    .toSorted((a, b) => b.contribution - a.contribution)
                    .map((t) => <b key={t.term}>{t.term}</b>)
                : "None"}
            </div>
          )}
          {semantic && (
            <div className="vi-similarity">
              Meaning similarity <b>{fmt(e.cosine!, 6)} cosine</b>
            </div>
          )}
          {r.mode === "compare" && (!prior || !interior) && <Race r={r} hit={hit} prior={prior} />}
          <Calculation r={r} e={e} lexical={lexical} semantic={semantic} interior={interior} />
        </>
      )}
    </section>
  );
}
