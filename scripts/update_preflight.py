"""Local and container preflight for update-project.ps1."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import os
import sqlite3
import subprocess
import sys

sys.path.insert(0, str(Path.cwd()))


def dataset():
    from app.training_jobs import dataset_status

    status = dataset_status()
    if status["ready"]:
        print(f"[OK] Home Credit: {status['labeled_rows']:,} hồ sơ có nhãn.")
    else:
        print(f"[CẢNH BÁO] {status['message']}")
        print("Tải từ https://www.kaggle.com/competitions/home-credit-default-risk/data")
        print(f"Đặt hai CSV gốc tại {os.environ.get('HOME_CREDIT_DATA_DIR', 'home-credit-default-risk cạnh repo')}.")
    return status["ready"]


def model():
    from app.config import get_settings
    from app.deployments import artifact_directory, read_manifest
    from app.drift_reference import read_drift_reference
    from app.scoring import predict_bundle
    from app.schemas import PredictRequest
    from training.activate import verify
    from app.scoring import load_bundle

    root = Path(get_settings().artifact_dir).resolve()
    try:
        manifest = read_manifest(root)
        if not manifest:
            raise FileNotFoundError("chưa kích hoạt phiên bản nào")
        version = manifest["version"]
        if manifest.get("relative_dir") != f"versions/{version}":
            raise ValueError("đường dẫn triển khai không khớp mã phiên bản")
        directory = artifact_directory(root, version)
        info, verified = verify(version, root)
        pipeline, _ = load_bundle(directory)
    except Exception as exc:
        print(f"[LỖI] Artifact chưa sẵn sàng ({type(exc).__name__}).")
        print("Với dataset hợp lệ, chạy update-project.ps1 -TrainModel hoặc dùng CLI trong README.")
        return False
    print(f"[OK] {version} · {info['algorithm']} · Ngưỡng {verified['prediction']['classification_threshold']}")
    print("[OK] Hợp đồng đầu vào và pipeline dùng được cho mô phỏng và đánh giá hàng loạt.")
    sample = PredictRequest.model_validate_json((directory / "sample_request.json").read_bytes())
    prediction = predict_bundle(sample, pipeline, info, include_explanation=True)
    if prediction.explanation and prediction.explanation.status == "available":
        print("[OK] Đã tính SHAP trên hồ sơ xác minh.")
    else:
        print("[CẢNH BÁO] Chưa tính được SHAP cho phiên bản này.")
    if read_drift_reference(directory, info):
        print("[OK] Có dữ liệu tham chiếu giám sát từ tập huấn luyện.")
    else:
        print("[CẢNH BÁO] Giám sát thay đổi dữ liệu: Chưa đủ dữ liệu đánh giá.")
    return True


def backup_database(url, directory):
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if url.get_backend_name() == "sqlite":
        source = Path(url.database).resolve()
        backup = directory / f"nlcn-{stamp}.sqlite3"
        with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as current, sqlite3.connect(backup) as target:
            current.backup(target)
            if target.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("Bản sao SQLite không vượt qua kiểm tra toàn vẹn.")
    else:
        backup = directory / f"nlcn-{stamp}.dump"
        command = ["pg_dump", "--no-password", "--format=custom", "--file", str(backup)]
        for flag, value in (("--host", url.host), ("--port", url.port), ("--username", url.username)):
            if value:
                command += [flag, str(value)]
        command += ["--dbname", url.database]
        environment = os.environ.copy()
        if url.password is not None:
            environment["PGPASSWORD"] = url.password
        if "sslmode" in url.query:
            environment["PGSSLMODE"] = str(url.query["sslmode"])
        try:
            result = subprocess.run(command, env=environment, capture_output=True, check=False)
        except FileNotFoundError as exc:
            raise RuntimeError("Cần cài pg_dump và đưa vào PATH để sao lưu trước migration phân quyền.") from exc
        if result.returncode:
            raise RuntimeError("pg_dump thất bại. Kiểm tra quyền sao lưu và phiên bản PostgreSQL trước khi chạy lại.")
    print(f"[OK] Đã sao lưu trước migration phân quyền: {backup}")


def database(apply, backup_dir, expected_target=None):
    from sqlalchemy import inspect, text
    from app.database import engine, init_db

    url = engine.url
    backend = url.get_backend_name()
    if backend not in ("postgresql", "sqlite"):
        raise ValueError("NLCN hỗ trợ SQLite hoặc PostgreSQL.")
    if backend == "sqlite" and (not url.database or url.database == ":memory:"):
        raise ValueError("Cần cấu hình SQLite lưu trên đĩa.")
    target = f"SQLite {Path(url.database).resolve()}" if backend == "sqlite" else f"PostgreSQL {url.host}:{url.port or 5432}/{url.database}"
    if expected_target and target != expected_target:
        raise ValueError("Cấu hình database khác với phiên Local đang chạy. Xác minh DATABASE_URL và dừng phiên cũ trước khi tiếp tục.")
    if backend == "sqlite" and not Path(url.database).is_file() and not apply:
        print("[OK] SQLite sẽ được tạo tại đường dẫn đã cấu hình khi khởi chạy.")
        return
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        if backend == "sqlite" and connection.exec_driver_sql("PRAGMA quick_check").scalar() != "ok":
            raise ValueError("Kiểm tra toàn vẹn SQLite thất bại.")
        tables = inspect(connection)
        needs_backup = tables.has_table("users") and (
            not tables.has_table("schema_migrations")
            or connection.execute(text(
                "SELECT version FROM schema_migrations WHERE version = :version"
            ), {"version": "20261108_two_active_roles"}).first() is None
        )
    print(f"[OK] Kết nối {backend} đã xác minh.")
    if apply:
        if needs_backup:
            backup_database(url, backup_dir)
        init_db()
        print("[OK] Schema đã sẵn sàng.")


def local_database(action, expected_target):
    from dotenv import dotenv_values
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import OperationalError
    from app.config import get_settings

    settings = get_settings()
    if "database_url" not in settings.model_fields_set:
        raise ValueError("Cần cấu hình DATABASE_URL trong backend/.env hoặc môi trường.")
    url = make_url(settings.database_url)
    backend = url.get_backend_name()
    docker_port = None
    if backend == "postgresql":
        port = url.port or 5432  # PostgreSQL protocol default when the URL omits the port.
        if not url.host or not url.database:
            raise ValueError("DATABASE_URL PostgreSQL cần chỉ rõ máy chủ và tên database.")
        target = f"PostgreSQL {url.host}:{port}/{url.database}"
        if url.host in ("localhost", "127.0.0.1"):
            published = dotenv_values(Path.cwd().parent / ".env").get("NLCN_POSTGRES_PORT")
            if published:
                if int(published) != port:
                    raise ValueError("Cổng PostgreSQL trong DATABASE_URL cần khớp NLCN_POSTGRES_PORT trong .env.")
                docker_port = port
    elif backend == "sqlite":
        if not url.database or url.database == ":memory:":
            raise ValueError("Cần cấu hình SQLite lưu trên đĩa.")
        path = Path(url.database).resolve()
        target = f"SQLite {path}"
    else:
        raise ValueError("DATABASE_URL cần trỏ tới PostgreSQL hoặc SQLite đã cấu hình.")

    if action == "local-target":
        print(json.dumps({"backend": backend, "target": target, "docker_port": docker_port}))
        return 0
    if expected_target and target != expected_target:
        raise ValueError("DATABASE_URL đã thay đổi trong khi khởi chạy.")
    if backend == "sqlite":
        if path.is_file():
            with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as connection:
                if connection.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise ValueError("Kiểm tra toàn vẹn SQLite thất bại.")
    else:
        engine = create_engine(url, connect_args={"connect_timeout": 5})
        try:
            with engine.connect() as connection:
                if connection.exec_driver_sql("SELECT current_database()").scalar() != url.database:
                    raise ValueError("Database trả về tên khác DATABASE_URL.")
        except OperationalError:
            print("PostgreSQL chưa chấp nhận kết nối với cấu hình hiện tại.")
            return 2
        finally:
            engine.dispose()
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("dataset", "model", "database", "local-target", "local-connect"))
    parser.add_argument("--require-dataset", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup-dir", type=Path)
    parser.add_argument("--expected-target")
    args = parser.parse_args()
    if args.action == "dataset":
        return int(not dataset() and args.require_dataset)
    if args.action == "model":
        return int(not model())
    try:
        if args.action in ("local-target", "local-connect"):
            return local_database(args.action, args.expected_target)
        database(args.apply, args.backup_dir, args.expected_target)
    except (RuntimeError, ValueError) as exc:
        print(f"[LỖI] {exc}")
        return 1
    except Exception as exc:
        print(f"[LỖI] Không thể kiểm tra hoặc cập nhật database đã cấu hình ({type(exc).__name__}).")
        print("Kiểm tra DATABASE_URL, quyền truy cập và trạng thái database trước khi chạy lại.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
