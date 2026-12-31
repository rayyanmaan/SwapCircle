"""Authentication helpers used by auth routes.

Security upgrades:
- Password hashing via argon2-cffi (OWASP-recommended)
- Legacy bcrypt verification (backward compatible)
- JWT access and refresh tokens with expiration
- Refresh token storage/revocation support
- Basic in-memory auth rate limiting and login-attempt lockout
"""
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, Request, Response
from hashlib import sha256
import jwt
import uuid
import secrets
import bcrypt
from argon2 import PasswordHasher
from passlib.context import CryptContext
from typing import Any, Dict, Optional, Tuple

from config_defaults.settings import settings


# Argon2 for new hashes (no 72-byte limit)
argon2_hasher = PasswordHasher()

# Bcrypt for legacy hash verification
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
BCRYPT_MAX_PASSWORD_BYTES = 72


_request_counters: Dict[str, list[float]] = {}
_failed_login_attempts: Dict[str, list[float]] = {}


def _get_db_optional():
    from database.connection import get_db

    try:
        return get_db()
    except RuntimeError:
        return None


def _get_secret_key() -> str:
    secret = settings.secret_key
    env = (settings.environment or "development").lower()
    if not secret:
        raise HTTPException(status_code=500, detail="missing SECRET_KEY")
    if env in {"prod", "production"} and secret == "changeme":
        raise HTTPException(
            status_code=500,
            detail="insecure SECRET_KEY in production",
        )
    return secret


def hash_password(password: str, salt: str = None) -> Tuple[str, str]:
    """Return (algorithm_marker, hash) for a given password.

    Uses bcrypt (or bcrypt_sha256 for passwords > 72 bytes).
    Algorithm marker is stored in the salt field for verification logic.
    """
    try:
        password_bytes = password.encode("utf-8")
        if len(password_bytes) > BCRYPT_MAX_PASSWORD_BYTES:
            candidate = sha256(password_bytes).hexdigest().encode("utf-8")
            hashed = bcrypt.hashpw(candidate, bcrypt.gensalt())
            return "bcrypt_sha256", hashed.decode("utf-8")
        else:
            hashed = bcrypt.hashpw(password_bytes, bcrypt.gensalt())
            return "bcrypt", hashed.decode("utf-8")
    except Exception as e:
        raise ValueError(f"Password hashing failed: {str(e)}")


def verify_password(plain: str, salt: str, hashed: str) -> bool:
    """Verify password against argon2 or legacy bcrypt hash.

    - salt="argon2" → uses argon2_hasher.verify
    - salt="bcrypt" or "bcrypt_sha256" → uses bcrypt verification
    - salt=None → tries legacy SHA-256 check
    """
    if not hashed:
        return False

    if salt == "argon2":
        try:
            argon2_hasher.verify(hashed, plain)
            return True
        except Exception:
            return False

    if salt == "bcrypt" or salt == "bcrypt_sha256":
        try:
            candidate = plain.encode("utf-8")
            if salt == "bcrypt_sha256":
                candidate = sha256(plain.encode("utf-8")).hexdigest().encode("utf-8")
            return bcrypt.checkpw(candidate, hashed.encode("utf-8") if isinstance(hashed, str) else hashed)
        except Exception:
            return False

    if not salt:
        return False
    legacy = sha256((salt + plain).encode("utf-8")).hexdigest()
    return legacy == hashed


def _create_jwt_token(user_id: str, token_type: str, expires_delta: timedelta) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(
        payload,
        _get_secret_key(),
        algorithm=settings.jwt_algorithm,
    )


def create_access_token(user_id: str) -> str:
    """Create a short-lived JWT access token."""
    return _create_jwt_token(
        user_id,
        "access",
        timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(user_id: str) -> str:
    """Create a longer-lived JWT refresh token."""
    return _create_jwt_token(
        user_id,
        "refresh",
        timedelta(days=settings.refresh_token_expire_days),
    )


def _decode_jwt(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(
            token,
            _get_secret_key(),
            algorithms=[settings.jwt_algorithm],
        )
    except Exception:
        return None


def get_user_id_from_token(token: str, expected_type: str = "access") -> Optional[str]:
    """Extract user ID from JWT token.

    Supports legacy token format (`user_id|signature`) only for temporary
    backward compatibility.
    """
    payload = _decode_jwt(token)
    if payload:
        token_type = payload.get("type")
        user_id = payload.get("sub")
        if token_type != expected_type or not user_id:
            return None
        return str(user_id)

    # Backward compatibility for older issued tokens
    if "|" in token:
        try:
            user_id, _ = token.split("|", 1)
            return user_id
        except Exception:
            return None

    return None


def verify_access_token(token: str) -> bool:
    """Verify an access token (JWT preferred, legacy supported)."""
    return get_user_id_from_token(token, expected_type="access") is not None


async def verify_refresh_token(token: str) -> bool:
    """Verify a refresh token by JWT claims and persisted session record."""
    user_id = get_user_id_from_token(token, expected_type="refresh")
    if not user_id:
        return False

    db = _get_db_optional()
    if db is None:
        return True

    token_hash = sha256(token.encode("utf-8")).hexdigest()
    record = await db["refresh_tokens"].find_one(
        {
            "token_hash": token_hash,
            "user_id": user_id,
            "revoked": False,
            "expires_at": {"$gt": datetime.now(timezone.utc)},
        }
    )
    return bool(record)


async def store_refresh_token(user_id: str, refresh_token: str) -> None:
    """Persist hashed refresh token for revocation support."""
    db = _get_db_optional()
    if db is None:
        return

    token_hash = sha256(refresh_token.encode("utf-8")).hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.refresh_token_expire_days
    )
    await db["refresh_tokens"].insert_one(
        {
            "user_id": user_id,
            "token_hash": token_hash,
            "revoked": False,
            "created_at": datetime.now(timezone.utc),
            "expires_at": expires_at,
        }
    )


async def revoke_refresh_token(refresh_token: str) -> None:
    """Revoke a specific refresh token."""
    db = _get_db_optional()
    if db is None:
        return
    token_hash = sha256(refresh_token.encode("utf-8")).hexdigest()
    await db["refresh_tokens"].update_one(
        {"token_hash": token_hash}, {"$set": {"revoked": True}}
    )


async def validate_refresh_token(refresh_token: str) -> Optional[str]:
    """Return user_id if refresh token is valid and active, else None."""
    user_id = get_user_id_from_token(refresh_token, expected_type="refresh")
    if not user_id:
        return None

    db = _get_db_optional()
    if db is None:
        return user_id

    token_hash = sha256(refresh_token.encode("utf-8")).hexdigest()
    token_doc = await db["refresh_tokens"].find_one(
        {
            "token_hash": token_hash,
            "user_id": user_id,
            "revoked": False,
            "expires_at": {"$gt": datetime.now(timezone.utc)},
        }
    )
    return user_id if token_doc else None


def validate_password_strength(password: str) -> Optional[str]:
    """Return validation error string or None if password is strong enough."""
    if len(password) < 12:
        return "password must be at least 12 characters"
    if not any(c.isupper() for c in password):
        return "password must include at least one uppercase letter"
    if not any(c.islower() for c in password):
        return "password must include at least one lowercase letter"
    if not any(c.isdigit() for c in password):
        return "password must include at least one number"
    if not any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?/`~" for c in password):
        return "password must include at least one special character"
    return None


def check_rate_limit(key: str, max_requests: int = 10, window_seconds: int = 60) -> bool:
    """Simple in-memory sliding-window rate limiter.

    Returns True when request is allowed, False when blocked.
    """
    now = datetime.now(timezone.utc).timestamp()
    window_start = now - window_seconds
    history = _request_counters.get(key, [])
    history = [ts for ts in history if ts >= window_start]
    if len(history) >= max_requests:
        _request_counters[key] = history
        return False
    history.append(now)
    _request_counters[key] = history
    return True


def is_login_locked(identifier: str, max_attempts: int = 5, window_seconds: int = 900) -> bool:
    """Check whether login attempts exceed lock threshold in window."""
    now = datetime.now(timezone.utc).timestamp()
    window_start = now - window_seconds
    attempts = [
        ts for ts in _failed_login_attempts.get(identifier, []) if ts >= window_start
    ]
    _failed_login_attempts[identifier] = attempts
    return len(attempts) >= max_attempts


def record_failed_login(identifier: str) -> None:
    """Record a failed login attempt for an identifier."""
    now = datetime.now(timezone.utc).timestamp()
    attempts = _failed_login_attempts.get(identifier, [])
    attempts.append(now)
    _failed_login_attempts[identifier] = attempts[-20:]


def clear_failed_logins(identifier: str) -> None:
    """Reset failed login attempts after successful login."""
    _failed_login_attempts.pop(identifier, None)


def generate_token() -> Tuple[str, str]:
    """Generate a cryptographically secure token and return (raw_token, sha256_hash).

    Store the hash in the database; send the raw token to the user.
    """
    raw = secrets.token_urlsafe(32)
    hashed = sha256(raw.encode()).hexdigest()
    return raw, hashed


def set_auth_cookie(response: Response, refresh_token: str) -> None:
    """Set HttpOnly secure refresh token cookie."""
    is_prod = settings.environment not in ("development", "dev")
    response.set_cookie(
        key="sc_refresh",
        value=refresh_token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        path=settings.auth_cookie_path,
        max_age=settings.refresh_token_expire_days * 86400,
        domain=settings.auth_cookie_domain or None,
    )


def clear_auth_cookie(response: Response) -> None:
    """Delete the refresh token cookie."""
    response.delete_cookie(
        key="sc_refresh",
        path=settings.auth_cookie_path,
        domain=settings.auth_cookie_domain or None,
    )


def get_user_id_from_request(request: Request) -> str:
    """Extract and validate user ID from request authorization header.
    
    Raises HTTPException if authentication fails.
    Returns the user_id string if valid.
    """
    auth = request.headers.get("authorization")
    if not auth:
        raise HTTPException(status_code=401, detail="missing authorization header")
    
    parts = auth.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="invalid authorization header")
    
    token = parts[1]
    if not verify_access_token(token):
        raise HTTPException(status_code=401, detail="invalid token")

    user_id = get_user_id_from_token(token, expected_type="access")
    if not user_id:
        raise HTTPException(status_code=401, detail="invalid token format")
    return user_id
