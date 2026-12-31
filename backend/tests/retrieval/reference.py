"""Slow test oracle. Scan each document for each term without an inverted index."""

import math
import unicodedata

from app.retrieval.evidence import Record, Source


def records(*texts):
    source = Source("page", "revision", 1, "Confidential", "hidden.txt")
    return tuple(
        Record(chr(65 + i), source, "parent", str(i), 1, "v", 0, len(s), 0, len(s), 3, 0, s, s)
        for i, s in enumerate(texts)
    )


def _words(value):
    folded = unicodedata.normalize("NFC", value).casefold()
    return "".join(c if unicodedata.category(c)[0] in "LN" else " " for c in folded).split()


def exhaustive(records, query):
    documents = [_words(r.text) for r in records]
    n = len(documents)
    total = sum(map(len, documents))
    out = [0.0] * n
    for term in sorted(set(_words(query))):
        df = sum(term in document for document in documents)
        if df == 0:
            continue
        for i, document in enumerate(documents):
            tf = document.count(term)
            saturation = tf * 2.2 / (tf + 0.3 + 0.9 * len(document) * n / total)
            out[i] += math.log((n + 1) / (df + 0.5)) * saturation
    return out
