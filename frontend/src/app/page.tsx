import { ArrowUpRight, CircleDashed } from "lucide-react";
import Link from "next/link";
import { Navigation } from "@/components/layout/navigation";
import { WorkedExample } from "@/components/worked-example";
import { repository } from "@/lib/config";

export default function Home() {
  return (
    <>
      <Navigation />
      <main className="shell">
        <section className="intro relative" aria-labelledby="product">
          <div className="field" aria-hidden="true" />
          <div className="intro-text relative">
            <h1 id="product" className="font-semibold">
              VectorSeek
            </h1>
            <p className="tagline text-accent">Search beyond keywords.</p>
            <p className="description text-secondary">
              Hybrid search weighs exact words and shared meaning. See why a passage matches your
              question.
            </p>
            {process.env.NEXT_PUBLIC_WORKSPACE ? (
              <Link
                className="mt-5 inline-flex items-center gap-2 rounded-lg bg-accent px-5 py-3 font-medium text-canvas"
                href="/workspace"
              >
                Open search workspace <ArrowUpRight size={18} />
              </Link>
            ) : (
              <p className="mt-5 text-sm text-secondary">
                Launch live search
                <br />
                <code className="break-all text-lavender">./scripts/workspace-web.sh --demo</code>
              </p>
            )}
          </div>
        </section>
        <WorkedExample />
      </main>
      <footer className="shell flex flex-wrap items-center justify-between gap-5 text-muted">
        <p className="flex items-center gap-2">
          <CircleDashed size={16} className="shrink-0 text-accent" />
          <span>
            <strong className="font-medium text-secondary">Local search</strong>
            <span className="px-2" aria-hidden="true">
              ·
            </span>
            Meaning, keyword and hybrid retrieval.
          </span>
        </p>
        <nav aria-label="Project" className="flex gap-6">
          <a className="link" href={`${repository}/blob/main/docs/ARCHITECTURE.md`}>
            Architecture <ArrowUpRight size={14} />
          </a>
          <a className="link" href={`${repository}/blob/main/docs/ROADMAP.md`}>
            Roadmap <ArrowUpRight size={14} />
          </a>
        </nav>
      </footer>
    </>
  );
}
