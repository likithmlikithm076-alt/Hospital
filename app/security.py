import time
from collections import defaultdict, deque
from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import abort, current_app, flash, redirect, request, url_for
from flask_login import current_user, login_required
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.extensions import db
from app.models import AuditLog

# Simple in-memory login rate limiter (per IP+email, sliding window)
_LOGIN_FAILURES: dict[str, deque[float]] = defaultdict(deque)
RATE_LIMIT_MAX_ATTEMPTS = 8
RATE_LIMIT_WINDOW_SECONDS = 300


def _rate_key(email: str) -> str:
    ip = (request.remote_addr or "local") if request else "local"
    return f"{ip}:{(email or '').strip().lower()}"


def is_login_rate_limited(email: str) -> bool:
    if current_app.config.get("TESTING"):
        return False
    key = _rate_key(email)
    now = time.monotonic()
    bucket = _LOGIN_FAILURES[key]
    while bucket and now - bucket[0] > RATE_LIMIT_WINDOW_SECONDS:
        bucket.popleft()
    return len(bucket) >= RATE_LIMIT_MAX_ATTEMPTS


def record_login_failure(email: str) -> None:
    if current_app.config.get("TESTING"):
        return
    key = _rate_key(email)
    _LOGIN_FAILURES[key].append(time.monotonic())


def clear_login_failures(email: str) -> None:
    _LOGIN_FAILURES.pop(_rate_key(email), None)


def generate_reset_token(email: str) -> str:
    s = URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="carepulse-password-reset")
    return s.dumps(email.strip().lower())


def verify_reset_token(token: str) -> str | None:
    s = URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="carepulse-password-reset")
    max_age = current_app.config.get("RESET_TOKEN_MAX_AGE", 1800)
    try:
        return s.loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def roles_required(*roles: str):
    """Ensure the authenticated user has one of the allowed roles."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def is_safe_url(target: str | None) -> bool:
    """Prevent open redirect attacks after login."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


def redirect_to_dashboard(user=None):
    target_user = user or current_user
    if not target_user or not target_user.is_authenticated:
        return redirect(url_for("main.index"))
    if target_user.role == "admin":
        return redirect(url_for("admin.dashboard"))
    if target_user.role == "doctor":
        return redirect(url_for("doctor.dashboard"))
    if target_user.role == "patient":
        return redirect(url_for("patient.dashboard"))
    flash("Invalid account role. Please contact support.", "danger")
    return redirect(url_for("auth.login"))


def log_audit(action: str, entity_type: str, entity_id: int | None = None, details: str | None = None):
    """Record a lightweight audit event without breaking the main transaction on failure."""
    try:
        entry = AuditLog(
            user_id=current_user.id if current_user and current_user.is_authenticated else None,
            action=action[:80],
            entity_type=entity_type[:50],
            entity_id=entity_id,
            details=(details or "")[:255] or None,
            ip_address=(request.remote_addr or "")[:45] if request else None,
        )
        db.session.add(entry)
    except Exception:
        pass
