"use client";

import { useState, type ReactNode } from "react";
import { FileText, Layers, Lightbulb, Search, TextSearch, Waypoints } from "lucide-react";

function highlight(text: string, active: boolean) {
  return active ? <mark>{text}</mark> : text;
}

function Passage({
  label,
  active,
  children,
}: {
  label: string;
  active: boolean;
  children: ReactNode;
}) {
  return (
    <article className="passage" data-active={active}>
      <h3 className="flex items-center gap-2 font-mono uppercase">
        <FileText size={15} /> Passage {label}
      </h3>
      <p>{children}</p>
    </article>
  );
}

export function WorkedExample() {
  const [view, setView] = useState<"Keyword" | "Meaning">("Keyword");
  const keywords = view === "Keyword";

  return (
    <section aria-labelledby="example-heading" className="example">
      <div className="example-heading flex flex-wrap items-center justify-between gap-4">
        <h2 id="example-heading" className="flex items-center gap-2.5 font-medium">
          <Layers className="text-accent" size={21} /> Illustrative example
        </h2>
        <div className="switch grid grid-cols-2" role="group" aria-label="Matching perspective">
          {(["Keyword", "Meaning"] as const).map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={view === name}
              className="flex items-center justify-center gap-2 font-medium"
              onClick={() => setView(name)}
            >
              {name === "Keyword" ? <TextSearch size={17} /> : <Waypoints size={17} />}
              {name}
            </button>
          ))}
        </div>
      </div>
      <div className="example-body">
        <p className="query flex items-start gap-3 font-medium">
          <Search size={21} className="shrink-0 text-muted" />
          <span>
            <span className="sr-only">Query: </span>How can I score faster in the last two overs?
          </span>
        </p>
        <div className="grid gap-4 md:grid-cols-2">
          <Passage label="A" active={keywords}>
            The scoreboard shows the {highlight("score", keywords)} and wickets remaining at the
            start of the {highlight("last two overs", keywords)}.
          </Passage>
          <Passage label="B" active={!keywords}>
            In the{" "}
            {keywords ? (
              <>
                death <mark>overs</mark>
              </>
            ) : (
              <mark>death overs</mark>
            )}
            , {highlight("target the shorter boundary", !keywords)} and{" "}
            {highlight("turn singles into twos", !keywords)}.
          </Passage>
        </div>
        <p className="explanation flex items-start gap-2.5" aria-live="polite">
          <Lightbulb size={18} className="shrink-0 text-accent" />
          {keywords
            ? "Passage A repeats more of the query’s words, but it describes the scoreboard instead of giving batting advice."
            : "Passage B gives two ways to score faster during the death overs, a cricket term for the final overs."}
        </p>
      </div>
    </section>
  );
}
