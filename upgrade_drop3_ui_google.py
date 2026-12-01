# Upgrade script for HireGuard Drop 3: Modern UI/UX, Landing Home Page, and Google Sign-In.

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent

FILES: dict[str, str] = {}

FILES["backend/config.py"] = """# Application configuration supporting SQLite, PostgreSQL, and Google OAuth.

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
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
"""

FILES["backend/models.py"] = """# Relational ORM models compatible with both SQLite and PostgreSQL.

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
"""

FILES["backend/routes/auth.py"] = """# Authentication endpoints: email/password and Google Identity Services OAuth.

from __future__ import annotations

import re
import secrets

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required

from backend.extensions import db
from backend.models import AuditLog, User
from backend.security import db_get_user, hash_password, verify_password

try:
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    HAS_GOOGLE_AUTH = True
except ImportError:
    HAS_GOOGLE_AUTH = False

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _unique_username(base_name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", (base_name or "user").strip()).strip("_")
    if len(cleaned) < 3:
        cleaned = f"user_{secrets.token_hex(2)}"
    cleaned = cleaned[:60]
    candidate = cleaned
    counter = 1
    while User.query.filter_by(username=candidate).first() is not None:
        candidate = f"{cleaned}_{counter}"
        counter += 1
    return candidate


@auth_bp.get("/config")
def auth_config():
    client_id = current_app.config.get("GOOGLE_CLIENT_ID", "")
    return jsonify(
        {
            "google_enabled": bool(client_id and HAS_GOOGLE_AUTH),
            "google_client_id": client_id if (client_id and HAS_GOOGLE_AUTH) else None,
        }
    ), 200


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
        auth_provider="local",
    )
    db.session.add(user)
    db.session.flush()

    db.session.add(
        AuditLog(
            actor_user_id=user.id,
            action="USER_REGISTERED",
            target_type="user",
            target_id=str(user.id),
            details={"role": role, "provider": "local"},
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


@auth_bp.post("/google")
def google_sign_in():
    if not HAS_GOOGLE_AUTH:
        return jsonify({"error": "Server missing google-auth library. Run: pip install google-auth requests"}), 500

    client_id = current_app.config.get("GOOGLE_CLIENT_ID", "")
    if not client_id:
        return jsonify({"error": "GOOGLE_CLIENT_ID is not configured on the server."}), 400

    data = request.get_json(silent=True) or {}
    credential = (data.get("credential") or "").strip()
    if not credential:
        return jsonify({"error": "Missing Google ID token credential."}), 400

    try:
        idinfo = google_id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            audience=client_id,
        )
    except Exception as exc:
        return jsonify({"error": f"Google token verification failed: {exc}"}), 401

    if not idinfo.get("email_verified"):
        return jsonify({"error": "Google account email is not verified."}), 403

    google_sub = str(idinfo["sub"])
    email = str(idinfo["email"]).strip().lower()
    full_name = str(idinfo.get("name") or email.split("@")[0])
    picture = idinfo.get("picture")

    user = User.query.filter((User.google_sub == google_sub) | (User.email == email)).first()
    created_new = False

    if user is None:
        is_first_user = User.query.count() == 0
        role = "admin" if is_first_user else "job_seeker"
        user = User(
            username=_unique_username(full_name),
            email=email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role=role,
            auth_provider="google",
            google_sub=google_sub,
            avatar_url=picture,
        )
        db.session.add(user)
        db.session.flush()
        created_new = True
    else:
        if not user.is_active:
            return jsonify({"error": "Account is deactivated."}), 403
        user.google_sub = google_sub
        if picture:
            user.avatar_url = picture
        if user.auth_provider == "local":
            user.auth_provider = "local+google"

    db.session.add(
        AuditLog(
            actor_user_id=user.id,
            action="USER_REGISTERED_GOOGLE" if created_new else "USER_LOGIN_GOOGLE",
            target_type="user",
            target_id=str(user.id),
            details={"email": email, "provider": "google"},
        )
    )
    db.session.commit()

    token = create_access_token(identity=str(user.id))
    return jsonify(
        {
            "message": "Signed in with Google.",
            "access_token": token,
            "user": user.to_dict(),
        }
    ), 200


@auth_bp.get("/me")
@jwt_required()
def me():
    user = db_get_user(get_jwt_identity())
    if not user:
        return jsonify({"error": "User not found."}), 404
    return jsonify({"user": user.to_dict()}), 200
"""

FILES["backend/app.py"] = """# Flask application factory for HireGuard Drop 2 + Drop 3 Web UI.

from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify, send_from_directory
from sqlalchemy import inspect, text

from backend.config import Config
from backend.extensions import cors, db, jwt
from backend.ml_service import HireGuardMLService
from backend.routes.admin import admin_bp
from backend.routes.analysis import analysis_bp
from backend.routes.auth import auth_bp

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def _ensure_user_oauth_columns() -> None:
    inspector = inspect(db.engine)
    if "users" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("users")}
    statements = []
    if "auth_provider" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN auth_provider VARCHAR(32) NOT NULL DEFAULT 'local'")
    if "google_sub" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN google_sub VARCHAR(128)")
    if "avatar_url" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN avatar_url VARCHAR(512)")

    if statements:
        with db.engine.begin() as conn:
            for stmt in statements:
                conn.execute(text(stmt))
            if "google_sub" not in existing:
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_sub ON users (google_sub)"))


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

    @app.get("/")
    def serve_index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/<path:filename>")
    def serve_frontend_assets(filename: str):
        if filename.startswith("api/"):
            return jsonify({"error": "Not found"}), 404
        asset = FRONTEND_DIR / filename
        if asset.is_file():
            return send_from_directory(FRONTEND_DIR, filename)
        return send_from_directory(FRONTEND_DIR, "index.html")

    with app.app_context():
        db.create_all()
        _ensure_user_oauth_columns()

    return app
"""

FILES["frontend/index.html"] = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>HireGuard | AI-Powered Recruitment Fraud Shield</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="/styles.css" />
  <script src="https://accounts.google.com/gsi/client" async defer></script>
</head>
<body>
  <!-- TOP NAVIGATION BAR -->
  <header class="topbar">
    <div class="topbar-inner">
      <a href="#home" class="brand" id="brandHomeLink">
        <div class="brand-logo" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
            <path d="m9 12 2 2 4-4"/>
          </svg>
        </div>
        <div>
          <span class="brand-name">HireGuard</span>
          <span class="brand-tag">Explainable Job Fraud AI</span>
        </div>
      </a>

      <nav class="nav-links" aria-label="Primary navigation">
        <button class="nav-btn active" data-tab="home" type="button">Home</button>
        <button class="nav-btn" data-tab="scanner" type="button">Job Scanner</button>
        <button class="nav-btn" data-tab="history" type="button">Scan History</button>
        <button id="adminTabBtn" class="nav-btn hidden" data-tab="admin" type="button">Admin &amp; Benchmarks</button>
      </nav>

      <div class="topbar-right">
        <div id="healthBadge" class="health-pill" title="Backend &amp; Model Status">
          <span class="dot"></span>
          <span id="healthText">Connecting...</span>
        </div>
        <div id="authArea" class="auth-area">
          <button id="openAuthBtn" class="btn btn-primary btn-sm" type="button">Sign In</button>
        </div>
      </div>
    </div>
  </header>

  <!-- VIEW 1: LANDING HOME PAGE -->
  <div id="tab-home" class="tab-panel active">
    <section class="hero">
      <div class="hero-glow" aria-hidden="true"></div>
      <div class="hero-inner">
        <div class="hero-copy">
          <div class="eyebrow">
            <span class="eyebrow-dot"></span>
            Built for Kenyan &amp; Global Job Seekers &bull; SHAP Explainable AI
          </div>
          <h1>Verify Any Job Offer Before You Pay a Shilling or Share Your ID.</h1>
          <p class="hero-lead">
            Recruitment scams on WhatsApp, social media, and job boards rely on urgency, fake M-Pesa onboarding fees, and unverified Gmail contacts. HireGuard analyzes <strong>12 linguistic &amp; stylometric signals</strong> in milliseconds and explains exactly why a posting is safe or suspicious.
          </p>

          <div class="hero-cta-row">
            <button id="heroStartScanBtn" class="btn btn-primary btn-lg" type="button">
              Scan a Job Posting Now
              <span aria-hidden="true">&rarr;</span>
            </button>
            <button id="heroGoogleCtaBtn" class="btn btn-google-hero btn-lg" type="button">
              <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
                <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>
                <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>
                <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>
                <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>
              </svg>
              <span id="heroGoogleCtaLabel">Sign In with Google</span>
            </button>
          </div>

          <div class="trust-metrics">
            <div class="trust-stat">
              <strong>0.8670</strong>
              <span>Held-Out ROC-AUC</span>
            </div>
            <div class="trust-divider"></div>
            <div class="trust-stat">
              <strong>100%</strong>
              <span>Kenyan Test Subset F1</span>
            </div>
            <div class="trust-divider"></div>
            <div class="trust-stat">
              <strong>16,249</strong>
              <span>Verified Training Postings</span>
            </div>
            <div class="trust-divider"></div>
            <div class="trust-stat">
              <strong>NFR-09</strong>
              <span>Auto PII Redaction</span>
            </div>
          </div>
        </div>

        <!-- Live Interactive Preview Card on Hero -->
        <div class="hero-preview-card">
          <div class="preview-header">
            <span class="preview-dot red"></span>
            <span class="preview-dot amber"></span>
            <span class="preview-dot green"></span>
            <span class="preview-title">Live Detection Preview</span>
          </div>
          <div class="preview-snippet">
            <div class="preview-tag">WhatsApp Forward Sample</div>
            <p class="preview-job-title">"URGENT: Online Data Entry Clerk (Nairobi) — Earn KES 4,500 Daily!"</p>
            <p class="preview-job-body">Pay KES 650 registration fee via M-Pesa Till before onboarding. Contact fastonboarding.ke@gmail.com...</p>
          </div>
          <div class="preview-score-row">
            <div>
              <span class="pill pill-fraud">HIGH RISK &bull; FRAUDULENT</span>
              <div class="preview-sub">SHAP TreeExplainer Attribution</div>
            </div>
            <div class="preview-pct">84.8%</div>
          </div>
          <div class="preview-bars">
            <div class="pbar-row">
              <span>Vague / Over-Promising Vocabulary</span>
              <span class="impact-pos">+0.1955</span>
            </div>
            <div class="pbar-track"><div class="pbar-fill danger" style="width: 92%"></div></div>
            <div class="pbar-row">
              <span>Free Email Provider Indicator</span>
              <span class="impact-pos">+0.0915</span>
            </div>
            <div class="pbar-track"><div class="pbar-fill danger" style="width: 56%"></div></div>
            <div class="pbar-row">
              <span>Imperative Urgency Frequency</span>
              <span class="impact-pos">+0.0377</span>
            </div>
            <div class="pbar-track"><div class="pbar-fill danger" style="width: 34%"></div></div>
          </div>
          <button id="previewTryLiveBtn" class="btn btn-outline-dark full-width" type="button">
            Run This Sample Live in Scanner &rarr;
          </button>
        </div>
      </div>
    </section>

    <section class="home-section">
      <div class="section-heading">
        <span class="section-kicker">How HireGuard Works</span>
        <h2>Three Steps From Suspicious Link to Clear Evidence</h2>
      </div>

      <div class="steps-grid">
        <div class="feature-card">
          <div class="step-num">01</div>
          <h3>Paste Any Job Advert</h3>
          <p class="muted">Copy text from WhatsApp forwards, BrighterMonday, Fuzu, LinkedIn, or SMS—no browser extension or special formatting needed.</p>
        </div>
        <div class="feature-card">
          <div class="step-num">02</div>
          <h3>12-Feature Stylometric Screening</h3>
          <p class="muted">Our Random Forest classifier evaluates lexical richness, sentence variance, readability, urgency imperatives, and free-email indicators.</p>
        </div>
        <div class="feature-card">
          <div class="step-num">03</div>
          <h3>SHAP Explanation &amp; Safe History</h3>
          <p class="muted">See exact positive and negative feature impacts, while emails and phone numbers are automatically scrubbed (NFR-09) before saving to PostgreSQL.</p>
        </div>
      </div>
    </section>

    <section class="home-section">
      <div class="section-heading">
        <span class="section-kicker">Try Instant Scenarios</span>
        <h2>Test Real-World Kenyan &amp; International Recruitment Patterns</h2>
      </div>

      <div class="scenarios-grid">
        <div class="scenario-card danger-border-top">
          <div class="scenario-top">
            <span class="pill pill-fraud">Scam Pattern 1</span>
            <span class="muted small">Mobile Money Fee Lure</span>
          </div>
          <h3>Nairobi Data Entry + M-Pesa Registration Fee</h3>
          <p class="muted">Promises KES 4,500 daily payouts from a smartphone and requests a KES 650 Till activation fee via Gmail.</p>
          <button class="btn btn-ghost full-width quick-scenario-btn" data-preset="scam_mpesa" type="button">Test in Scanner &rarr;</button>
        </div>

        <div class="scenario-card danger-border-top">
          <div class="scenario-top">
            <span class="pill pill-fraud">Scam Pattern 2</span>
            <span class="muted small">Zero-Experience Urgency</span>
          </div>
          <h3>Immediate Remote Logistics &amp; Package Handler</h3>
          <p class="muted">Heavy ALL-CAPS urgency, exclamation density, vague high-salary guarantees, and personal Yahoo contact.</p>
          <button class="btn btn-ghost full-width quick-scenario-btn" data-preset="scam_remote" type="button">Test in Scanner &rarr;</button>
        </div>

        <div class="scenario-card safe-border-top">
          <div class="scenario-top">
            <span class="pill pill-legit">Legitimate Benchmark</span>
            <span class="muted small">Verified Corporate Structure</span>
          </div>
          <h3>Junior Backend Software Engineer (Nairobi)</h3>
          <p class="muted">Balanced sentence complexity, concrete technical requirements, standard benefits, and corporate profile.</p>
          <button class="btn btn-ghost full-width quick-scenario-btn" data-preset="legit_safaricom" type="button">Test in Scanner &rarr;</button>
        </div>
      </div>
    </section>
  </div>

  <!-- VIEW 2: JOB SCAM SCANNER -->
  <main class="container">
    <section id="tab-scanner" class="tab-panel">
      <div class="grid-two">
        <!-- Input Form Card -->
        <div class="card">
          <div class="card-header">
            <div>
              <h2>Analyze Job Posting</h2>
              <p class="muted">Paste the job details below or load a sample scenario to inspect fraud probability and SHAP drivers.</p>
            </div>
            <div class="preset-group">
              <button id="loadScamPreset" class="btn btn-chip btn-chip-danger" type="button">M-Pesa Scam</button>
              <button id="loadRemoteScamPreset" class="btn btn-chip btn-chip-danger" type="button">Urgency Scam</button>
              <button id="loadLegitPreset" class="btn btn-chip btn-chip-safe" type="button">Legit Role</button>
            </div>
          </div>

          <form id="analyzeForm" class="form-stack">
            <div class="form-row">
              <div class="form-group">
                <label for="jobTitle">Job Title *</label>
                <input id="jobTitle" name="title" type="text" placeholder="e.g., Data Entry Clerk or Backend Software Engineer" required />
              </div>
              <div class="form-group">
                <label for="sourcePlatform">Source Platform</label>
                <select id="sourcePlatform" name="source_platform">
                  <option value="Manual Paste">Manual Paste</option>
                  <option value="WhatsApp / Telegram">WhatsApp / Telegram Forward</option>
                  <option value="BrighterMonday Kenya">BrighterMonday Kenya</option>
                  <option value="Fuzu">Fuzu</option>
                  <option value="MyJobMag">MyJobMag</option>
                  <option value="LinkedIn">LinkedIn</option>
                  <option value="Email / SMS">Direct Email / SMS</option>
                </select>
              </div>
            </div>

            <div class="form-group">
              <label for="companyProfile">Company Name / Profile</label>
              <input id="companyProfile" name="company_profile" type="text" placeholder="e.g., Safaricom PLC (or leave blank if undisclosed)" />
            </div>

            <div class="form-group">
              <div class="label-row">
                <label for="jobDescription">Job Description &amp; Contact Instructions *</label>
                <span id="charCounter" class="muted small">0 chars</span>
              </div>
              <textarea id="jobDescription" name="description" rows="6" placeholder="Paste the full job advert text, salary claims, application fees, email addresses, or phone contacts..." required></textarea>
            </div>

            <details class="optional-fields">
              <summary>+ Add Optional Requirements &amp; Benefits Sections</summary>
              <div class="form-row mt-sm">
                <div class="form-group">
                  <label for="jobRequirements">Requirements</label>
                  <textarea id="jobRequirements" name="requirements" rows="3" placeholder="Qualifications, years of experience, skills..."></textarea>
                </div>
                <div class="form-group">
                  <label for="jobBenefits">Benefits &amp; Compensation</label>
                  <textarea id="jobBenefits" name="benefits" rows="3" placeholder="Salary range, medical cover, allowances..."></textarea>
                </div>
              </div>
            </details>

            <div class="form-actions">
              <button id="clearFormBtn" class="btn btn-ghost" type="button">Clear Form</button>
              <button id="analyzeSubmitBtn" class="btn btn-primary" type="submit">Run Fraud Analysis</button>
            </div>
            <p class="privacy-note">Privacy Shield (NFR-09): Emails and phone numbers are automatically redacted before PostgreSQL persistence.</p>
          </form>
        </div>

        <!-- Results & Explainability Card -->
        <div class="card" id="resultCard">
          <div id="resultEmpty" class="empty-state">
            <div class="empty-icon">XAI</div>
            <h3>Ready to Screen a Job Listing</h3>
            <p class="muted">Submit any job posting on the left—or click one of the preset buttons—to view the Random Forest risk gauge, safety guidance, and SHAP feature attributions.</p>
          </div>

          <div id="resultContent" class="hidden">
            <div class="verdict-banner" id="verdictBanner">
              <div class="verdict-copy">
                <span class="badge" id="riskBandBadge">HIGH RISK</span>
                <h2 id="verdictHeading">Fraudulent</h2>
                <p id="verdictSubtext" class="muted">Model probability exceeds the 50% decision threshold.</p>
              </div>

              <!-- Radial SVG Risk Gauge -->
              <div class="gauge-wrap" aria-label="Fraud probability gauge">
                <svg class="radial-gauge" viewBox="0 0 120 120">
                  <circle class="gauge-bg" cx="60" cy="60" r="50" />
                  <circle id="gaugeArc" class="gauge-arc" cx="60" cy="60" r="50" stroke-dasharray="314.16" stroke-dashoffset="314.16" />
                </svg>
                <div class="gauge-center">
                  <span class="score-value" id="fraudScorePct">0%</span>
                  <span class="score-label">Fraud Score</span>
                </div>
              </div>
            </div>

            <div id="safetyAdviceBox" class="advice-box"></div>

            <div class="meta-strip">
              <span><strong>Scan ID:</strong> #<span id="resAnalysisId">-</span></span>
              <span><strong>Explainer:</strong> <span id="resExplainer">-</span></span>
              <span><strong>Latency:</strong> <span id="resLatency">-</span> ms</span>
              <button id="copyReportBtn" class="btn-link" type="button">Copy Report</button>
            </div>

            <div class="section-block">
              <h3>Top Stylometric Risk Drivers (SHAP Attribution)</h3>
              <p class="muted small">Red bars increase fraud risk; green bars reflect legitimate corporate writing patterns.</p>
              <div id="shapBars" class="shap-list"></div>
            </div>

            <details class="section-block vector-details">
              <summary>Inspect All 12 Extracted Stylometric Features</summary>
              <div class="table-wrap">
                <table class="data-table compact">
                  <thead>
                    <tr>
                      <th>Feature Key</th>
                      <th>Extracted Value</th>
                    </tr>
                  </thead>
                  <tbody id="featureVectorBody"></tbody>
                </table>
              </div>
            </details>
          </div>
        </div>
      </div>
    </section>

    <!-- VIEW 3: USER SCAN HISTORY -->
    <section id="tab-history" class="tab-panel">
      <div class="card">
        <div class="card-header">
          <div>
            <h2>My Scan History</h2>
            <p class="muted">All scans saved to your account in PostgreSQL. Label predictions to help improve future model updates.</p>
          </div>
          <div class="history-controls">
            <input id="historySearchInput" type="search" placeholder="Search job title..." class="search-input" />
            <select id="historyVerdictFilter" class="filter-select">
              <option value="all">All Verdicts</option>
              <option value="Fraudulent">Fraudulent Only</option>
              <option value="Legitimate">Legitimate Only</option>
            </select>
            <button id="refreshHistoryBtn" class="btn btn-ghost" type="button">Refresh</button>
          </div>
        </div>

        <div id="historyGuestPrompt" class="empty-state">
          <h3>Sign In to View Your History</h3>
          <p class="muted">Sign in with Google or your email account to track your past job scans and submit accuracy feedback.</p>
          <button id="historyLoginBtn" class="btn btn-primary" type="button">Sign In / Continue with Google</button>
        </div>

        <div id="historyTableWrap" class="table-wrap hidden">
          <table class="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Job Title</th>
                <th>Platform</th>
                <th>Fraud Score</th>
                <th>Verdict</th>
                <th>Scanned On</th>
                <th>Feedback</th>
              </tr>
            </thead>
            <tbody id="historyBody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- VIEW 4: ADMIN & BENCHMARKS -->
    <section id="tab-admin" class="tab-panel">
      <div class="kpi-grid" id="adminKpis">
        <div class="kpi-card">
          <span class="kpi-label">Total Scans</span>
          <strong class="kpi-val" id="kpiTotalScans">0</strong>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Flagged Fraudulent</span>
          <strong class="kpi-val danger-text" id="kpiFraudScans">0</strong>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Verified Legitimate</span>
          <strong class="kpi-val safe-text" id="kpiLegitScans">0</strong>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Fraud Flag Rate</span>
          <strong class="kpi-val" id="kpiFlagRate">0%</strong>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Registered Users</span>
          <strong class="kpi-val" id="kpiTotalUsers">0</strong>
        </div>
      </div>

      <div class="grid-two">
        <div class="card">
          <div class="card-header">
            <div>
              <h2>NFR-08 Model Benchmarks (Held-Out Test Set)</h2>
              <p class="muted">Comparative evaluation of the 12-feature Random Forest against baselines.</p>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>ROC-AUC</th>
                  <th>PR-AUC</th>
                  <th>F1-Score</th>
                  <th>Precision</th>
                  <th>Recall</th>
                </tr>
              </thead>
              <tbody id="overallBenchBody"></tbody>
            </table>
          </div>

          <h3 class="mt-lg">Regional Subset Performance (Kenya vs. EMSCAD)</h3>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Subset / Model</th>
                  <th>Samples</th>
                  <th>ROC-AUC</th>
                  <th>F1-Score</th>
                  <th>Precision</th>
                  <th>Recall</th>
                </tr>
              </thead>
              <tbody id="subsetBenchBody"></tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h2>Recent Flagged Postings</h2>
              <p class="muted">Latest postings classified as Fraudulent across all users.</p>
            </div>
            <button id="refreshAdminBtn" class="btn btn-ghost" type="button">Refresh</button>
          </div>
          <div id="recentFlaggedList" class="flagged-list"></div>
        </div>
      </div>

      <div class="grid-two mt-lg">
        <div class="card">
          <h2>User Accounts &amp; Role Management</h2>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>User</th>
                  <th>Provider</th>
                  <th>Role</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody id="adminUsersBody"></tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <h2>System Audit Logs</h2>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Target</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody id="auditLogsBody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  </main>

  <!-- AUTH MODAL WITH GOOGLE SIGN-IN -->
  <div id="authModal" class="modal-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="authModalTitle">
    <div class="modal-card">
      <div class="modal-header">
        <h2 id="authModalTitle">Sign In to HireGuard</h2>
        <button id="closeAuthModal" class="btn-icon" type="button" aria-label="Close">&times;</button>
      </div>

      <!-- Google Identity Services Container -->
      <div class="google-auth-section">
        <div id="googleButtonRenderTarget" class="google-btn-slot"></div>
        <button id="googleFallbackBtn" class="btn btn-google-modal full-width hidden" type="button">
          <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
            <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>
            <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>
            <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>
            <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>
          </svg>
          <span>Continue with Google</span>
        </button>

        <div id="googleSetupNotice" class="setup-notice hidden">
          <strong>Enable One-Click Google Sign-In:</strong>
          <ol>
            <li>Create an OAuth 2.0 Web Client ID in Google Cloud Console with Authorized JavaScript Origin <code>http://127.0.0.1:5000</code> (and <code>http://localhost:5000</code>).</li>
            <li>Add <code>GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com</code> to your <code>.env</code> file and restart Flask.</li>
          </ol>
        </div>
      </div>

      <div class="divider-or"><span>or continue with email</span></div>

      <div class="auth-switch">
        <button id="modeLoginBtn" class="switch-btn active" type="button">Sign In</button>
        <button id="modeRegisterBtn" class="switch-btn" type="button">Create Account</button>
      </div>

      <form id="authForm" class="form-stack">
        <div id="usernameGroup" class="form-group hidden">
          <label for="authUsername">Username</label>
          <input id="authUsername" type="text" placeholder="e.g., mel_researcher" />
        </div>
        <div class="form-group">
          <label for="authEmail">Email Address</label>
          <input id="authEmail" type="email" placeholder="mel@strathmore.edu" required />
        </div>
        <div class="form-group">
          <label for="authPassword">Password (min 8 characters)</label>
          <input id="authPassword" type="password" placeholder="••••••••" required />
        </div>
        <div id="authError" class="error-box hidden"></div>
        <button id="authSubmitBtn" class="btn btn-primary full-width" type="submit">Sign In</button>
      </form>
    </div>
  </div>

  <div id="toast" class="toast hidden" role="status"></div>

  <script src="/app.js"></script>
</body>
</html>
"""

FILES["frontend/styles.css"] = """/* HireGuard Upgraded Drop 3 Design System */
:root {
  --bg: #f1f5f9;
  --surface: #ffffff;
  --surface-subtle: #f8fafc;
  --border: #e2e8f0;
  --text: #0f172a;
  --muted: #475569;
  --primary: #2563eb;
  --primary-hover: #1d4ed8;
  --accent: #10b981;
  --danger: #dc2626;
  --danger-bg: #fef2f2;
  --danger-border: #fecaca;
  --warn: #d97706;
  --warn-bg: #fffbeb;
  --warn-border: #fde68a;
  --safe: #059669;
  --safe-bg: #ecfdf5;
  --safe-border: #a7f3d0;
  --radius: 14px;
  --shadow-sm: 0 1px 3px rgba(15, 23, 42, 0.06);
  --shadow-md: 0 10px 28px rgba(15, 23, 42, 0.08);
}

* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
}

/* TOPBAR */
.topbar {
  position: sticky;
  top: 0;
  z-index: 40;
  background: rgba(15, 23, 42, 0.94);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  color: #f8fafc;
}
.topbar-inner {
  max-width: 1320px;
  margin: 0 auto;
  padding: 0.75rem 1.5rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  flex-wrap: wrap;
}
.brand {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  text-decoration: none;
  color: inherit;
}
.brand-logo {
  width: 40px;
  height: 40px;
  border-radius: 11px;
  background: linear-gradient(135deg, #2563eb, #10b981);
  display: grid;
  place-items: center;
  color: #fff;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.35);
}
.brand-name { display: block; font-weight: 800; font-size: 1.12rem; letter-spacing: -0.2px; }
.brand-tag { display: block; font-size: 0.72rem; color: #94a3b8; }

.nav-links {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  background: rgba(255, 255, 255, 0.06);
  padding: 0.25rem;
  border-radius: 10px;
}
.nav-btn {
  background: transparent;
  border: none;
  color: #cbd5e1;
  padding: 0.48rem 0.95rem;
  border-radius: 8px;
  font: inherit;
  font-size: 0.86rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.18s ease;
}
.nav-btn:hover { color: #fff; background: rgba(255, 255, 255, 0.08); }
.nav-btn.active { background: #2563eb; color: #fff; box-shadow: 0 2px 8px rgba(37, 99, 235, 0.4); }

.topbar-right { display: flex; align-items: center; gap: 0.85rem; }
.health-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.34rem 0.75rem;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 600;
  background: rgba(255, 255, 255, 0.08);
  color: #e2e8f0;
}
.health-pill .dot { width: 8px; height: 8px; border-radius: 50%; background: #94a3b8; }
.health-pill.healthy .dot { background: #10b981; box-shadow: 0 0 8px #10b981; }
.health-pill.degraded .dot { background: #ef4444; }

.auth-area { display: flex; align-items: center; gap: 0.6rem; }
.user-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.14);
  padding: 0.28rem 0.75rem 0.28rem 0.35rem;
  border-radius: 999px;
  font-size: 0.82rem;
  font-weight: 600;
}
.avatar-img, .avatar-fallback {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  object-fit: cover;
}
.avatar-fallback {
  background: linear-gradient(135deg, #3b82f6, #10b981);
  display: grid;
  place-items: center;
  font-size: 0.75rem;
  font-weight: 800;
  color: #fff;
}

/* HERO / LANDING HOME PAGE */
.hero {
  position: relative;
  overflow: hidden;
  background: radial-gradient(circle at 15% 20%, #1e293b 0%, #0f172a 65%, #090d16 100%);
  color: #f8fafc;
  padding: 4.25rem 1.5rem 4.75rem;
  border-bottom: 1px solid #1e293b;
}
.hero-glow {
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgba(59, 130, 246, 0.16) 1px, transparent 1px);
  background-size: 28px 28px;
  pointer-events: none;
}
.hero-inner {
  position: relative;
  max-width: 1320px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: 1.15fr 0.85fr;
  gap: 2.75rem;
  align-items: center;
}
@media (max-width: 980px) { .hero-inner { grid-template-columns: 1fr; } }

.eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  background: rgba(37, 99, 235, 0.18);
  border: 1px solid rgba(96, 165, 250, 0.35);
  color: #93c5fd;
  padding: 0.35rem 0.85rem;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 700;
  margin-bottom: 1.15rem;
}
.eyebrow-dot { width: 7px; height: 7px; border-radius: 50%; background: #34d399; }
.hero h1 {
  margin: 0 0 1rem;
  font-size: clamp(2rem, 3.6vw, 3.05rem);
  line-height: 1.14;
  letter-spacing: -0.03em;
  font-weight: 800;
}
.hero-lead {
  color: #cbd5e1;
  font-size: 1.05rem;
  max-width: 620px;
  margin: 0 0 1.75rem;
}
.hero-cta-row { display: flex; flex-wrap: wrap; gap: 0.85rem; margin-bottom: 2.25rem; }

.trust-metrics {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 1.25rem;
  padding-top: 1.25rem;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
}
.trust-stat strong { display: block; font-size: 1.25rem; font-weight: 800; color: #fff; }
.trust-stat span { font-size: 0.76rem; color: #94a3b8; }
.trust-divider { width: 1px; height: 28px; background: rgba(255, 255, 255, 0.12); }

/* HERO PREVIEW CARD */
.hero-preview-card {
  background: #ffffff;
  color: var(--text);
  border-radius: 16px;
  padding: 1.35rem;
  box-shadow: 0 24px 50px rgba(0, 0, 0, 0.45);
  border: 1px solid rgba(255, 255, 255, 0.15);
}
.preview-header {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding-bottom: 0.8rem;
  border-bottom: 1px solid var(--border);
  margin-bottom: 0.9rem;
}
.preview-dot { width: 10px; height: 10px; border-radius: 50%; }
.preview-dot.red { background: #ef4444; }
.preview-dot.amber { background: #f59e0b; }
.preview-dot.green { background: #10b981; }
.preview-title { margin-left: auto; font-size: 0.76rem; font-weight: 700; color: var(--muted); }
.preview-snippet {
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 0.8rem;
  margin-bottom: 0.95rem;
}
.preview-tag { font-size: 0.7rem; font-weight: 700; text-transform: uppercase; color: var(--primary); margin-bottom: 0.25rem; }
.preview-job-title { margin: 0 0 0.25rem; font-weight: 700; font-size: 0.9rem; }
.preview-job-body { margin: 0; font-size: 0.8rem; color: var(--muted); }
.preview-score-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background: var(--danger-bg);
  border: 1px solid var(--danger-border);
  padding: 0.75rem 0.95rem;
  border-radius: 10px;
  margin-bottom: 0.95rem;
}
.preview-sub { font-size: 0.75rem; color: var(--muted); margin-top: 0.2rem; }
.preview-pct { font-size: 1.65rem; font-weight: 800; color: var(--danger); }
.preview-bars { display: flex; flex-direction: column; gap: 0.45rem; margin-bottom: 1rem; }
.pbar-row { display: flex; justify-content: space-between; font-size: 0.78rem; font-weight: 600; }
.pbar-track { height: 6px; background: #e2e8f0; border-radius: 999px; overflow: hidden; margin-bottom: 0.2rem; }
.pbar-fill.danger { height: 100%; background: var(--danger); border-radius: 999px; }

/* HOME SECTIONS */
.home-section { max-width: 1320px; margin: 3.25rem auto; padding: 0 1.5rem; }
.section-heading { text-align: center; max-width: 680px; margin: 0 auto 2rem; }
.section-kicker {
  display: inline-block;
  font-size: 0.76rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--primary);
  margin-bottom: 0.35rem;
}
.section-heading h2 { margin: 0; font-size: 1.65rem; letter-spacing: -0.02em; }

.steps-grid, .scenarios-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 1.35rem;
}
@media (max-width: 900px) { .steps-grid, .scenarios-grid { grid-template-columns: 1fr; } }

.feature-card, .scenario-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 1.5rem;
  box-shadow: var(--shadow-sm);
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}
.step-num {
  width: 36px;
  height: 36px;
  border-radius: 9px;
  background: #eff6ff;
  color: var(--primary);
  font-weight: 800;
  font-size: 0.88rem;
  display: grid;
  place-items: center;
}
.feature-card h3, .scenario-card h3 { margin: 0; font-size: 1.05rem; }
.scenario-card.danger-border-top { border-top: 4px solid var(--danger); }
.scenario-card.safe-border-top { border-top: 4px solid var(--safe); }
.scenario-top { display: flex; justify-content: space-between; align-items: center; }
.scenario-card .btn { margin-top: auto; }

/* MAIN WORKSPACE CONTAINER */
.container { max-width: 1320px; margin: 1.75rem auto; padding: 0 1.5rem 3.5rem; }
.tab-panel { display: none; }
.tab-panel.active { display: block; animation: fadeIn 0.2s ease; }
@keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }

.grid-two { display: grid; grid-template-columns: 1.04fr 0.96fr; gap: 1.5rem; align-items: start; }
@media (max-width: 960px) { .grid-two { grid-template-columns: 1fr; } }

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 1.5rem;
  box-shadow: var(--shadow-sm);
}
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 1rem;
  margin-bottom: 1.15rem;
  flex-wrap: wrap;
}
.card h2 { margin: 0 0 0.25rem; font-size: 1.2rem; letter-spacing: -0.01em; }
.card h3 { margin: 0 0 0.35rem; font-size: 1rem; }
.muted { color: var(--muted); margin: 0; font-size: 0.88rem; }
.small { font-size: 0.78rem; }
.mt-sm { margin-top: 0.75rem; }
.mt-lg { margin-top: 1.5rem; }

/* FORMS & BUTTONS */
.form-stack { display: flex; flex-direction: column; gap: 0.95rem; }
.form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 0.9rem; }
@media (max-width: 600px) { .form-row { grid-template-columns: 1fr; } }
.form-group { display: flex; flex-direction: column; gap: 0.32rem; }
.label-row { display: flex; justify-content: space-between; align-items: center; }
label { font-size: 0.82rem; font-weight: 700; color: var(--text); }
input, select, textarea {
  width: 100%;
  padding: 0.62rem 0.78rem;
  border: 1px solid var(--border);
  border-radius: 9px;
  font: inherit;
  font-size: 0.9rem;
  background: #fff;
  color: var(--text);
  transition: border-color 0.15s, box-shadow 0.15s;
}
input:focus, select:focus, textarea:focus {
  outline: none;
  border-color: var(--primary);
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.14);
}
.optional-fields summary {
  cursor: pointer;
  font-size: 0.84rem;
  font-weight: 700;
  color: var(--primary);
  user-select: none;
}
.form-actions { display: flex; justify-content: flex-end; gap: 0.65rem; }
.privacy-note { font-size: 0.77rem; color: var(--muted); margin: 0; }

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  border: none;
  border-radius: 9px;
  padding: 0.58rem 1.05rem;
  font: inherit;
  font-size: 0.88rem;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.16s ease;
}
.btn:disabled { opacity: 0.6; cursor: not-allowed; }
.btn-sm { padding: 0.42rem 0.85rem; font-size: 0.82rem; }
.btn-lg { padding: 0.78rem 1.35rem; font-size: 0.95rem; }
.btn-primary { background: var(--primary); color: #fff; }
.btn-primary:hover { background: var(--primary-hover); transform: translateY(-1px); }
.btn-ghost { background: #f1f5f9; color: var(--text); border: 1px solid var(--border); }
.btn-ghost:hover { background: #e2e8f0; }
.btn-outline { background: transparent; border: 1px solid rgba(255, 255, 255, 0.28); color: #fff; }
.btn-outline:hover { background: rgba(255, 255, 255, 0.1); }
.btn-outline-dark { background: #fff; border: 1px solid var(--border); color: var(--text); }
.btn-outline-dark:hover { background: var(--surface-subtle); border-color: #cbd5e1; }
.btn-google-hero { background: #ffffff; color: #0f172a; box-shadow: 0 4px 14px rgba(0, 0, 0, 0.2); }
.btn-google-hero:hover { background: #f8fafc; transform: translateY(-1px); }
.btn-google-modal { background: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; }
.btn-google-modal:hover { background: #f8fafc; }
.btn-link { background: none; border: none; color: var(--primary); font: inherit; font-weight: 700; cursor: pointer; padding: 0; margin-left: auto; }
.full-width { width: 100%; }

.preset-group { display: flex; gap: 0.4rem; flex-wrap: wrap; }
.btn-chip { padding: 0.34rem 0.68rem; font-size: 0.76rem; border-radius: 7px; }
.btn-chip-danger { background: var(--danger-bg); color: var(--danger); border: 1px solid var(--danger-border); }
.btn-chip-safe { background: var(--safe-bg); color: var(--safe); border: 1px solid var(--safe-border); }

/* RESULTS & RADIAL GAUGE */
.empty-state { text-align: center; padding: 3.25rem 1.5rem; }
.empty-icon {
  display: inline-grid;
  place-items: center;
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background: #eff6ff;
  color: var(--primary);
  font-weight: 800;
  margin-bottom: 0.75rem;
}

.verdict-banner {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1.1rem 1.25rem;
  border-radius: 12px;
  gap: 1rem;
  border: 1px solid var(--border);
}
.verdict-banner.fraud { background: var(--danger-bg); border-color: var(--danger-border); }
.verdict-banner.moderate { background: var(--warn-bg); border-color: var(--warn-border); }
.verdict-banner.legit { background: var(--safe-bg); border-color: var(--safe-border); }

.badge {
  display: inline-block;
  font-size: 0.72rem;
  font-weight: 800;
  padding: 0.2rem 0.6rem;
  border-radius: 999px;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  margin-bottom: 0.3rem;
}
.fraud .badge { background: var(--danger); color: #fff; }
.moderate .badge { background: var(--warn); color: #fff; }
.legit .badge { background: var(--safe); color: #fff; }

.gauge-wrap { position: relative; width: 104px; height: 104px; flex-shrink: 0; }
.radial-gauge { width: 104px; height: 104px; transform: rotate(-90deg); }
.gauge-bg { fill: none; stroke: rgba(15, 23, 42, 0.1); stroke-width: 10; }
.gauge-arc { fill: none; stroke: var(--primary); stroke-width: 10; stroke-linecap: round; transition: stroke-dashoffset 0.5s ease; }
.gauge-center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}
.score-value { font-size: 1.35rem; font-weight: 800; line-height: 1.1; }
.fraud .score-value { color: var(--danger); }
.moderate .score-value { color: var(--warn); }
.legit .score-value { color: var(--safe); }
.score-label { font-size: 0.66rem; font-weight: 700; color: var(--muted); text-transform: uppercase; }

.advice-box {
  margin-top: 0.9rem;
  padding: 0.75rem 0.95rem;
  border-radius: 10px;
  font-size: 0.84rem;
  background: var(--surface-subtle);
  border: 1px solid var(--border);
}

.meta-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 1rem;
  font-size: 0.8rem;
  color: var(--muted);
  padding: 0.85rem 0;
  border-bottom: 1px solid var(--border);
}

.section-block { margin-top: 1.15rem; }
.shap-list { display: flex; flex-direction: column; gap: 0.65rem; margin-top: 0.65rem; }
.shap-item {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 0.65rem 0.85rem;
  background: var(--surface-subtle);
}
.shap-top { display: flex; justify-content: space-between; font-size: 0.85rem; font-weight: 700; }
.shap-sub { display: flex; justify-content: space-between; font-size: 0.76rem; color: var(--muted); margin: 0.18rem 0 0.4rem; }
.shap-bar-bg { height: 7px; background: #e2e8f0; border-radius: 999px; overflow: hidden; }
.shap-bar-fill { height: 100%; border-radius: 999px; }
.impact-pos { color: var(--danger); }
.impact-neg { color: var(--safe); }
.fill-pos { background: var(--danger); }
.fill-neg { background: var(--safe); }

.vector-details summary { cursor: pointer; font-weight: 700; font-size: 0.86rem; color: var(--primary); }

/* TABLES & HISTORY */
.history-controls { display: flex; gap: 0.5rem; flex-wrap: wrap; }
.search-input { width: 210px; }
.filter-select { width: 165px; }

.table-wrap { overflow-x: auto; margin-top: 0.5rem; }
.data-table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
.data-table th, .data-table td {
  text-align: left;
  padding: 0.65rem 0.75rem;
  border-bottom: 1px solid var(--border);
}
.data-table th {
  background: var(--surface-subtle);
  font-weight: 700;
  color: var(--muted);
  font-size: 0.75rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.data-table.compact td, .data-table.compact th { padding: 0.42rem 0.6rem; }

.pill {
  display: inline-block;
  padding: 0.18rem 0.55rem;
  border-radius: 999px;
  font-size: 0.74rem;
  font-weight: 700;
}
.pill-fraud { background: var(--danger-bg); color: var(--danger); }
.pill-legit { background: var(--safe-bg); color: var(--safe); }

.fb-group { display: flex; gap: 0.3rem; flex-wrap: wrap; }
.fb-btn {
  padding: 0.24rem 0.52rem;
  font-size: 0.74rem;
  font-weight: 600;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: #fff;
  cursor: pointer;
}
.fb-btn.selected { background: var(--primary); color: #fff; border-color: var(--primary); }

/* ADMIN KPIS */
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
  gap: 1rem;
  margin-bottom: 1.5rem;
}
.kpi-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 1.1rem 1.25rem;
  box-shadow: var(--shadow-sm);
}
.kpi-label { display: block; font-size: 0.78rem; font-weight: 700; color: var(--muted); }
.kpi-val { display: block; font-size: 1.75rem; font-weight: 800; margin-top: 0.2rem; }
.danger-text { color: var(--danger); }
.safe-text { color: var(--safe); }

.flagged-list { display: flex; flex-direction: column; gap: 0.65rem; }
.flagged-item {
  border: 1px solid var(--danger-border);
  background: var(--danger-bg);
  border-radius: 10px;
  padding: 0.7rem 0.9rem;
}
.flagged-item-head { display: flex; justify-content: space-between; font-weight: 700; font-size: 0.88rem; }

/* MODAL & GOOGLE SIGN-IN */
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.62);
  backdrop-filter: blur(4px);
  display: grid;
  place-items: center;
  padding: 1rem;
  z-index: 50;
}
.modal-card {
  background: #fff;
  border-radius: 16px;
  width: 100%;
  max-width: 430px;
  padding: 1.55rem;
  box-shadow: 0 20px 45px rgba(0, 0, 0, 0.25);
}
.modal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; }
.modal-header h2 { margin: 0; font-size: 1.18rem; }
.btn-icon { background: none; border: none; font-size: 1.5rem; cursor: pointer; color: var(--muted); }

.google-auth-section { display: flex; flex-direction: column; gap: 0.65rem; }
.google-btn-slot { display: flex; justify-content: center; min-height: 40px; }
.setup-notice {
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  color: #1e3a8a;
  border-radius: 10px;
  padding: 0.7rem 0.85rem;
  font-size: 0.78rem;
}
.setup-notice ol { margin: 0.35rem 0 0; padding-left: 1.15rem; }
.setup-notice code { background: rgba(255, 255, 255, 0.8); padding: 0.08rem 0.3rem; border-radius: 4px; }

.divider-or {
  position: relative;
  text-align: center;
  margin: 1rem 0;
}
.divider-or::before {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  top: 50%;
  height: 1px;
  background: var(--border);
}
.divider-or span {
  position: relative;
  background: #fff;
  padding: 0 0.75rem;
  font-size: 0.76rem;
  font-weight: 600;
  color: var(--muted);
}

.auth-switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.35rem;
  margin-bottom: 1rem;
  background: #f1f5f9;
  padding: 0.28rem;
  border-radius: 10px;
}
.switch-btn { border: none; background: transparent; padding: 0.45rem; border-radius: 8px; font-weight: 700; cursor: pointer; }
.switch-btn.active { background: #fff; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1); }
.error-box { background: var(--danger-bg); color: var(--danger); border: 1px solid var(--danger-border); padding: 0.55rem 0.75rem; border-radius: 8px; font-size: 0.82rem; }

.toast {
  position: fixed;
  bottom: 1.35rem;
  right: 1.35rem;
  background: #0f172a;
  color: #fff;
  padding: 0.7rem 1.1rem;
  border-radius: 10px;
  font-size: 0.85rem;
  font-weight: 600;
  box-shadow: 0 10px 25px rgba(0, 0, 0, 0.24);
  z-index: 60;
}
.hidden { display: none !important; }
"""

FILES["frontend/app.js"] = """// HireGuard Upgraded Drop 3 Controller (Home, Scanner, History, Admin & Google Sign-In)

const API_BASE = "/api";

const PRESETS = {
  scam_mpesa: {
    title: "URGENT: Online Data Entry Clerk (Nairobi) - Earn KES 4,500 Daily!",
    source_platform: "WhatsApp / Telegram",
    company_profile: "",
    description:
      "Earn KES 4,500 daily working from your smartphone! No experience or CV needed. Pay a refundable KES 650 registration & portal activation fee via M-Pesa Till before onboarding. Limited slots available today! Contact fastonboarding.ke@gmail.com or WhatsApp +254 712 345 678 immediately.",
    requirements: "Must own a smartphone and active M-Pesa line. Start immediately!",
    benefits: "Instant daily M-Pesa payouts, work from home, guaranteed income!",
  },
  scam_remote: {
    title: "IMMEDIATE START!! Remote Logistics & Parcel Coordinator ($3,800/Week)",
    source_platform: "Email / SMS",
    company_profile: "",
    description:
      "WORK FROM HOME TODAY! Earn huge weekly commissions processing international packages! No interview required! Send your full name, ID copy, and bank details to quickhire_hr2026@yahoo.com right now to claim your spot!",
    requirements: "No prior qualifications needed! Must reply within 2 hours!",
    benefits: "Unlimited weekly bonuses, free laptop after deposit!",
  },
  legit_safaricom: {
    title: "Junior Software Engineer - Backend Systems",
    source_platform: "BrighterMonday Kenya",
    company_profile:
      "Safaricom PLC is a leading communications and technology company in East Africa.",
    description:
      "We are seeking a Junior Software Engineer to design, build, and maintain RESTful microservices, write automated unit and integration tests, and collaborate with cross-functional product engineering teams in Nairobi.",
    requirements:
      "Bachelor's degree in Computer Science or Software Engineering, 1+ year of experience with Python or Java, and familiarity with PostgreSQL and Git version control.",
    benefits:
      "Comprehensive medical cover, contributory pension scheme, annual leave, and structured engineering mentorship.",
  },
};

const state = {
  token: localStorage.getItem("hg_token") || null,
  user: JSON.parse(localStorage.getItem("hg_user") || "null"),
  authMode: "login",
  googleEnabled: false,
  googleClientId: null,
  historyCache: [],
  lastResult: null,
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.remove("hidden");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 3400);
}

async function apiFetch(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

// 1. Health & Auth Config
async function refreshHealth() {
  const badge = document.getElementById("healthBadge");
  const text = document.getElementById("healthText");
  try {
    const h = await apiFetch("/health");
    badge.className = `health-pill ${h.status === "healthy" ? "healthy" : "degraded"}`;
    text.textContent = `${h.status.toUpperCase()} • ${h.database.dialect}`;
  } catch (err) {
    badge.className = "health-pill degraded";
    text.textContent = "API Offline";
  }
}

async function initGoogleAuth() {
  try {
    const cfg = await apiFetch("/auth/config");
    state.googleEnabled = Boolean(cfg.google_enabled && cfg.google_client_id);
    state.googleClientId = cfg.google_client_id;
  } catch (_) {
    state.googleEnabled = false;
  }

  const renderSlot = document.getElementById("googleButtonRenderTarget");
  const fallbackBtn = document.getElementById("googleFallbackBtn");
  const setupNotice = document.getElementById("googleSetupNotice");

  if (state.googleEnabled && window.google?.accounts?.id) {
    window.google.accounts.id.initialize({
      client_id: state.googleClientId,
      callback: handleGoogleCredentialResponse,
    });
    renderSlot.innerHTML = "";
    window.google.accounts.id.renderButton(renderSlot, {
      theme: "outline",
      size: "large",
      width: 360,
      text: "continue_with",
    });
    fallbackBtn.classList.add("hidden");
    setupNotice.classList.add("hidden");
  } else {
    renderSlot.innerHTML = "";
    fallbackBtn.classList.remove("hidden");
  }
}

async function handleGoogleCredentialResponse(response) {
  if (!response?.credential) return;
  try {
    const res = await apiFetch("/auth/google", {
      method: "POST",
      body: JSON.stringify({ credential: response.credential }),
    });
    completeLogin(res.access_token, res.user, `Signed in with Google as ${res.user.username}`);
  } catch (err) {
    const errBox = document.getElementById("authError");
    errBox.textContent = err.message;
    errBox.classList.remove("hidden");
    showToast(err.message);
  }
}

// 2. Session & Auth UI
function completeLogin(token, user, message) {
  state.token = token;
  state.user = user;
  localStorage.setItem("hg_token", token);
  localStorage.setItem("hg_user", JSON.stringify(user));
  closeAuthModal();
  updateAuthUI();
  showToast(message || `Welcome, ${user.username}!`);
  if (document.getElementById("tab-history").classList.contains("active")) loadHistory();
  if (user.role === "admin" && document.getElementById("tab-admin").classList.contains("active")) {
    loadAdminDashboard();
  }
}

function updateAuthUI() {
  const authArea = document.getElementById("authArea");
  const adminTab = document.getElementById("adminTabBtn");
  const historyPrompt = document.getElementById("historyGuestPrompt");
  const historyWrap = document.getElementById("historyTableWrap");
  const heroGoogleLabel = document.getElementById("heroGoogleCtaLabel");

  if (state.user && state.token) {
    const initial = esc((state.user.username || "U")[0].toUpperCase());
    const avatarHtml = state.user.avatar_url
      ? `<img class="avatar-img" src="${esc(state.user.avatar_url)}" alt="" referrerpolicy="no-referrer" />`
      : `<span class="avatar-fallback">${initial}</span>`;

    authArea.innerHTML = `
      <span class="user-chip">${avatarHtml}${esc(state.user.username)}</span>
      <button id="logoutBtn" class="btn btn-outline btn-sm" type="button">Sign Out</button>
    `;
    document.getElementById("logoutBtn").addEventListener("click", logout);

    if (heroGoogleLabel) heroGoogleLabel.textContent = `Signed in as ${state.user.username}`;
    adminTab.classList.toggle("hidden", state.user.role !== "admin");
    historyPrompt.classList.add("hidden");
    historyWrap.classList.remove("hidden");
  } else {
    authArea.innerHTML = `<button id="openAuthBtn" class="btn btn-primary btn-sm" type="button">Sign In / Google</button>`;
    document.getElementById("openAuthBtn").addEventListener("click", () => openAuthModal("login"));
    if (heroGoogleLabel) heroGoogleLabel.textContent = "Sign In with Google";
    adminTab.classList.add("hidden");
    historyPrompt.classList.remove("hidden");
    historyWrap.classList.add("hidden");
  }
}

function logout() {
  state.token = null;
  state.user = null;
  localStorage.removeItem("hg_token");
  localStorage.removeItem("hg_user");
  updateAuthUI();
  switchTab("home");
  showToast("Signed out.");
}

function openAuthModal(mode = "login") {
  state.authMode = mode;
  const modal = document.getElementById("authModal");
  const title = document.getElementById("authModalTitle");
  const userGroup = document.getElementById("usernameGroup");
  const submitBtn = document.getElementById("authSubmitBtn");
  const errBox = document.getElementById("authError");

  errBox.classList.add("hidden");
  document.getElementById("modeLoginBtn").classList.toggle("active", mode === "login");
  document.getElementById("modeRegisterBtn").classList.toggle("active", mode === "register");

  if (mode === "register") {
    title.textContent = "Create HireGuard Account";
    userGroup.classList.remove("hidden");
    submitBtn.textContent = "Create Account";
  } else {
    title.textContent = "Sign In to HireGuard";
    userGroup.classList.add("hidden");
    submitBtn.textContent = "Sign In";
  }
  modal.classList.remove("hidden");
  initGoogleAuth();
}

function closeAuthModal() {
  document.getElementById("authModal").classList.add("hidden");
}

async function handleAuthSubmit(e) {
  e.preventDefault();
  const errBox = document.getElementById("authError");
  errBox.classList.add("hidden");

  const email = document.getElementById("authEmail").value.trim();
  const password = document.getElementById("authPassword").value;
  const username = document.getElementById("authUsername").value.trim();

  try {
    const endpoint = state.authMode === "register" ? "/auth/register" : "/auth/login";
    const payload = state.authMode === "register" ? { username, email, password } : { email, password };
    const res = await apiFetch(endpoint, { method: "POST", body: JSON.stringify(payload) });
    completeLogin(res.access_token, res.user, `Welcome, ${res.user.username}!`);
  } catch (err) {
    errBox.textContent = err.message;
    errBox.classList.remove("hidden");
  }
}

// 3. Navigation
function switchTab(tabName) {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
  window.scrollTo({ top: 0, behavior: "smooth" });

  if (tabName === "history" && state.token) loadHistory();
  if (tabName === "admin" && state.user?.role === "admin") loadAdminDashboard();
}

// 4. Scanner & Radial Gauge Rendering
function applyPreset(presetKey, autoRun = false) {
  const p = PRESETS[presetKey];
  if (!p) return;
  document.getElementById("jobTitle").value = p.title;
  document.getElementById("sourcePlatform").value = p.source_platform;
  document.getElementById("companyProfile").value = p.company_profile;
  document.getElementById("jobDescription").value = p.description;
  document.getElementById("jobRequirements").value = p.requirements;
  document.getElementById("jobBenefits").value = p.benefits;
  updateCharCounter();

  if (autoRun) {
    switchTab("scanner");
    document.getElementById("analyzeForm").requestSubmit();
  }
}

function updateCharCounter() {
  const len = document.getElementById("jobDescription").value.length;
  document.getElementById("charCounter").textContent = `${len} chars`;
}

function renderAnalysisResult(res) {
  state.lastResult = res;
  document.getElementById("resultEmpty").classList.add("hidden");
  document.getElementById("resultContent").classList.remove("hidden");

  const isFraud = res.verdict === "Fraudulent";
  const banner = document.getElementById("verdictBanner");
  banner.className = `verdict-banner ${isFraud ? "fraud" : "legit"}`;

  const pct = (res.fraud_score * 100).toFixed(1);
  const threshPct = (res.decision_threshold * 100).toFixed(0);

  document.getElementById("riskBandBadge").textContent = `${res.risk_band} Risk`;
  document.getElementById("verdictHeading").textContent = res.verdict;
  document.getElementById("verdictSubtext").textContent = isFraud
    ? `Tree-vote probability (${pct}%) exceeds the ${threshPct}% fraud threshold.`
    : `Tree-vote probability (${pct}%) is within safe bounds (< ${threshPct}%).`;
  document.getElementById("fraudScorePct").textContent = `${pct}%`;

  const circumference = 314.16;
  const arc = document.getElementById("gaugeArc");
  arc.style.strokeDashoffset = String(circumference * (1 - Math.min(1, Math.max(0, res.fraud_score))));
  arc.style.stroke = isFraud ? "#dc2626" : "#059669";

  const adviceBox = document.getElementById("safetyAdviceBox");
  adviceBox.innerHTML = isFraud
    ? `<strong>Safety Recommendation:</strong> Do <strong>not</strong> send M-Pesa registration fees, deposits, or national ID scans. Verify whether the employer has an official corporate domain rather than a free Gmail/Yahoo address.`
    : `<strong>Verification Tip:</strong> Stylometric indicators align with legitimate job listings. Still confirm the role on the employer's official careers page before sharing sensitive personal documents.`;

  document.getElementById("resAnalysisId").textContent = res.analysis_id;
  document.getElementById("resExplainer").textContent = res.explainer_backend;
  document.getElementById("resLatency").textContent = res.inference_ms;

  const shapContainer = document.getElementById("shapBars");
  const indicators = res.top_indicators || [];
  const maxAbs = Math.max(0.01, ...indicators.map((i) => Math.abs(i.impact)));

  shapContainer.innerHTML = indicators
    .map((item) => {
      const pos = item.impact >= 0;
      const widthPct = Math.min(100, (Math.abs(item.impact) / maxAbs) * 100).toFixed(1);
      const sign = pos ? "+" : "";
      return `
        <div class="shap-item">
          <div class="shap-top">
            <span>${esc(item.label)}</span>
            <span class="${pos ? "impact-pos" : "impact-neg"}">${sign}${item.impact.toFixed(4)}</span>
          </div>
          <div class="shap-sub">
            <span>Signal: <code>${esc(item.feature)}</code></span>
            <span>Observed: <strong>${item.value}</strong></span>
          </div>
          <div class="shap-bar-bg">
            <div class="shap-bar-fill ${pos ? "fill-pos" : "fill-neg"}" style="width: ${widthPct}%"></div>
          </div>
        </div>
      `;
    })
    .join("");

  const vecBody = document.getElementById("featureVectorBody");
  vecBody.innerHTML = Object.entries(res.feature_vector || {})
    .map(([k, v]) => `<tr><td><code>${esc(k)}</code></td><td>${v}</td></tr>`)
    .join("");
}

async function handleAnalyzeSubmit(e) {
  e.preventDefault();
  const btn = document.getElementById("analyzeSubmitBtn");
  btn.disabled = true;
  btn.textContent = "Analyzing Stylometry...";

  const payload = {
    title: document.getElementById("jobTitle").value.trim(),
    source_platform: document.getElementById("sourcePlatform").value,
    company_profile: document.getElementById("companyProfile").value.trim(),
    description: document.getElementById("jobDescription").value.trim(),
    requirements: document.getElementById("jobRequirements").value.trim(),
    benefits: document.getElementById("jobBenefits").value.trim(),
  };

  try {
    const res = await apiFetch("/analyze", { method: "POST", body: JSON.stringify(payload) });
    renderAnalysisResult(res);
    showToast(`Scan #${res.analysis_id} complete: ${res.verdict} (${(res.fraud_score * 100).toFixed(1)}%)`);
  } catch (err) {
    showToast(`Error: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Fraud Analysis";
  }
}

// 5. History & Filtering
function renderHistoryRows() {
  const tbody = document.getElementById("historyBody");
  const query = document.getElementById("historySearchInput").value.trim().toLowerCase();
  const verdictFilter = document.getElementById("historyVerdictFilter").value;

  const filtered = state.historyCache.filter((row) => {
    const matchesVerdict = verdictFilter === "all" || row.verdict === verdictFilter;
    const matchesText =
      !query ||
      (row.title || "").toLowerCase().includes(query) ||
      (row.source_platform || "").toLowerCase().includes(query);
    return matchesVerdict && matchesText;
  });

  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="muted">No matching scans found.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map((row) => {
      const isFraud = row.verdict === "Fraudulent";
      const fb = row.user_feedback || "";
      return `
        <tr>
          <td>#${row.id}</td>
          <td><strong>${esc(row.title)}</strong></td>
          <td>${esc(row.source_platform || "-")}</td>
          <td>${(row.fraud_score * 100).toFixed(1)}%</td>
          <td><span class="pill ${isFraud ? "pill-fraud" : "pill-legit"}">${esc(row.verdict)}</span></td>
          <td>${new Date(row.created_at).toLocaleString()}</td>
          <td>
            <div class="fb-group" data-id="${row.id}">
              <button class="fb-btn ${fb === "accurate" ? "selected" : ""}" data-fb="accurate" type="button">Accurate</button>
              <button class="fb-btn ${fb === "false_positive" ? "selected" : ""}" data-fb="false_positive" type="button">False Pos</button>
              <button class="fb-btn ${fb === "false_negative" ? "selected" : ""}" data-fb="false_negative" type="button">False Neg</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll(".fb-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.parentElement.dataset.id;
      const feedback = btn.dataset.fb;
      try {
        await apiFetch(`/history/${id}/feedback`, {
          method: "POST",
          body: JSON.stringify({ feedback }),
        });
        showToast(`Saved feedback (${feedback}) for scan #${id}`);
        loadHistory();
      } catch (err) {
        showToast(err.message);
      }
    });
  });
}

async function loadHistory() {
  if (!state.token) return;
  const tbody = document.getElementById("historyBody");
  tbody.innerHTML = `<tr><td colspan="7" class="muted">Loading scan history...</td></tr>`;
  try {
    const data = await apiFetch("/history?per_page=50");
    state.historyCache = data.items || [];
    renderHistoryRows();
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" class="danger-text">${esc(err.message)}</td></tr>`;
  }
}

// 6. Admin Dashboard
async function loadAdminDashboard() {
  if (state.user?.role !== "admin") return;
  try {
    const [stats, usersRes, logsRes] = await Promise.all([
      apiFetch("/admin/stats"),
      apiFetch("/admin/users"),
      apiFetch("/admin/audit-logs?limit=15"),
    ]);

    const s = stats.summary;
    document.getElementById("kpiTotalScans").textContent = s.total_scans;
    document.getElementById("kpiFraudScans").textContent = s.fraudulent_scans;
    document.getElementById("kpiLegitScans").textContent = s.legitimate_scans;
    document.getElementById("kpiFlagRate").textContent = `${(s.flagged_rate * 100).toFixed(1)}%`;
    document.getElementById("kpiTotalUsers").textContent = s.total_users;

    const bench = stats.model_info.benchmarks || {};
    document.getElementById("overallBenchBody").innerHTML = Object.entries(bench)
      .map(
        ([name, m]) => `
        <tr>
          <td><strong>${esc(name.replace(/_/g, " ").toUpperCase())}</strong></td>
          <td>${Number(m.roc_auc).toFixed(4)}</td>
          <td>${Number(m.pr_auc).toFixed(4)}</td>
          <td><strong>${Number(m.f1_score).toFixed(4)}</strong></td>
          <td>${Number(m.precision).toFixed(4)}</td>
          <td>${Number(m.recall).toFixed(4)}</td>
        </tr>`
      )
      .join("");

    const subsets = stats.model_info.subset_benchmarks || {};
    const subsetRows = [];
    for (const [subName, models] of Object.entries(subsets)) {
      const rf = models.random_forest;
      if (rf) {
        subsetRows.push(`
          <tr>
            <td><strong>${esc(subName)} (RF)</strong></td>
            <td>${rf.n_samples}</td>
            <td>${Number(rf.roc_auc).toFixed(4)}</td>
            <td><strong>${Number(rf.f1_score).toFixed(4)}</strong></td>
            <td>${Number(rf.precision).toFixed(4)}</td>
            <td>${Number(rf.recall).toFixed(4)}</td>
          </tr>`);
      }
    }
    document.getElementById("subsetBenchBody").innerHTML = subsetRows.join("");

    const flagged = stats.recent_flagged || [];
    document.getElementById("recentFlaggedList").innerHTML = flagged.length
      ? flagged
          .map(
            (r) => `
          <div class="flagged-item">
            <div class="flagged-item-head">
              <span>#${r.id} &mdash; ${esc(r.title)}</span>
              <span class="danger-text">${(r.fraud_score * 100).toFixed(1)}%</span>
            </div>
            <div class="muted small">Platform: ${esc(r.source_platform || "Manual")} &bull; ${new Date(r.created_at).toLocaleString()}</div>
          </div>`
          )
          .join("")
      : `<p class="muted">No fraudulent postings flagged yet.</p>`;

    document.getElementById("adminUsersBody").innerHTML = (usersRes.users || [])
      .map(
        (u) => `
        <tr>
          <td>${u.id}</td>
          <td><strong>${esc(u.username)}</strong><div class="muted small">${esc(u.email)}</div></td>
          <td><code>${esc(u.auth_provider || "local")}</code></td>
          <td>${esc(u.role)}</td>
          <td>
            <button class="fb-btn toggle-role-btn" data-id="${u.id}" data-role="${u.role === "admin" ? "job_seeker" : "admin"}" type="button">
              Make ${u.role === "admin" ? "Job Seeker" : "Admin"}
            </button>
          </td>
        </tr>`
      )
      .join("");

    document.querySelectorAll(".toggle-role-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/admin/users/${btn.dataset.id}`, {
            method: "PATCH",
            body: JSON.stringify({ role: btn.dataset.role }),
          });
          showToast("Updated user role.");
          loadAdminDashboard();
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    document.getElementById("auditLogsBody").innerHTML = (logsRes.logs || [])
      .map(
        (l) => `
        <tr>
          <td>${new Date(l.created_at).toLocaleTimeString()}</td>
          <td>#${l.actor_user_id ?? "-"}</td>
          <td><code>${esc(l.action)}</code></td>
          <td>${esc(l.target_type || "")} #${esc(l.target_id || "")}</td>
          <td class="small">${esc(JSON.stringify(l.details || {}))}</td>
        </tr>`
      )
      .join("");
  } catch (err) {
    showToast(`Admin load failed: ${err.message}`);
  }
}

// Initialization
document.addEventListener("DOMContentLoaded", () => {
  refreshHealth();
  updateAuthUI();
  setTimeout(initGoogleAuth, 400);

  document.getElementById("brandHomeLink").addEventListener("click", (e) => {
    e.preventDefault();
    switchTab("home");
  });

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // Hero & Home CTAs
  document.getElementById("heroStartScanBtn").addEventListener("click", () => switchTab("scanner"));
  document.getElementById("heroGoogleCtaBtn").addEventListener("click", () => {
    if (state.user) {
      switchTab("scanner");
    } else {
      openAuthModal("login");
    }
  });
  document.getElementById("previewTryLiveBtn").addEventListener("click", () => applyPreset("scam_mpesa", true));

  document.querySelectorAll(".quick-scenario-btn").forEach((btn) => {
    btn.addEventListener("click", () => applyPreset(btn.dataset.preset, true));
  });

  // Scanner events
  document.getElementById("analyzeForm").addEventListener("submit", handleAnalyzeSubmit);
  document.getElementById("jobDescription").addEventListener("input", updateCharCounter);
  document.getElementById("clearFormBtn").addEventListener("click", () => {
    document.getElementById("analyzeForm").reset();
    updateCharCounter();
  });

  document.getElementById("loadScamPreset").addEventListener("click", () => applyPreset("scam_mpesa", false));
  document.getElementById("loadRemoteScamPreset").addEventListener("click", () => applyPreset("scam_remote", false));
  document.getElementById("loadLegitPreset").addEventListener("click", () => applyPreset("legit_safaricom", false));

  document.getElementById("copyReportBtn").addEventListener("click", async () => {
    if (!state.lastResult) return;
    const r = state.lastResult;
    const top = (r.top_indicators || []).map((i) => `- ${i.label}: ${i.impact >= 0 ? "+" : ""}${i.impact.toFixed(4)}`).join("\n");
    const summary = `HireGuard Fraud Report (#${r.analysis_id})\nVerdict: ${r.verdict} (${r.risk_band} Risk — ${(r.fraud_score * 100).toFixed(1)}%)\nTop SHAP Drivers:\n${top}`;
    await navigator.clipboard.writeText(summary).catch(() => {});
    showToast("Fraud report copied to clipboard.");
  });

  // History filters
  document.getElementById("historyLoginBtn").addEventListener("click", () => openAuthModal("login"));
  document.getElementById("refreshHistoryBtn").addEventListener("click", loadHistory);
  document.getElementById("historySearchInput").addEventListener("input", renderHistoryRows);
  document.getElementById("historyVerdictFilter").addEventListener("change", renderHistoryRows);

  // Admin
  document.getElementById("refreshAdminBtn").addEventListener("click", loadAdminDashboard);

  // Auth Modal
  document.getElementById("closeAuthModal").addEventListener("click", closeAuthModal);
  document.getElementById("modeLoginBtn").addEventListener("click", () => openAuthModal("login"));
  document.getElementById("modeRegisterBtn").addEventListener("click", () => openAuthModal("register"));
  document.getElementById("authForm").addEventListener("submit", handleAuthSubmit);
  document.getElementById("googleFallbackBtn").addEventListener("click", () => {
    document.getElementById("googleSetupNotice").classList.toggle("hidden");
  });
});
"""


def main() -> None:
    for rel_path, content in FILES.items():
        target = ROOT / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        print(f"Updated {rel_path}")
    print("\nHireGuard UI/UX + Home Page + Google Sign-In upgrade complete!")


if __name__ == "__main__":
    main()
