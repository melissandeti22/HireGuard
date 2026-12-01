# Authentication endpoints: email/password and Google Identity Services OAuth.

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
