"""Validate the candidate in isolation before changing the active model."""
import argparse
import json
from pathlib import Path

from app import scoring
from app.config import get_settings
from app.deployments import artifact_directory, publish, read_manifest
from app.schemas import PredictRequest


def verify(version, root):
    directory = artifact_directory(root, version)
    pipeline, info = scoring.load_bundle(directory)
    if version != info["version"]:
        raise ValueError("Requested version does not match saved metadata")
    request = PredictRequest.model_validate_json((directory / "sample_request.json").read_text(encoding="utf-8"))
    prediction = scoring.predict_bundle(request, pipeline, info)
    if prediction.model_version != version:
        raise ValueError("Verification returned a different version")
    return info, {
        "version": version, "pipeline_reloaded": True, "prediction": prediction.model_dump(),
    }


def bootstrap_existing(root):
    manifest = read_manifest(root)
    if manifest and manifest.get("deployment_number") is None:
        expected = f"versions/{manifest['version']}"
        if manifest.get("relative_dir") != expected:
            raise ValueError("Invalid legacy artifact path")
        info, _ = verify(manifest["version"], root)
        publish(root, info, bootstrap=True)


def verify_and_activate(version: str, artifact_root=None, *, lock_held=False):
    from app.training_jobs import operation_lock

    root = Path(artifact_root or get_settings().artifact_dir).resolve()
    if not lock_held:
        with operation_lock(root):
            return verify_and_activate(version, root, lock_held=True)
    info, report = verify(version, root)
    bootstrap_existing(root)
    # Write verification before publication so a write failure preserves the previous deployment.
    directory = artifact_directory(root, version)
    path = directory / "activation_checks.json"
    if not path.exists():
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["deployment_number"] = publish(root, info)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--artifact-root", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_and_activate(args.version, args.artifact_root), indent=2, ensure_ascii=True))
