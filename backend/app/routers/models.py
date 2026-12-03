from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.roles import ADMIN, OFFICER
from app.database import get_db
from app.dependencies import require_roles
from app.models.model_registry import ModelRegistry
from app.models.user import User
from app.schemas.model_registry import ModelRegistryPublic
from app.services.ml_client import request_home_credit

router = APIRouter(prefix="/api/models", tags=["models"])
read = require_roles(ADMIN, OFFICER)
admin = require_roles(ADMIN)


@router.get("/current")
def current_model(
    _: User = Depends(require_roles(ADMIN, OFFICER)),
):
    return request_home_credit("GET", "/model/info")


@router.get("/curves")
def curves(_: User = Depends(read)):
    return request_home_credit("GET", "/model/curves")


@router.get("/deployments")
def deployments(_: User = Depends(read)):
    return request_home_credit("GET", "/model/deployments")


@router.get("/training")
def training_status(page: int = Query(1, ge=1, le=10000), _: User = Depends(admin)):
    return request_home_credit("GET", f"/training?page={page}", training=True)


@router.post("/training", status_code=202)
def start_training(current: User = Depends(admin)):
    return request_home_credit("POST", "/training", {
        "requested_by": current.id, "requester_name": current.full_name,
    }, training=True)


@router.post("/training/activate/{version}")
def activate_model(version: str, _: User = Depends(admin)):
    from re import fullmatch
    from app.core.exceptions import AppError

    if not fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", version):
        raise AppError("Mã artifact không hợp lệ.", 422)
    return request_home_credit("POST", f"/training/activate/{version}", training=True)


@router.get("", response_model=list[ModelRegistryPublic])
def list_models(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(ADMIN, OFFICER)),
):
    return db.query(ModelRegistry).order_by(ModelRegistry.created_at.desc()).all()
