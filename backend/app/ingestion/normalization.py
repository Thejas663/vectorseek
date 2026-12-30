"""Map normalized code points to their original occurrences during one forward scan."""

import re
from array import array
from dataclasses import dataclass, field

from .documents import SourceDocument

_WORD = re.compile(r"\S+")
_LINE_BREAK = re.compile(r"\r\n|[\r\n\u2028\u2029]")


@dataclass(frozen=True, slots=True)
class NormalizedDocument:
    text: str = field(repr=False)
    _positions: array = field(repr=False)

    def source_span(self, start: int, end: int) -> tuple[int, int]:
        """Map a nonempty, whitespace-trimmed passage to a half-open source span."""
        if not 0 <= start < end <= len(self.text):
            raise ValueError("Invalid passage span")
        if self.text[start].isspace() or self.text[end - 1].isspace():
            raise ValueError("Passage spans must be trimmed")
        return self._positions[start], self._positions[end - 1] + 1


def normalize(document: SourceDocument) -> NormalizedDocument:
    source = document.text
    parts: list[str] = []
    positions = array("I")
    previous = 0
    for word in _WORD.finditer(source, int(source.startswith("\ufeff"))):
        start, end = word.span()
        if previous:
            breaks = _LINE_BREAK.finditer(source, previous, start)
            first = next(breaks, None)
            if first is None:
                parts.append(" ")
                positions.append(previous)
            else:
                parts.append("\n")
                positions.append(first.start())
                second = next(breaks, None)
                if second or first[0] == "\u2029":
                    parts.append("\n")
                    positions.append(second.start() if second else first.start())
        parts.append(word[0])
        positions.extend(range(start, end))
        previous = end
    return NormalizedDocument("".join(parts), positions)
