from sqlalchemy import String, cast, or_

from app.core.exceptions import AppError
from app.models.credit_case import CreditCase, CreditPrediction


def case_filters(q=None, predicted=None):
    filters = []
    if q:
        filters.append(or_(
            CreditCase.display_name.ilike(f"%{q}%"), CreditCase.external_code.ilike(f"%{q}%"),
            cast(CreditCase.source_application_id, String).ilike(f"%{q}%"),
        ))
    if predicted is not None:
        filters.append(CreditCase.predictions.any() if predicted else ~CreditCase.predictions.any())
    return filters


def prediction_record(case_id, revision, inputs, result, user_id):
    if not result.get("data_source", "").startswith("Home Credit") or result.get("risk_level") != "NOT_VALIDATED":
        raise AppError("ML Service trả nguồn mô hình hoặc quy tắc phân nhóm không tương thích", 503)
    probability = result.get("payment_difficulty_probability")
    threshold = result.get("classification_threshold")
    label = result.get("predicted_payment_difficulty")
    if (type(probability) not in (int, float) or type(threshold) not in (int, float) or
            not 0 <= probability <= 1 or not 0 <= threshold <= 1 or label is not (probability >= threshold)):
        raise AppError("ML Service trả xác suất, ngưỡng hoặc nhãn không nhất quán", 503)
    return CreditPrediction(
        case_id=case_id, input_revision=revision, inputs_snapshot=inputs,
        model_version=result["model_version"], algorithm=result["algorithm"], data_source=result["data_source"],
        payment_difficulty_probability=probability, predicted_payment_difficulty=label,
        classification_threshold=threshold, risk_level=result["risk_level"],
        credit_score=result["credit_score"], response_json=result, created_by=user_id,
    )
