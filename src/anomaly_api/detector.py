"""Pure, dependency-free anomaly detectors for 1-D numeric series.

Two classic methods are provided:

* ``zscore``: distance to the mean in standard deviations. Simple, but the mean and
  standard deviation are themselves pulled by the outliers they are meant to find.
* ``mad``: the *modified* z-score of Iglewicz & Hoaglin, built on the median and the
  median absolute deviation (MAD). Robust to up to 50 % contamination.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

# Consistency constant: makes MAD an estimator of the standard deviation for normal data.
_MAD_SCALE = 0.6745
# Fallback when MAD == 0 (more than half of the points are identical).
_MEAN_AD_SCALE = 1.253314


class Method(StrEnum):
    ZSCORE = "zscore"
    MAD = "mad"


DEFAULT_THRESHOLDS: dict[Method, float] = {
    Method.ZSCORE: 3.0,
    Method.MAD: 3.5,
}


@dataclass(frozen=True, slots=True)
class Anomaly:
    index: int
    value: float
    score: float


def scores(values: Sequence[float], method: Method) -> list[float]:
    """Return one anomaly score per point (absolute value, higher = more anomalous)."""
    if len(values) < 2:
        raise ValueError("at least two values are required")

    if method is Method.ZSCORE:
        mean = statistics.fmean(values)
        std = statistics.pstdev(values, mu=mean)
        if std == 0:
            return [0.0] * len(values)
        return [abs(v - mean) / std for v in values]

    median = statistics.median(values)
    deviations = [abs(v - median) for v in values]
    mad = statistics.median(deviations)
    if mad != 0:
        return [_MAD_SCALE * d / mad for d in deviations]

    mean_ad = statistics.fmean(deviations)
    if mean_ad == 0:
        return [0.0] * len(values)
    return [d / (_MEAN_AD_SCALE * mean_ad) for d in deviations]


def detect(
    values: Sequence[float],
    method: Method = Method.MAD,
    threshold: float | None = None,
) -> list[Anomaly]:
    """Return the points whose score is strictly greater than ``threshold``."""
    if any(not math.isfinite(v) for v in values):
        raise ValueError("values must be finite numbers")
    limit = DEFAULT_THRESHOLDS[method] if threshold is None else threshold
    if limit <= 0:
        raise ValueError("threshold must be positive")

    return [
        Anomaly(index=i, value=float(v), score=round(s, 6))
        for i, (v, s) in enumerate(zip(values, scores(values, method), strict=True))
        if s > limit
    ]
