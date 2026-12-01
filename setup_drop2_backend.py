# One-command generator for the HireGuard Drop 2 Flask + SQLAlchemy backend.

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent

FILES: dict[str, str] = {
    "backend/__init__.py": '# HireGuard Drop 2 Backend Package.\n',
    "backend/config.py": '''# Application configuration supporting SQLite and PostgreSQL via DATABASE_URL.

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _normalize_database_url(raw_url: str | None) -> str:
    if not raw_url:
        return f"sqlite:///{(BASE_DIR / 'hireguard.db').as_posix()}"
    if raw_url.startswith("postgres://"):
        return "postgresql://" + raw_url[len("postgres://") :]
    return raw_url


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "hireguard-dev-secret-key-change-in-prod")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "hireguard-jwt-secret-key-change-in-prod")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=12)

    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.getenv("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    MODEL_DIR = str((BASE_DIR / os.getenv("MODEL_DIR", "ml/artifacts")).resolve())
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*")
''',
    "backend/extensions.py": '''# Flask extension singletons.

from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
jwt = JWTManager()
cors = CORS()
''',
    "backend/security.py": r'''# Authentication, role-based access control, and NFR-09 PII sanitization.

from __future__ import annotations

import re
from functools import wraps
from typing import Callable

from flask import jsonify
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request
from werkzeug.security import check_password_hash, generate_password_hash

from backend.models import User

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)?\d{3,4}[\s.-]?\d{3,4}")


def hash_password(plain_password: str) -> str:
    return generate_password_hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, plain_password)


def sanitize_pii(text: str) -> str:
    # Redact emails and phone numbers before persisting job text to the database (NFR-09).
    cleaned = EMAIL_RE.sub("[REDACTED_EMAIL]", text or "")
    cleaned = PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    return cleaned.strip()


def role_required(*allowed_roles: str) -> Callable:
    # Decorator enforcing JWT authentication and role-based access control.

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            identity = get_jwt_identity()
            user = db_get_user(identity)
            if not user or not user.is_active:
                return jsonify({"error": "Authenticated user account not found or inactive."}), 401
            if allowed_roles and user.role not in allowed_roles:
                return jsonify({"error": "Forbidden: insufficient role privileges."}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def db_get_user(identity: str | int | None) -> User | None:
    if identity is None:
        return None
    try:
        return User.query.get(int(identity))
    except (TypeError, ValueError):
        return None
''',
    "backend/models.py": '''# Relational ORM models compatible with both SQLite and PostgreSQL.

from __future__ import annotations

from datetime import datetime, timezone
from backend.extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(32), nullable=False, default="job_seeker")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    analyses = db.relationship("AnalysisRecord", back_populates="user", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "role": self.role,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AnalysisRecord(db.Model):
    __tablename__ = "analysis_records"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    title = db.Column(db.String(255), nullable=False, default="Untitled Posting")
    company_name = db.Column(db.String(255), nullable=True)
    source_platform = db.Column(db.String(80), nullable=True)
    sanitized_text = db.Column(db.Text, nullable=False)

    fraud_score = db.Column(db.Float, nullable=False)
    verdict = db.Column(db.String(32), nullable=False)
    risk_band = db.Column(db.String(32), nullable=False)
    feature_vector = db.Column(db.JSON, nullable=False)
    top_indicators = db.Column(db.JSON, nullable=False)

    model_version = db.Column(db.String(80), nullable=False)
    inference_ms = db.Column(db.Float, nullable=False)
    user_feedback = db.Column(db.String(32), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    user = db.relationship("User", back_populates="analyses")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "company_name": self.company_name,
            "source_platform": self.source_platform,
            "fraud_score": round(float(self.fraud_score), 4),
            "verdict": self.verdict,
            "risk_band": self.risk_band,
            "feature_vector": self.feature_vector,
            "top_indicators": self.top_indicators,
            "model_version": self.model_version,
            "inference_ms": round(float(self.inference_ms), 2),
            "user_feedback": self.user_feedback,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    action = db.Column(db.String(80), nullable=False, index=True)
    target_type = db.Column(db.String(64), nullable=True)
    target_id = db.Column(db.String(64), nullable=True)
    details = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "actor_user_id": self.actor_user_id,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "details": self.details or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
''',
    "backend/ml_service.py": r'''# Model inference & explainability service with Windows App Control SHAP fallback.

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from shared.feature_extractor import FeatureExtractor  # noqa: E402
from shared.feature_schema import FEATURE_METADATA, FEATURE_NAMES  # noqa: E402

try:
    import shap  # type: ignore

    HAS_SHAP = True
except ImportError:
    HAS_SHAP = False


class HireGuardMLService:
    # Loads serialized Random Forest artifacts and executes real-time stylometric scoring.

    def __init__(self, model_dir: str | Path) -> None:
        self.model_dir = Path(model_dir)
        self.model_path = self.model_dir / "random_forest_model.joblib"
        self.metadata_path = self.model_dir / "model_metadata.json"

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Trained model artifact not found at {self.model_path}. Run Drop 1 ml.train first."
            )

        self.model = joblib.load(self.model_path)
        self.metadata: Dict[str, Any] = (
            json.loads(self.metadata_path.read_text(encoding="utf-8"))
            if self.metadata_path.exists()
            else {}
        )
        self.model_version = self.metadata.get("model_version", "rf-stylometric-v1")
        self.threshold = float(self.metadata.get("decision_threshold", 0.50))
        self.extractor = FeatureExtractor()

        self.explainer = None
        self.explainer_backend = "gini_directional_fallback"
        if HAS_SHAP:
            try:
                self.explainer = shap.TreeExplainer(self.model)
                self.explainer_backend = "shap_tree_explainer"
            except Exception:
                self.explainer = None
                self.explainer_backend = "gini_directional_fallback"

        self.nfr12_verified = self._verify_reference_samples()

    def _verify_reference_samples(self) -> bool:
        # Verify loaded model reproduces saved NFR-12 reference scores within tolerance.
        refs = self.metadata.get("reference_verification_samples_nfr12", [])
        if not refs:
            return True
        for sample in refs:
            vec = np.asarray([sample["feature_vector"]], dtype=float)
            df_vec = pd.DataFrame(vec, columns=FEATURE_NAMES)
            prob = float(self.model.predict_proba(df_vec)[0, 1])
            if abs(prob - float(sample["expected_tree_vote_score"])) > 1e-4:
                return False
        return True

    def _extract_feature_dict(self, full_text: str) -> Dict[str, float]:
        if hasattr(self.extractor, "build_vector"):
            raw = self.extractor.build_vector(full_text, enforce_bounds=False)
        elif hasattr(self.extractor, "extract_features"):
            raw = self.extractor.extract_features(full_text)
        else:
            raise AttributeError("FeatureExtractor must expose build_vector() or extract_features().")
        return {name: float(raw.get(name, 0.0)) for name in FEATURE_NAMES}

    def _compute_contributions(self, df_row: pd.DataFrame, feat_dict: Dict[str, float]) -> List[Dict[str, Any]]:
        contributions: List[Dict[str, Any]] = []
        if self.explainer is not None:
            try:
                shap_vals = self.explainer.shap_values(df_row)
                if isinstance(shap_vals, list):
                    vals = np.asarray(shap_vals[1])[0]
                elif getattr(shap_vals, "ndim", 2) == 3:
                    vals = np.asarray(shap_vals[0, :, 1])
                else:
                    vals = np.asarray(shap_vals)[0]

                for idx, fname in enumerate(FEATURE_NAMES):
                    meta = FEATURE_METADATA.get(fname, {})
                    contributions.append(
                        {
                            "feature": fname,
                            "label": meta.get("label", fname),
                            "value": round(feat_dict[fname], 4),
                            "impact": round(float(vals[idx]), 4),
                            "direction": "increases_risk" if vals[idx] > 0 else "decreases_risk",
                        }
                    )
                contributions.sort(key=lambda x: abs(x["impact"]), reverse=True)
                return contributions[:5]
            except Exception:
                pass

        importances = getattr(self.model, "feature_importances_", np.ones(len(FEATURE_NAMES)) / len(FEATURE_NAMES))
        for idx, fname in enumerate(FEATURE_NAMES):
            meta = FEATURE_METADATA.get(fname, {})
            val = feat_dict[fname]
            weight = float(importances[idx])
            signed_impact = weight * (1.0 if val > 0 else -0.25)
            contributions.append(
                {
                    "feature": fname,
                    "label": meta.get("label", fname),
                    "value": round(val, 4),
                    "impact": round(signed_impact, 4),
                    "direction": "increases_risk" if signed_impact > 0 else "decreases_risk",
                }
            )
        contributions.sort(key=lambda x: abs(x["impact"]), reverse=True)
        return contributions[:5]

    def analyze_posting(
        self,
        title: str = "",
        description: str = "",
        requirements: str = "",
        benefits: str = "",
        company_profile: str = "",
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        combined_text = "\n".join(
            part.strip()
            for part in [title, description, requirements, benefits, company_profile]
            if part and part.strip()
        )
        feat_dict = self._extract_feature_dict(combined_text)
        df_row = pd.DataFrame([[feat_dict[f] for f in FEATURE_NAMES]], columns=FEATURE_NAMES)

        fraud_score = float(self.model.predict_proba(df_row)[0, 1])
        is_fraud = fraud_score >= self.threshold
        verdict = "Fraudulent" if is_fraud else "Legitimate"
        if fraud_score >= 0.70:
            risk_band = "High"
        elif fraud_score >= self.threshold:
            risk_band = "Moderate"
        else:
            risk_band = "Low"

        top_indicators = self._compute_contributions(df_row, feat_dict)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return {
            "fraud_score": round(fraud_score, 4),
            "verdict": verdict,
            "risk_band": risk_band,
            "decision_threshold": self.threshold,
            "feature_vector": {k: round(v, 4) for k, v in feat_dict.items()},
            "top_indicators": top_indicators,
            "explainer_backend": self.explainer_backend,
            "model_version": self.model_version,
            "inference_ms": round(elapsed_ms, 2),
        }
''',
    "backend/routes/__init__.py": '# API Blueprint package for HireGuard.\n',
    "backend/routes/auth.py": '''# Authentication endpoints: register, login, and current profile.

from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required

from backend.extensions import db
from backend.models import AuditLog, User
from backend.security import db_get_user, hash_password, verify_password

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if len(username) < 3 or "@" not in email or len(password) < 8:
        return jsonify({"error": "Provide a valid username (3+ chars), email, and password (8+ chars)."}), 400

    if User.query.filter((User.username == username) | (User.email == email)).first():
        return jsonify({"error": "A user with that username or email already exists."}), 409

    is_first_user = User.query.count() == 0
    role = "admin" if is_first_user else "job_seeker"

    user = User(
        username=username,
        email=email,
        password_hash=hash_password(password),
        role=role,
    )
    db.session.add(user)
    db.session.flush()

    db.session.add(
        AuditLog(
            actor_user_id=user.id,
            action="USER_REGISTERED",
            target_type="user",
            target_id=str(user.id),
            details={"role": role},
        )
    )
    db.session.commit()

    token = create_access_token(identity=str(user.id))
    return jsonify({"message": "Registration successful.", "access_token": token, "user": user.to_dict()}), 201


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    identifier = (data.get("email") or data.get("username") or "").strip()
    password = data.get("password") or ""

    user = User.query.filter(
        (User.email == identifier.lower()) | (User.username == identifier)
    ).first()

    if not user or not verify_password(password, user.password_hash):
        return jsonify({"error": "Invalid credentials."}), 401
    if not user.is_active:
        return jsonify({"error": "Account is deactivated."}), 403

    token = create_access_token(identity=str(user.id))
    return jsonify({"access_token": token, "user": user.to_dict()}), 200


@auth_bp.get("/me")
@jwt_required()
def me():
    user = db_get_user(get_jwt_identity())
    if not user:
        return jsonify({"error": "User not found."}), 404
    return jsonify({"user": user.to_dict()}), 200
''',
    "backend/routes/analysis.py": r'''# Job posting fraud analysis, user scan history, and feedback endpoints.

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from backend.extensions import db
from backend.models import AnalysisRecord
from backend.security import db_get_user, sanitize_pii

analysis_bp = Blueprint("analysis", __name__, url_prefix="/api")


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

    if not (title or description or requirements):
        return jsonify({"error": "Provide at least a job title or description to analyze."}), 400

    ml_service = current_app.extensions["ml_service"]
    result = ml_service.analyze_posting(
        title=title,
        description=description,
        requirements=requirements,
        benefits=benefits,
        company_profile=company_profile,
    )

    user = db_get_user(get_jwt_identity())
    sanitized_combined = sanitize_pii(
        "\n".join(p for p in [title, description, requirements, benefits, company_profile] if p)
    )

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

    pagination = (
        AnalysisRecord.query.filter_by(user_id=user.id)
        .order_by(AnalysisRecord.created_at.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )
    return jsonify(
        {
            "items": [item.to_dict() for item in pagination.items],
            "total": pagination.total,
            "page": pagination.page,
            "pages": pagination.pages,
        }
    ), 200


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
''',
    "backend/routes/admin.py": '''# Administrative monitoring, model metrics, and audit log endpoints.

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
''',
    "backend/app.py": '''# Flask application factory for HireGuard Drop 2 REST API.

from __future__ import annotations

from flask import Flask, jsonify
from sqlalchemy import text

from backend.config import Config
from backend.extensions import cors, db, jwt
from backend.ml_service import HireGuardMLService
from backend.routes.admin import admin_bp
from backend.routes.analysis import analysis_bp
from backend.routes.auth import auth_bp


def create_app(config_object: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)

    db.init_app(app)
    jwt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    app.extensions["ml_service"] = HireGuardMLService(app.config["MODEL_DIR"])

    app.register_blueprint(auth_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(admin_bp)

    @app.get("/api/health")
    def health_check():
        db_ok = True
        db_dialect = db.engine.dialect.name
        try:
            db.session.execute(text("SELECT 1"))
        except Exception:
            db_ok = False

        ml_svc: HireGuardMLService = app.extensions["ml_service"]
        return jsonify(
            {
                "status": "healthy" if (db_ok and ml_svc.nfr12_verified) else "degraded",
                "database": {"connected": db_ok, "dialect": db_dialect},
                "model": {
                    "version": ml_svc.model_version,
                    "explainer": ml_svc.explainer_backend,
                    "nfr12_verified": ml_svc.nfr12_verified,
                },
            }
        ), 200

    with app.app_context():
        db.create_all()

    return app
''',
    "backend/wsgi.py": '''# WSGI & local development server entrypoint (`python -m backend.wsgi`).

from __future__ import annotations

import os
from backend.app import create_app

app = create_app()

if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_PORT", "5000"))
    debug = os.getenv("FLASK_ENV", "development") == "development"
    app.run(host=host, port=port, debug=debug)
''',
}


def main() -> None:
    for rel_path, content in FILES.items():
        target = ROOT / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        print(f"Created {rel_path}")
    print("\nDrop 2 backend package generated successfully!")


if __name__ == "__main__":
    main()