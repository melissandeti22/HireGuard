# Job posting fraud analysis, user scan history, deletion, and feedback endpoints.

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from backend.extensions import db
from backend.models import AnalysisRecord, AuditLog
from backend.security import db_get_user, sanitize_pii
from shared.preprocessor import MAX_TEXT_LENGTH, MIN_TEXT_LENGTH, Preprocessor

analysis_bp = Blueprint("analysis", __name__, url_prefix="/api")
_validator = Preprocessor(min_length=MIN_TEXT_LENGTH, max_length=MAX_TEXT_LENGTH)


@analysis_bp.post("/analyze")
@jwt_required(optional=True)
def analyze_job():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    description = (data.get("description") or data.get("text") or "").strip()
    requirements = (data.get("requirements") or "").strip()
    benefits = (data.get("benefits") or "").strip()
    company_profile = (data.get("company_profile") or data.get("company_name") or "").strip()
    source_platform = (data.get("source_platform") or "Manual Paste").strip()

    combined_raw = "\n".join(
        p for p in [title, description, requirements, benefits, company_profile] if p
    )
    is_valid, err_msg = _validator.validate(combined_raw)
    if not is_valid:
        return jsonify(
            {
                "error": err_msg,
                "bounds": {"min_length": MIN_TEXT_LENGTH, "max_length": MAX_TEXT_LENGTH},
            }
        ), 400

    ml_service = current_app.extensions["ml_service"]
    result = ml_service.analyze_posting(
        title=title,
        description=description,
        requirements=requirements,
        benefits=benefits,
        company_profile=company_profile,
    )

    user = db_get_user(get_jwt_identity())
    sanitized_combined = sanitize_pii(combined_raw)

    record = AnalysisRecord(
        user_id=user.id if user else None,
        title=title[:250] if title else "Untitled Posting",
        company_name=company_profile[:250] if company_profile else None,
        source_platform=source_platform[:80],
        sanitized_text=sanitized_combined,
        fraud_score=result["fraud_score"],
        verdict=result["verdict"],
        risk_band=result["risk_band"],
        feature_vector=result["feature_vector"],
        top_indicators=result["top_indicators"],
        model_version=result["model_version"],
        inference_ms=result["inference_ms"],
    )
    db.session.add(record)
    db.session.commit()

    return jsonify({"analysis_id": record.id, **result}), 200


@analysis_bp.get("/history")
@jwt_required()
def get_history():
    user = db_get_user(get_jwt_identity())
    if not user:
        return jsonify({"error": "User not found."}), 404

    page = max(1, request.args.get("page", default=1, type=int))
    per_page = min(50, max(1, request.args.get("per_page", default=15, type=int)))
    verdict_filter = (request.args.get("verdict") or "").strip()
    search = (request.args.get("q") or "").strip()

    query = AnalysisRecord.query.filter_by(user_id=user.id)
    if verdict_filter in {"Fraudulent", "Legitimate"}:
        query = query.filter_by(verdict=verdict_filter)
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            (AnalysisRecord.title.ilike(like_term))
            | (AnalysisRecord.company_name.ilike(like_term))
            | (AnalysisRecord.source_platform.ilike(like_term))
        )

    pagination = query.order_by(AnalysisRecord.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify(
        {
            "items": [item.to_dict() for item in pagination.items],
            "total": pagination.total,
            "page": pagination.page,
            "pages": pagination.pages,
        }
    ), 200


@analysis_bp.delete("/history/<int:analysis_id>")
@jwt_required()
def delete_history_item(analysis_id: int):
    user = db_get_user(get_jwt_identity())
    record = AnalysisRecord.query.get_or_404(analysis_id)
    if not user or (record.user_id != user.id and user.role != "admin"):
        return jsonify({"error": "Forbidden: you can only delete your own scan records."}), 403

    db.session.delete(record)
    db.session.add(
        AuditLog(
            actor_user_id=user.id,
            action="ANALYSIS_DELETED",
            target_type="analysis_record",
            target_id=str(analysis_id),
            details={"title": record.title},
        )
    )
    db.session.commit()
    return jsonify({"message": "Scan record deleted."}), 200


@analysis_bp.post("/history/<int:analysis_id>/feedback")
@jwt_required()
def submit_feedback(analysis_id: int):
    user = db_get_user(get_jwt_identity())
    record = AnalysisRecord.query.get_or_404(analysis_id)
    if user and record.user_id not in (None, user.id) and user.role != "admin":
        return jsonify({"error": "Forbidden."}), 403

    data = request.get_json(silent=True) or {}
    feedback = (data.get("feedback") or "").strip().lower()
    if feedback not in {"accurate", "false_positive", "false_negative"}:
        return jsonify({"error": "Feedback must be 'accurate', 'false_positive', or 'false_negative'."}), 400

    record.user_feedback = feedback
    db.session.commit()
    return jsonify({"message": "Feedback recorded.", "record": record.to_dict()}), 200
