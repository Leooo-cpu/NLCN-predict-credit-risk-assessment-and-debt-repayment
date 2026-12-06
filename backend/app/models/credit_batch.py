from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.types import JSONType


class CreditBatch(Base):
    __tablename__ = "credit_batches"
    __table_args__ = (UniqueConstraint("created_by", "request_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_key: Mapped[str] = mapped_column(String(36))
    request_signature: Mapped[str] = mapped_column(String(64))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("credit_batches.id"))
    model_version: Mapped[str] = mapped_column(String(64))
    model_checksum: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(64))
    deployment_number: Mapped[int | None]
    threshold: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16), index=True, default="queued")
    total: Mapped[int]
    succeeded: Mapped[int] = mapped_column(default=0)
    failed: Mapped[int] = mapped_column(default=0)
    lease_token: Mapped[str | None] = mapped_column(String(32))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CreditBatchItem(Base):
    __tablename__ = "credit_batch_items"
    __table_args__ = (Index("ix_credit_batch_items_job_status", "job_id", "status", "case_id"),)

    job_id: Mapped[int] = mapped_column(ForeignKey("credit_batches.id", ondelete="CASCADE"), primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("credit_cases.id"), primary_key=True)
    input_revision: Mapped[int]
    inputs_snapshot: Mapped[dict] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(16))
    error: Mapped[str | None] = mapped_column(String(255))
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("credit_predictions.id", ondelete="SET NULL"))
