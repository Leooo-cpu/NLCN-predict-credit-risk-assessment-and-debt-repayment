from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator

from app.home_credit_features import FEATURES, FEATURE_SPEC, frame_from_values


class _HomeCreditInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)
    amount_unit: Literal["HOME_CREDIT_SOURCE"] = Field(
        description="Xác nhận thang tiền gốc Home Credit; không tự đổi từ VND hoặc thu nhập tháng."
    )

    @model_validator(mode="after")
    def validate_contract(self):
        frame_from_values(self.model_dump())
        return self


def _field(name):
    spec = FEATURE_SPEC[name]
    kind = {"number": float, "integer": int, "string": str}[spec["kind"]]
    if spec["nullable"]:
        kind = kind | None
    return kind, Field(..., description=f"{spec['label']}; {spec['unit']}. Null chỉ khi không biết và trường cho phép.")


# Every key is required. Explicit null is allowed only where the shared contract permits it.
PredictRequest = create_model("PredictRequest", __base__=_HomeCreditInput, **{name: _field(name) for name in FEATURES})


class ShapContribution(BaseModel):
    feature: str
    value: float


class ShapExplanation(BaseModel):
    status: Literal["available", "unavailable"]
    reason: str | None = None
    output: Literal["payment_difficulty_probability"] | None = None
    method: Literal["exact_interventional"] | None = None
    baseline_probability: float | None = None
    background_size: int | None = None
    background_source: Literal["training_sample", "training_subset"] | None = None
    contributions: list[ShapContribution] = Field(default_factory=list)


class PredictResponse(BaseModel):
    payment_difficulty_probability: float
    other_outcome_probability: float
    predicted_payment_difficulty: bool
    classification_threshold: float
    risk_level: str = "NOT_VALIDATED"
    risk_bands_validated: bool = False
    credit_score: float
    credit_score_is_simulated: bool = True
    model_version: str
    deployment_number: int | None = None
    algorithm: str
    data_source: str
    outcome_definition: str
    probability_calibrated: bool = False
    imputed_features: list[str]
    shap_explanation: list[dict] = Field(default_factory=list)
    explanation: ShapExplanation | None = None
    explanation_note: str = "Giải thích SHAP mô tả đóng góp vào đầu ra của mô hình và không xác lập quan hệ nhân quả."
    disclaimer: str = "Ước lượng sự kiện TARGET=1 của Home Credit; 1-p không phải bảo đảm trả nợ đầy đủ. Điểm chỉ minh họa."


class TrainingRequest(BaseModel):
    requested_by: int
    requester_name: str = Field(min_length=1, max_length=255)


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model_version: str = Field(min_length=1, max_length=64)
    baseline: PredictRequest
    scenario: PredictRequest


class BatchPredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    model_version: str = Field(min_length=1, max_length=64)
    model_checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    threshold: float = Field(ge=0, le=1)
    rows: list[dict] = Field(min_length=1, max_length=16)
