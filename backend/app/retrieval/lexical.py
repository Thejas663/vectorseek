"""In-memory BM25 over final occurrences, with no model or native search dependencies."""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass

from .evidence import Hit, Record, check_k, query_text

ANALYZER = "nfc-casefold-alnum-v1"
K1, B = 1.2, 0.75


def analyze(text: str) -> list[str]:
    # Python's Unicode word characters are alphanumerics plus underscore.
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold())


@dataclass(frozen=True)
class Match:
    term: str
    tf: int
    df: int
    idf: float
    contribution: float


@dataclass(frozen=True)
class LexicalResult:
    hits: tuple[Hit, ...]
    matches: dict[str, tuple[Match, ...]]
    terms: tuple[str, ...]

    @property
    def reason(self) -> str | None:
        if not self.terms:
            return "No lexical terms after analysis."
        if not self.hits:
            return "No matching terms in the indexed text."
        return None


class BM25:
    def __init__(self, records: tuple[Record, ...]):
        self.records = {r.occurrence_id: r for r in records}
        self.n = len(records)
        if len(self.records) != self.n:
            raise ValueError("Occurrence IDs must be unique.")
        self.postings: dict[str, dict[str, int]] = {}
        self.lengths = {}
        for key, record in self.records.items():
            counts = Counter(analyze(record.text))
            self.lengths[key] = counts.total()
            for term, tf in counts.items():
                self.postings.setdefault(term, {})[key] = tf
        self.avgdl = sum(self.lengths.values()) / self.n if self.n else 0.0

    def score(self, query: str) -> LexicalResult:
        terms = tuple(sorted(set(analyze(query_text(query)))))
        matches = defaultdict(list)
        for term in terms:
            posting = self.postings.get(term)
            if not posting:
                continue
            # A nonempty posting guarantees a positive average length.
            df = len(posting)
            idf = math.log1p((self.n - df + 0.5) / (df + 0.5))
            for key, tf in posting.items():
                if key not in self.records:
                    raise ValueError("Unknown occurrence in lexical posting.")
                factor = 1 - B + B * self.lengths[key] / self.avgdl
                value = idf * tf * (K1 + 1) / (tf + K1 * factor)
                matches[key].append(Match(term, tf, df, idf, value))
        hits = [
            Hit(self.records[key], math.fsum(m.contribution for m in parts))
            for key, parts in matches.items()
        ]
        hits.sort(key=lambda h: (-h.score, h.record.occurrence_id))
        return LexicalResult(tuple(hits), {k: tuple(v) for k, v in matches.items()}, terms)

    def search(self, query: str, k: int = 3) -> list[Hit]:
        check_k(k)
        return list(self.score(query).hits[:k])
