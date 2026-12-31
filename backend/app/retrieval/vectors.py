"""Unit-vector checks and bounded, non-executable, content-addressed cache."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

import numpy as np

from .encoder import DIMENSION, MiniLM
from .evidence import Record

CACHE_ROWS = 256
MAX_CACHE_BYTES = 512 * 1024


def validate(matrix: np.ndarray, count: int) -> None:
    if (
        not isinstance(matrix, np.ndarray)
        or matrix.shape != (count, DIMENSION)
        or matrix.dtype != np.float32
        or not matrix.flags.c_contiguous
    ):
        raise ValueError(f"Expected a contiguous float32 matrix with shape ({count}, {DIMENSION}).")
    if not np.isfinite(matrix).all() or not np.allclose(
        np.linalg.norm(matrix, axis=1), 1, rtol=0, atol=1e-5
    ):
        raise ValueError("Expected finite vectors of unit length.")


def _read(path: Path, signature: str) -> dict[str, np.ndarray]:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_CACHE_BYTES + 1)
        if len(raw) > MAX_CACHE_BYTES or hashlib.sha256(raw[32:]).digest() != raw[:32]:
            return {}
        header, body = raw[32:].split(b"\n", 1)
        meta = json.loads(header)
        keys = meta["keys"]
        if (
            not isinstance(keys, list)
            or not 0 < len(keys) <= CACHE_ROWS
            or any(not re.fullmatch("[0-9a-f]{64}", k) for k in keys)
            or keys != sorted(set(keys))
            or meta != _header(signature, keys)
        ):
            return {}
        rows = np.frombuffer(body, dtype="<f4").reshape(len(keys), DIMENSION)
        validate(rows, len(keys))
        return dict(zip(keys, rows, strict=True))
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return {}


def _header(signature: str, keys: list[str]) -> dict:
    return {
        "schema": 1,
        "encoder": signature,
        "keys": keys,
        "dtype": "<f4",
        "shape": [len(keys), DIMENSION],
    }


def _write(path: Path, signature: str, rows: dict[str, np.ndarray]) -> None:
    keys = sorted(rows)
    header = json.dumps(_header(signature, keys), separators=(",", ":")).encode()
    data = header + b"\n" + b"".join(rows[k].astype("<f4", copy=False).tobytes() for k in keys)
    if len(data) + 32 > MAX_CACHE_BYTES:
        raise ValueError("Document cache exceeded its byte budget.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as temp:
        temp.write(hashlib.sha256(data).digest())
        temp.write(data)
        temp.close()
        Path(temp.name).replace(path)


@dataclass(frozen=True)
class BuildStats:
    occurrences: int
    reused_rows: int
    recomputed_vectors: int
    document_calls: int
    cache_read_ms: float
    encode_ms: float


def document_vectors(
    records: tuple[Record, ...], encoder: MiniLM, cache: Path | None = None
) -> tuple[np.ndarray, BuildStats]:
    """Only callers explicitly opting in for public notes may supply a cache."""
    keys = [hashlib.sha256(r.text.encode()).hexdigest() for r in records]
    unique = dict(zip(keys, (r.text for r in records), strict=True))
    signature = encoder.signature
    if cache is not None and len(unique) > CACHE_ROWS:
        raise ValueError("Too many unique vectors for the bundled-corpus cache.")
    start = perf_counter()
    stored = _read(cache, signature) if cache is not None else {}
    read_ms = (perf_counter() - start) * 1000
    mapped = {k: stored[k] for k in unique if k in stored}
    missing = sorted(unique.keys() - mapped.keys())
    reused = sum(k in mapped for k in keys)
    calls = encoder.document_calls
    start = perf_counter()
    for i in range(0, len(missing), encoder.batch_size):
        batch = missing[i : i + encoder.batch_size]
        vectors = encoder.documents([unique[k] for k in batch])
        validate(vectors, len(batch))
        mapped.update(zip(batch, vectors, strict=True))
    encode_ms = (perf_counter() - start) * 1000 if missing else 0.0
    if cache is not None and mapped and (missing or mapped.keys() != stored.keys()):
        _write(cache, signature, mapped)
    matrix = np.stack([mapped[k] for k in keys]) if keys else np.empty((0, DIMENSION), np.float32)
    return matrix, BuildStats(
        len(keys), reused, len(missing), encoder.document_calls - calls, read_ms, encode_ms
    )
