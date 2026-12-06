"""Aggregate reference distributions from the same Training partition as the artifact."""
import hashlib
import json
from pathlib import Path

import numpy as np

from app.home_credit_features import CATEGORICAL, NUMERIC, CleanHomeCredit

REFERENCE_FILE = "drift_reference.json"
REFERENCE_METHOD = "psi-v1"


def _numeric(series):
    values = series.dropna().to_numpy(dtype=float)
    missing = len(series) - len(values)
    if not len(values):
        return {"kind": "numeric", "minimum": None, "maximum": None, "cutpoints": [],
                "labels": ["Thiếu", "Dưới phạm vi Training", "Giá trị số", "Trên phạm vi Training"],
                "counts": [missing, 0, 0, 0]}
    lower, upper = float(values.min()), float(values.max())
    cuts = np.unique(np.quantile(values, np.arange(1, 10) / 10))
    cuts = cuts[(lower < cuts) & (cuts < upper)]
    bounds = [lower, *cuts.tolist(), upper]
    histogram = np.bincount(np.searchsorted(cuts, values, side="right"), minlength=len(bounds) - 1)
    intervals = [
        f"[{start:.8g}, {end:.8g}{']' if index == len(bounds) - 2 else ')'}"
        for index, (start, end) in enumerate(zip(bounds, bounds[1:]))
    ]
    return {
        "kind": "numeric", "minimum": lower, "maximum": upper, "cutpoints": cuts.tolist(),
        "labels": ["Thiếu", f"< {lower:.8g}", *intervals, f"> {upper:.8g}"],
        "counts": [missing, 0, *histogram.tolist(), 0],
    }


def _categorical(series):
    counts = series.value_counts(dropna=True)
    cutoff = max(5, int(np.ceil(0.01 * len(series))))
    common = sorted(counts[counts >= cutoff].index)
    rare = sorted(counts[counts < cutoff].index)
    return {
        "kind": "categorical", "common": common, "rare": rare,
        "labels": ["Thiếu", "Nhóm hiếm trong Training", "Chưa xuất hiện trong Training", *common],
        "counts": [int(series.isna().sum()), int(counts.loc[rare].sum()), 0,
                   *(int(counts[value]) for value in common)],
    }


def write_drift_reference(training, directory: Path, version: str) -> str:
    cleaned = CleanHomeCredit().transform(training)
    reference = {
        "method": REFERENCE_METHOD, "model_version": version, "training_size": len(cleaned),
        "features": {
            **{field: _numeric(cleaned[field]) for field in NUMERIC},
            **{field: _categorical(cleaned[field]) for field in CATEGORICAL},
        },
    }
    content = json.dumps(reference, ensure_ascii=False, allow_nan=False).encode("utf-8")
    (directory / REFERENCE_FILE).write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def read_drift_reference(directory: Path, info: dict):
    checksum = info.get("drift_reference_sha256")
    if not checksum:
        return None
    try:
        content = (directory / REFERENCE_FILE).read_bytes()
    except FileNotFoundError:
        return None
    if hashlib.sha256(content).hexdigest() != checksum:
        return None
    reference = json.loads(content)
    if (reference.get("model_version") != info["version"] or reference.get("method") != REFERENCE_METHOD
            or reference.get("training_size") != info["training_rows"]):
        return None
    return reference
