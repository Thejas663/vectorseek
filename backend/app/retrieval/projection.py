"""Centered PCA for normalized document occurrences. No query participates in fitting."""

from dataclasses import dataclass

import numpy as np

from .encoder import DIMENSION as DIM
from .evidence import MAX_RECORDS
from .vectors import validate

BLOCK = 512
CAP = 256


@dataclass(frozen=True)
class Geometry:
    mean: np.ndarray
    axes: np.ndarray
    shares: np.ndarray
    positions: np.ndarray

    def transform(self, query: np.ndarray) -> np.ndarray:
        validate(query, 1)
        return (query[0] - self.mean) @ self.axes


def _pivot(values):
    # First coordinate of maximal magnitude, treating roundoff ties as equal.
    sizes = np.abs(values)
    return int(np.argmax(sizes >= sizes.max() - 1e-12))


def _directions(scatter):
    axes = np.zeros((DIM, 2))
    total = float(scatter.trace())
    if total <= 1e-20:
        return axes, np.zeros(2)
    values, vectors = np.linalg.eigh(scatter)
    threshold = total * 1e-12
    for axis in range(2):
        root = values[-1 - axis]
        if root <= threshold:
            break
        group = vectors[:, np.abs(values - root) <= threshold]
        if group.shape[1] == 1:
            direction = group[:, 0]
        else:
            # Eigenvectors in a repeated eigenspace can rotate. Project canonical
            # axes onto that space and use the longest residual, then deflate.
            projector = group @ group.T
            if axis:
                projector -= axes[:, :axis] @ (axes[:, :axis].T @ projector)
            direction = projector[:, _pivot(projector.diagonal())]
        if axis:
            direction = direction - axes[:, 0] * (axes[:, 0] @ direction)
        direction = direction / np.linalg.norm(direction)
        axes[:, axis] = direction if direction[_pivot(direction)] > 0 else -direction
    shares = np.sum(axes * (scatter @ axes), axis=0) / total
    return axes, np.clip(shares, 0, 1)


def fit(rows: np.ndarray) -> Geometry:
    if len(rows) > MAX_RECORDS:
        raise ValueError("Too many occurrences.")
    validate(rows, len(rows))
    mean = rows.mean(axis=0, dtype=np.float64) if len(rows) else np.zeros(DIM)
    scatter = np.zeros((DIM, DIM))
    for first in range(0, len(rows), BLOCK):
        centered = rows[first : first + BLOCK] - mean
        scatter += centered.T @ centered
    axes, shares = _directions(scatter)
    positions = np.empty((len(rows), 2))
    for first in range(0, len(rows), BLOCK):
        positions[first : first + BLOCK] = (rows[first : first + BLOCK] - mean) @ axes
    for array in (mean, axes, shares, positions):
        if not np.isfinite(array).all():
            raise ValueError("Invalid geometry.")
        array.flags.writeable = False
    return Geometry(mean, axes, shares, positions)


def sample(keys: list[str], required: set[str]) -> set[str]:
    """Keep every pin and fill the remaining budget with a stable background."""
    if len(required) > CAP or not required.issubset(keys):
        raise ValueError("Invalid selection.")
    return required.union(sorted(set(keys) - required)[: CAP - len(required)])
