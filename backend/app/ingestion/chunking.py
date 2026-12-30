"""Character windows with a preference for paragraph, sentence and word boundaries."""

import re
from collections.abc import Iterator

from .documents import MAX_PASSAGES, IngestionError, ProcessingConfig

_GAP = re.compile(r"\s+")
_STOPS = ".!?।。\uff01\uff1f"


def _cut(text: str, start: int, fresh: int, config: ProcessingConfig) -> int:
    size, overlap = config.max_chunk_chars, config.overlap_chars
    limit = start + size
    if limit >= len(text):
        return len(text)

    # Leave room for new content even with maximum overlap. Balance the last
    # two windows if a full window would leave a tail shorter than a quarter.
    low = max(fresh + 1, start + (size + overlap + 1) // 2)
    high = min(limit, len(text) + overlap - (size + 3) // 4)
    paragraph = sentence = word = fallback = 0
    for gap in _GAP.finditer(text, start, limit + 2):
        cut = gap.start()
        if cut <= fresh or cut > limit:
            continue
        if cut < low or cut > high:
            # Keep a shorter whole-word window in reserve before cutting a word.
            if cut < low or not fallback:
                fallback = cut
            continue
        word = cut
        if text[cut - 1] in _STOPS:
            sentence = cut
        if gap[0] == "\n\n":
            paragraph = cut
    if paragraph or sentence or word or fallback:
        return paragraph or sentence or word or fallback

    # A hard cut can divide a long word. Never trim away the first new character.
    end = limit if high == limit else max(low, (start + len(text) + overlap + 1) // 2)
    while text[end - 1].isspace():
        end -= 1
    return end


def _skip_space(text: str, start: int) -> int:
    while start < len(text) and text[start].isspace():
        start += 1
    return start


def windows(text: str, config: ProcessingConfig) -> Iterator[tuple[int, int]]:
    """Yield trimmed normalized [start, end) spans, with overlap as an upper bound."""
    start = fresh = emitted = count = 0
    while fresh < len(text):
        end = _cut(text, start, fresh, config)
        count += 1
        emitted += end - start
        if count > MAX_PASSAGES:
            raise IngestionError("passage_limit", f"At most {MAX_PASSAGES} passages are allowed")
        if emitted > 2 * len(text):
            raise IngestionError(
                "expansion_limit", "Passage text exceeds twice the normalized size"
            )
        yield start, end
        if end == len(text):
            break

        fresh = _skip_space(text, end)
        start = max(start + 1, end - config.overlap_chars)
        # Avoid a partial first word when a full one fits in the overlap.
        if not text[start - 1].isspace() and not text[start].isspace():
            gap = _GAP.search(text, start, end + 1)
            if gap:
                start = gap.start()
        start = _skip_space(text, start)
        if fresh >= start + config.max_chunk_chars:
            start = fresh
