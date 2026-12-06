from tempfile import TemporaryFile
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.core.exceptions import NotFoundError
from app.core.roles import ADMIN, OFFICER
from app.database import get_db
from app.dependencies import require_roles
from app.models.credit_batch import CreditBatchItem
from app.models.credit_case import CreditCase, CreditPrediction
from app.models.user import User
from app.services.audit import write_audit
from app.services.credit_batches import get_job
from app.services.credit_predictions import case_filters
from app.services.credit_reports import create_excel, create_pdf

router = APIRouter(prefix="/api/credit-reports", tags=["credit-reports"])
access = require_roles(ADMIN, OFFICER)
PositiveId = Annotated[int, Field(gt=0)]


class ReportScope(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Predictions(ReportScope):
    mode: Literal["predictions"]
    prediction_ids: list[PositiveId] = Field(min_length=1, max_length=5000)


class Filter(ReportScope):
    mode: Literal["filter"]
    q: str = Field(default="", max_length=255)


class Case(ReportScope):
    mode: Literal["case"]
    case_id: PositiveId


class Batch(ReportScope):
    mode: Literal["batch"]
    batch_id: PositiveId


ExcelScope = Annotated[Predictions | Filter | Case | Batch, Field(discriminator="mode")]


def _predictions():
    return select(CreditPrediction, CreditCase, User.full_name).join(
        CreditCase, CreditCase.id == CreditPrediction.case_id,
    ).outerjoin(User, User.id == CreditPrediction.created_by)


def _download_headers(filename: str):
    return {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }


@router.get("/predictions/{prediction_id}/pdf")
def pdf(prediction_id: int, request: Request, db: Session = Depends(get_db), user=Depends(access)):
    row = db.execute(_predictions().where(CreditPrediction.id == prediction_id)).one_or_none()
    if row is None:
        raise NotFoundError("Không tìm thấy kết quả đánh giá đã lưu.")
    content = create_pdf(*row)
    write_audit(db, user=user, action="EXPORT_CREDIT_PDF", entity_type="credit_prediction", entity_id=prediction_id)
    browser_download = request.headers.get("accept") == "application/octet-stream"
    headers = {**_download_headers(f"bao-cao-du-doan-{prediction_id}.pdf"), "Vary": "Accept"}
    if browser_download:
        # The authenticated fetch creates its own downloadable object URL.
        headers.pop("Content-Disposition")
    media_type = "application/octet-stream" if browser_download else "application/pdf"
    return Response(content, media_type=media_type, headers=headers)


@router.post("/excel")
def excel(scope: ExcelScope, db: Session = Depends(get_db), user=Depends(access)):
    query = _predictions()
    if isinstance(scope, Batch):
        get_job(db, user, scope.batch_id)
        query = query.join(CreditBatchItem, CreditBatchItem.prediction_id == CreditPrediction.id).where(
            CreditBatchItem.job_id == scope.batch_id, CreditBatchItem.status == "succeeded",
        )
    elif isinstance(scope, Case):
        query = query.where(CreditPrediction.case_id == scope.case_id)
    elif isinstance(scope, Predictions):
        query = query.where(CreditPrediction.id.in_(set(scope.prediction_ids)))
    else:
        query = query.where(*case_filters(scope.q))
    rows = db.execute(query.order_by(CreditPrediction.id.desc()).execution_options(yield_per=250))
    output = TemporaryFile(mode="w+b")
    try:
        count = create_excel(output, rows)
        rows.close()
        if not count:
            raise NotFoundError("Phạm vi đã chọn chưa có kết quả đánh giá để xuất.")
        write_audit(db, user=user, action="EXPORT_CREDIT_EXCEL", entity_type="credit_report",
                    details={"scope": scope.mode, "rows": count})
        output.seek(0)
    except Exception:
        rows.close()
        output.close()
        raise
    return StreamingResponse(iter(lambda: output.read(1024 * 1024), b""),
                             background=BackgroundTask(output.close),
                             media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers=_download_headers("bao-cao-rui-ro-tin-dung.xlsx"))
