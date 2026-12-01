# Administrative monitoring, model metrics, and audit log endpoints.

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity

from backend.extensions import db
from backend.models import AnalysisRecord, AuditLog, User
from backend.security import role_required

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/stats")
@role_required("admin")
def system_stats():
    total_scans = AnalysisRecord.query.count()
    fraud_scans = AnalysisRecord.query.filter_by(verdict="Fraudulent").count()
    legit_scans = total_scans - fraud_scans
    total_users = User.query.count()

    ml_service = current_app.extensions["ml_service"]
    recent_flagged = (
        AnalysisRecord.query.filter_by(verdict="Fraudulent")
        .order_by(AnalysisRecord.created_at.desc())
        .limit(10)
        .all()
    )

    return jsonify(
        {
            "summary": {
                "total_scans": total_scans,
                "fraudulent_scans": fraud_scans,
                "legitimate_scans": legit_scans,
                "flagged_rate": round(fraud_scans / total_scans, 4) if total_scans else 0.0,
                "total_users": total_users,
            },
            "model_info": {
                "model_version": ml_service.model_version,
                "explainer_backend": ml_service.explainer_backend,
                "nfr12_verified": ml_service.nfr12_verified,
                "benchmarks": ml_service.metadata.get("overall_test_benchmarks_nfr08", {}),
                "subset_benchmarks": ml_service.metadata.get("subset_test_benchmarks_nfr08", {}),
            },
            "recent_flagged": [r.to_dict() for r in recent_flagged],
        }
    ), 200


@admin_bp.get("/users")
@role_required("admin")
def list_users():
    users = User.query.order_by(User.created_at.desc()).all()
    return jsonify({"users": [u.to_dict() for u in users]}), 200


@admin_bp.patch("/users/<int:user_id>")
@role_required("admin")
def update_user(user_id: int):
    target = User.query.get_or_404(user_id)
    data = request.get_json(silent=True) or {}
    if "role" in data and data["role"] in {"job_seeker", "admin"}:
        target.role = data["role"]
    if "is_active" in data:
        target.is_active = bool(data["is_active"])

    db.session.add(
        AuditLog(
            actor_user_id=int(get_jwt_identity()),
            action="USER_UPDATED",
            target_type="user",
            target_id=str(target.id),
            details={"role": target.role, "is_active": target.is_active},
        )
    )
    db.session.commit()
    return jsonify({"user": target.to_dict()}), 200


@admin_bp.get("/audit-logs")
@role_required("admin")
def list_audit_logs():
    limit = min(100, max(1, request.args.get("limit", default=25, type=int)))
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return jsonify({"logs": [entry.to_dict() for entry in logs]}), 200


@admin_bp.get("/models")
@role_required("admin")
def list_models():
    from backend.models import ModelVersion

    versions = ModelVersion.query.order_by(ModelVersion.registered_at.desc()).all()
    return jsonify({"models": [m.to_dict() for m in versions]}), 200


@admin_bp.post("/models/<int:model_id>/activate")
@role_required("admin")
def activate_model(model_id: int):
    from backend.ml_service import HireGuardMLService
    from backend.models import ModelVersion

    target = ModelVersion.query.get_or_404(model_id)
    new_service = HireGuardMLService(target.artifact_dir)
    if not new_service.nfr12_verified:
        return jsonify({"error": "Model failed NFR-12 reference verification; activation aborted."}), 400

    ModelVersion.query.update({"is_active": False})
    target.is_active = True
    current_app.extensions["ml_service"] = new_service

    db.session.add(
        AuditLog(
            actor_user_id=int(get_jwt_identity()),
            action="MODEL_ACTIVATED",
            target_type="model_version",
            target_id=str(target.id),
            details={"version_tag": target.version_tag},
        )
    )
    db.session.commit()
    return jsonify({"message": f"Activated model {target.version_tag}", "model": target.to_dict()}), 200
