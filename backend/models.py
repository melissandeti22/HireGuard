# Relational ORM models compatible with both SQLite and PostgreSQL.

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
    auth_provider = db.Column(db.String(32), nullable=False, default="local")
    google_sub = db.Column(db.String(128), unique=True, nullable=True, index=True)
    avatar_url = db.Column(db.String(512), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    analyses = db.relationship("AnalysisRecord", back_populates="user", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "role": self.role,
            "auth_provider": self.auth_provider,
            "avatar_url": self.avatar_url,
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


class ModelVersion(db.Model):
    __tablename__ = "model_versions"

    id = db.Column(db.Integer, primary_key=True)
    version_tag = db.Column(db.String(80), unique=True, nullable=False, index=True)
    artifact_dir = db.Column(db.String(255), nullable=False)
    algorithm = db.Column(db.String(80), nullable=False, default="RandomForestClassifier")
    f1_score = db.Column(db.Float, nullable=True)
    roc_auc = db.Column(db.Float, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=False, index=True)
    metadata_snapshot = db.Column(db.JSON, nullable=True)
    registered_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "version_tag": self.version_tag,
            "artifact_dir": self.artifact_dir,
            "algorithm": self.algorithm,
            "f1_score": self.f1_score,
            "roc_auc": self.roc_auc,
            "is_active": self.is_active,
            "metadata_snapshot": self.metadata_snapshot or {},
            "registered_at": self.registered_at.isoformat() if self.registered_at else None,
        }
