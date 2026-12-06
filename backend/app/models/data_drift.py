from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.types import JSONType


class DataDriftRun(Base):
    __tablename__ = "data_drift_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    model_version: Mapped[str | None] = mapped_column(String(64), index=True)
    deployment_number: Mapped[int | None]
    status: Mapped[str] = mapped_column(String(24), index=True)
    trigger: Mapped[str] = mapped_column(String(12))
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sample_size: Mapped[int]
    report_json: Mapped[dict] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DataDriftSchedule(Base):
    __tablename__ = "data_drift_schedule"

    id: Mapped[int] = mapped_column(primary_key=True)
    window_days: Mapped[int]
    interval_hours: Mapped[int | None]
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
