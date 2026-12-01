# Authentication, role-based access control, and NFR-09 PII sanitization.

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
