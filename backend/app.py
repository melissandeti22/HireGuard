# Flask application factory for HireGuard Drop 2 + Drop 3 Web UI.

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

FRONTEND_BUILD_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"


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



def _seed_active_model_version(app: Flask) -> None:
    from backend.models import ModelVersion

    ml_svc: HireGuardMLService = app.extensions["ml_service"]
    existing = ModelVersion.query.filter_by(version_tag=ml_svc.model_version).first()
    if existing is None:
        rf_bench = ml_svc.metadata.get("overall_test_benchmarks_nfr08", {}).get("random_forest", {})
        has_any_active = ModelVersion.query.filter_by(is_active=True).first() is not None
        db.session.add(
            ModelVersion(
                version_tag=ml_svc.model_version,
                artifact_dir=str(ml_svc.model_dir),
                algorithm="RandomForestClassifier",
                f1_score=rf_bench.get("f1_score"),
                roc_auc=rf_bench.get("roc_auc"),
                is_active=not has_any_active,
                metadata_snapshot={
                    "cv_best_f1": ml_svc.metadata.get("cv_best_f1"),
                    "best_hyperparameters": ml_svc.metadata.get("best_hyperparameters"),
                    "split_summary": ml_svc.metadata.get("split_summary"),
                },
            )
        )
        db.session.commit()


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
            mime = (
                "application/javascript"
                if filename.endswith(".js")
                else ("text/css" if filename.endswith(".css") else None)
            )
            return send_from_directory(FRONTEND_DIR, filename, mimetype=mime)
        return send_from_directory(FRONTEND_DIR, "index.html")

    with app.app_context():
        db.create_all()
        _ensure_user_oauth_columns()
        _seed_active_model_version(app)

    return app
