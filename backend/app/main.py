from asyncio import to_thread
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.database import SessionLocal, init_db
from app.routers import auth, customers, dashboard, loans, models, users, home_credit, credit_cases, credit_case_imports, credit_batches, credit_reports, data_drift
from app.seed import seed_if_needed
from app.services.credit_batches import start_worker
from app.services.data_drift import start_drift_worker

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.seed_on_startup:
        db = SessionLocal()
        try:
            seed_if_needed(db)
        finally:
            db.close()
    workers = []
    if settings.batch_worker_enabled:
        workers.append(start_worker())
    if settings.drift_worker_enabled:
        workers.append(start_drift_worker())
    try:
        yield
    finally:
        for stop, _ in workers:
            stop.set()
        for _, thread in workers:
            await to_thread(thread.join, 5)


app = FastAPI(
    title="Credit Risk Support API",
    description=(
        "Hệ thống hỗ trợ đánh giá rủi ro tín dụng (Niên luận KTPM). "
        "Kết quả chỉ mang tính hỗ trợ, không thay thế quyết định cấp tín dụng thực tế. "
        "Dữ liệu demo là dữ liệu mô phỏng."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(customers.router)
app.include_router(loans.router)
app.include_router(dashboard.router)
app.include_router(models.router)
app.include_router(home_credit.router)
app.include_router(credit_case_imports.router)
app.include_router(credit_cases.router)
app.include_router(credit_batches.router)
app.include_router(credit_reports.router)
app.include_router(data_drift.router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "backend"}
