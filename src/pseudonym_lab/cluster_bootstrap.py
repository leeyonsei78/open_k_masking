"""Cluster (percentile) bootstrap for ratio-of-sums metrics.

Most metrics in this repository are ratios of counts summed over units
(calls, utterances) that are nested in clusters (customers, dialogues):
residual rate = residual occurrences / occurrences, micro F1 =
2 TP / (2 TP + FP + FN), masks per 1k utterances = 1000 * masks / utterances.
Resampling clusters with replacement and recomputing the ratio from the
resampled sums keeps the within-cluster correlation, so the interval does not
overstate the effective sample size.

All metrics and contrasts of one call share the same resampled clusters, so a
difference between two methods is a paired comparison.

``numpy`` is needed only here.  It ships with the ``local`` extra (torch) and
with ``dev``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

DEFAULT_REPLICATES = 2000
DEFAULT_SEED = 20261220
ALPHA = 0.05


@dataclass(frozen=True)
class RatioSpec:
    """``scale * sum(numerator) / sum(denominator)`` over clusters.

    ``numerator`` and ``denominator`` map column names to coefficients, so
    F1 = 2 TP / (2 TP + FP + FN) is ``RatioSpec({"tp": 2}, {"tp": 2, "fp": 1,
    "fn": 1})``.  ``proportion`` marks metrics bounded by [0, 1]; for those an
    estimate of exactly 0 or 1 also gets a conservative exact bound (see
    :func:`cluster_bootstrap`).
    """

    numerator: Mapping[str, float]
    denominator: Mapping[str, float]
    scale: float = 1.0
    proportion: bool = True
    columns: tuple[str, ...] = field(init=False, default=())

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "columns", tuple(sorted(set(self.numerator) | set(self.denominator)))
        )


def rate(numerator: str, denominator: str) -> RatioSpec:
    return RatioSpec({numerator: 1.0}, {denominator: 1.0})


def f1(tp: str, fp: str, fn: str) -> RatioSpec:
    return RatioSpec({tp: 2.0}, {tp: 2.0, fp: 1.0, fn: 1.0})


def precision(tp: str, fp: str) -> RatioSpec:
    return RatioSpec({tp: 1.0}, {tp: 1.0, fp: 1.0})


def recall(tp: str, fn: str) -> RatioSpec:
    return RatioSpec({tp: 1.0}, {tp: 1.0, fn: 1.0})


def per_thousand(events: str, units: str) -> RatioSpec:
    return RatioSpec({events: 1.0}, {units: 1.0}, scale=1000.0, proportion=False)


def sum_by_cluster(
    rows: Sequence[tuple[str, Mapping[str, float]]],
) -> dict[str, dict[str, float]]:
    """Add up unit rows ``(cluster_id, {column: value})`` per cluster."""

    clusters: dict[str, dict[str, float]] = {}
    for cluster_id, values in rows:
        target = clusters.setdefault(str(cluster_id), {})
        for column, value in values.items():
            target[column] = target.get(column, 0.0) + float(value)
    return clusters


def _combine(spec: RatioSpec, sums: Mapping[str, float]) -> tuple[float, float]:
    numerator = sum(coef * sums.get(col, 0.0) for col, coef in spec.numerator.items())
    denominator = sum(coef * sums.get(col, 0.0) for col, coef in spec.denominator.items())
    return numerator, denominator


def _exact_bound(clusters: int, estimate: float) -> dict[str, float] | None:
    """Clopper-Pearson bound for 0/n or n/n with n = contributing clusters.

    A percentile bootstrap returns a zero-width interval when every cluster
    is 0 (or 1).  Treating each cluster as one observation (perfect
    within-cluster correlation) gives the most conservative exact interval.
    """

    if clusters <= 0:
        return None
    tail = (ALPHA / 2) ** (1.0 / clusters)
    if estimate == 0.0:
        return {"lower": 0.0, "upper": 1.0 - tail, "n_clusters": clusters}
    if estimate == 1.0:
        return {"lower": tail, "upper": 1.0, "n_clusters": clusters}
    return None


def cluster_bootstrap(
    clusters: Mapping[str, Mapping[str, float]],
    metrics: Mapping[str, RatioSpec],
    *,
    contrasts: Sequence[tuple[str, str, str]] = (),
    replicates: int = DEFAULT_REPLICATES,
    seed: int = DEFAULT_SEED,
    batch: int = 250,
) -> dict:
    """Percentile 95% CIs for ``metrics`` and paired ``contrasts``.

    ``clusters`` maps cluster id -> summed counts (see :func:`sum_by_cluster`).
    ``contrasts`` holds ``(name, metric_a, metric_b)``: the CI of
    ``metric_a - metric_b`` on the same resampled clusters.
    """

    import numpy as np

    if replicates < 1:
        raise ValueError("replicates must be positive")
    cluster_ids = sorted(clusters)
    columns = sorted({col for spec in metrics.values() for col in spec.columns})
    index = {col: position for position, col in enumerate(columns)}
    n = len(cluster_ids)
    matrix = np.zeros((n, len(columns)), dtype=np.float64)
    for row, cluster_id in enumerate(cluster_ids):
        for col, value in clusters[cluster_id].items():
            if col in index:
                matrix[row, index[col]] = float(value)

    def vector(weights: Mapping[str, float]):
        out = np.zeros(len(columns), dtype=np.float64)
        for col, coef in weights.items():
            out[index[col]] += coef
        return out

    numerators = {name: vector(spec.numerator) for name, spec in metrics.items()}
    denominators = {name: vector(spec.denominator) for name, spec in metrics.items()}

    totals = matrix.sum(axis=0) if n else np.zeros(len(columns))
    samples = {name: np.empty(replicates, dtype=np.float64) for name in metrics}
    rng = np.random.default_rng(seed)
    done = 0
    while done < replicates and n:
        size = min(batch, replicates - done)
        draws = rng.integers(0, n, size=(size, n))
        offsets = (np.arange(size)[:, None] * n + draws).ravel()
        weights = np.bincount(offsets, minlength=size * n).reshape(size, n).astype(np.float64)
        sums = weights @ matrix
        for name, spec in metrics.items():
            num = sums @ numerators[name]
            den = sums @ denominators[name]
            with np.errstate(divide="ignore", invalid="ignore"):
                samples[name][done : done + size] = np.where(den > 0, spec.scale * num / den, np.nan)
        done += size

    result: dict = {
        "method": "cluster percentile bootstrap",
        "confidence": 1 - ALPHA,
        "replicates": replicates,
        "seed": seed,
        "clusters": n,
        "metrics": {},
        "contrasts": {},
    }

    def interval(values) -> tuple[float | None, float | None, int]:
        finite = values[np.isfinite(values)]
        undefined = int(values.size - finite.size)
        if not finite.size:
            return None, None, undefined
        low, high = np.quantile(finite, [ALPHA / 2, 1 - ALPHA / 2])
        return float(low), float(high), undefined

    for name, spec in metrics.items():
        num = float(totals @ numerators[name]) if n else 0.0
        den = float(totals @ denominators[name]) if n else 0.0
        estimate = spec.scale * num / den if den > 0 else None
        low, high, undefined = interval(samples[name]) if n else (None, None, 0)
        contributing = int(np.count_nonzero(matrix @ denominators[name] > 0)) if n else 0
        entry = {
            "estimate": estimate,
            "lower": low,
            "upper": high,
            "numerator": num,
            "denominator": den,
            "clusters_with_data": contributing,
            "undefined_replicates": undefined,
        }
        if spec.proportion and estimate is not None:
            bound = _exact_bound(contributing, estimate)
            if bound is not None:
                entry["exact_cluster_bound"] = bound
        result["metrics"][name] = entry

    for name, left, right in contrasts:
        if left not in samples or right not in samples:
            raise KeyError(f"contrast {name} uses an unknown metric")
        a = result["metrics"][left]["estimate"]
        b = result["metrics"][right]["estimate"]
        low, high, undefined = interval(samples[left] - samples[right]) if n else (None, None, 0)
        result["contrasts"][name] = {
            "a": left,
            "b": right,
            "estimate": None if a is None or b is None else a - b,
            "lower": low,
            "upper": high,
            "undefined_replicates": undefined,
            "excludes_zero": bool(low is not None and (low > 0 or high < 0)),
        }
    return result


def format_ci(entry: Mapping | None, *, digits: int = 3, percent: bool = False) -> str:
    """``0.334 [0.301, 0.368]``; uses the exact bound when the CI is degenerate."""

    if not entry or entry.get("estimate") is None:
        return "-"
    factor = 100.0 if percent else 1.0
    suffix = "%" if percent else ""
    estimate = entry["estimate"] * factor
    low, high = entry.get("lower"), entry.get("upper")
    bound = entry.get("exact_cluster_bound")
    if bound is not None and (low is None or math.isclose(low, high or 0.0)):
        low, high = bound["lower"], bound["upper"]
        marker = "†"
    else:
        marker = ""
    if low is None:
        return f"{estimate:.{digits}f}{suffix}"
    return (
        f"{estimate:.{digits}f}{suffix} [{low * factor:.{digits}f}, {high * factor:.{digits}f}]{marker}"
    )
