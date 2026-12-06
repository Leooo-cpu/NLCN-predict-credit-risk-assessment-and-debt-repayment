"""Exact interventional SHAP for the six raw Home Credit fields."""
import hashlib
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from app.home_credit_features import CATEGORICAL, FEATURES, frame_from_values
from app.schemas import PredictRequest, ShapExplanation

logger = logging.getLogger(__name__)
BACKGROUND_SIZE = 32


def write_background(training: pd.DataFrame, directory: Path) -> str:
    rows = training.sample(n=min(BACKGROUND_SIZE, len(training)), random_state=42)
    content = rows.loc[:, FEATURES].to_json(orient="records", double_precision=15).encode()
    (directory / "shap_background.json").write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def read_background(directory: Path, checksum: str | None):
    if checksum is None:
        # Existing NLCN releases store their first Training row as the API sample.
        sample = PredictRequest.model_validate_json((directory / "sample_request.json").read_bytes())
        return frame_from_values(sample.model_dump()), "training_sample"
    content = (directory / "shap_background.json").read_bytes()
    if hashlib.sha256(content).hexdigest() != checksum:
        raise ValueError("SHAP background checksum mismatch")
    rows = json.loads(content)
    if not isinstance(rows, list) or not 1 <= len(rows) <= BACKGROUND_SIZE:
        raise ValueError("Invalid SHAP background size")
    return pd.concat([frame_from_values(row) for row in rows], ignore_index=True), "training_subset"


def explain(frame, pipeline, probability: float, directory: Path, checksum: str | None):
    try:
        background, reference = read_background(directory, checksum)
        return _exact(frame, pipeline, probability, background, reference)
    except FileNotFoundError:
        return ShapExplanation(status="unavailable", reason="missing_reference")
    except Exception:
        logger.exception("Unable to explain the Home Credit prediction")
        return ShapExplanation(status="unavailable", reason="calculation_unavailable")


def _exact(frame, pipeline, probability, background, reference):
    import shap

    # Represent whole raw categories with reversible codes for the numeric masker.
    # The prediction callback restores them before running the original pipeline.
    rows = pd.concat([background, frame], ignore_index=True)
    categories = {}
    for field in CATEGORICAL:
        codes, values = pd.factorize(rows[field])
        categories[field] = {**dict(enumerate(values)), -1: None}
        rows[field] = codes
    encoded = rows.to_numpy(dtype=float)

    def positive_probability(samples):
        restored = pd.DataFrame(samples, columns=FEATURES)
        for field, values in categories.items():
            restored[field] = restored[field].map(values)
            restored[field] = restored[field].astype(object).where(restored[field].notna(), None)
        return pipeline.predict_proba(restored)[:, 1]

    masker = shap.maskers.Independent(encoded[:-1], max_samples=len(background))
    result = shap.ExactExplainer(positive_probability, masker)(encoded[-1:], max_evals=2 ** len(FEATURES))
    base = float(result.base_values[0])
    values = result.values[0]
    if not np.isfinite(values).all() or not np.isclose(base + values.sum(), probability, rtol=0, atol=1e-7):
        raise ValueError("SHAP contributions do not reconcile with the served probability")
    return ShapExplanation(
        status="available", output="payment_difficulty_probability",
        method="exact_interventional", baseline_probability=base,
        background_size=len(background), background_source=reference,
        contributions=[{"feature": field, "value": value} for field, value in zip(FEATURES, values)],
    )
