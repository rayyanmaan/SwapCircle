"""Authentication routes with Phase 3 hardening: cookies, email verification, password reset.

Implements:
- HttpOnly secure cookies for refresh tokens (not body)
- Email verification with hard-block until verified (new users)
- Password reset via email with time-limited tokens
- Dedicated SHA-256 verification tokens (not JWT)
- Dev mode email fallback (logs + returns dev_link in response)
"""
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException, status, Request, Response, Cookie
from fastapi.responses import JSONResponse
from models.user_model import UserCreate, UserOut, Login, AuthResponse
from services import user_service, auth_service, swap_service
from services.email_dispatch import send_verification_email, send_password_reset_email
from typing import Dict, Optional
from pydantic import BaseModel

router = APIRouter(prefix="/auth", tags=["Authentication"])


class VerifyEmailRequest(BaseModel):
    token: str


class ResendVerificationRequest(BaseModel):
    email: str


class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetConfirmRequest(BaseModel):
    token: str
    new_password: str


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Optional[UserOut] = None


class RefreshTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


def _user_to_out(user: Dict) -> UserOut:
    """Convert user dict to UserOut response model."""
    return UserOut(
        id=user["id"],
        email=user["email"],
        username=user["username"],
        full_name=user.get("full_name", ""),
        credits=user.get("credits", 0.0),
        email_verified=user.get("email_verified", False),
        onboarding_complete=user.get("onboarding_complete", False),
        bio=user.get("bio"),
        profile_pic=user.get("profile_pic"),
        instagram_handle=user.get("instagram_handle"),
        whatsapp_number=user.get("whatsapp_number"),
        facebook_url=user.get("facebook_url"),
        twitter_handle=user.get("twitter_handle"),
        linkedin_url=user.get("linkedin_url"),
        location=user.get("location"),
        university=user.get("university"),
        campus=user.get("campus"),
        campus_lat=user.get("campus_lat"),
        campus_lng=user.get("campus_lng"),
        sizes=user.get("sizes"),
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: UserCreate, response: Response):
    """Register a new user and send verification email."""
    # Prevent duplicate emails
    existing = await user_service.get_user_by_email(payload.email)
    if existing:
        raise HTTPException(status_code=400, detail="email already registered")

    # Prevent duplicate usernames
    existing_username = await user_service.get_user_by_username(payload.username)
    if existing_username:
        raise HTTPException(status_code=400, detail="username already taken")

    # Validate password strength
    password_error = auth_service.validate_password_strength(payload.password)
    if password_error:
        raise HTTPException(status_code=400, detail=password_error)

    # Hash password with argon2
    salt, hashed = auth_service.hash_password(payload.password)

    # Create user with email_verified=False
    try:
        user = await user_service.create_user(
            payload.email,
            payload.username,
            payload.full_name or "",
            salt,
            hashed,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Generate verification token and store hash
    raw_token, token_hash = auth_service.generate_token()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
    await user_service.update_user_auth_fields(
        user["id"],
        {
            "email_verification_hash": token_hash,
            "email_verification_expires_at": expires_at,
        },
    )

    # Send verification email (returns dev_link if dev mode)
    email_result = send_verification_email(user["email"], raw_token)

    # Issue access + refresh tokens and set cookie
    access_token = auth_service.create_access_token(user["id"])
    refresh_token = auth_service.create_refresh_token(user["id"])
    await auth_service.store_refresh_token(user["id"], refresh_token)
    auth_service.set_auth_cookie(response, refresh_token)

    result = {
        "token": access_token,
        "token_type": "bearer",
        "user": _user_to_out(user),
    }
    # Include dev link if available
    if "dev_link" in email_result:
        result["dev_verification_link"] = email_result["dev_link"]

    return result


@router.post("/login")
async def login(payload: Login, request: Request, response: Response):
    """Login with email and password.

    Hard-blocks login if email not verified (403).
    """
    client_host = request.client.host if request.client else "unknown"
    rate_key = f"login:{client_host}"
    email_normalized = payload.email.strip().lower()
    login_id = f"{email_normalized}:{client_host}"

    # Rate limiting
    if not auth_service.check_rate_limit(rate_key, max_requests=20, window_seconds=60):
        raise HTTPException(status_code=429, detail="too many login attempts")

    # Account lockout after failed attempts
    if auth_service.is_login_locked(login_id):
        raise HTTPException(
            status_code=429,
            detail="account temporarily locked due to failed login attempts",
        )

    # Look up user by email
    user = await user_service.get_user_by_email(payload.email)

    if not user:
        auth_service.record_failed_login(login_id)
        raise HTTPException(status_code=401, detail="invalid credentials")

    # Verify password
    if not auth_service.verify_password(
        payload.password, user.get("salt"), user.get("password_hash")
    ):
        auth_service.record_failed_login(login_id)
        raise HTTPException(status_code=401, detail="invalid credentials")

    # Hard-block: if email not verified, return 403
    if not user.get("email_verified", False):
        auth_service.record_failed_login(login_id)
        raise HTTPException(
            status_code=403,
            detail="email not verified",
            headers={
                "X-Auth-Code": "email_not_verified",
                "X-Auth-Email": user["email"],
            },
        )

    auth_service.clear_failed_logins(login_id)

    # Issue tokens and set cookie
    access_token = auth_service.create_access_token(user["id"])
    refresh_token = auth_service.create_refresh_token(user["id"])
    await auth_service.store_refresh_token(user["id"], refresh_token)
    auth_service.set_auth_cookie(response, refresh_token)

    return {
        "token": access_token,
        "token_type": "bearer",
        "user": _user_to_out(user),
    }


@router.get("/me")
async def me(request: Request) -> Dict:
    """Get current authenticated user."""
    user_id = auth_service.get_user_id_from_request(request)
    user = await user_service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="user not found")

    return {
        "id": user["id"],
        "email": user["email"],
        "username": user["username"],
        "full_name": user.get("full_name"),
        "credits": user.get("credits", 0.0),
        "email_verified": user.get("email_verified", False),
        "onboarding_complete": user.get("onboarding_complete", False),
        "bio": user.get("bio"),
        "profile_pic": user.get("profile_pic"),
        "location": user.get("location"),
        "university": user.get("university"),
        "campus": user.get("campus"),
        "campus_lat": user.get("campus_lat"),
        "campus_lng": user.get("campus_lng"),
        "instagram_handle": user.get("instagram_handle"),
        "whatsapp_number": user.get("whatsapp_number"),
        "facebook_url": user.get("facebook_url"),
        "twitter_handle": user.get("twitter_handle"),
        "linkedin_url": user.get("linkedin_url"),
        "sizes": user.get("sizes"),
        # Credit hold: credits taken for pending/approved requests, not yet paid out
        "held_credits": await swap_service.get_held_credits(user["id"]),
    }


@router.post("/refresh")
async def refresh(sc_refresh: Optional[str] = Cookie(None)):
    """Refresh access token using HttpOnly cookie.

    Reads sc_refresh from cookie, validates, revokes old, issues new pair.
    Returns new access token only (no refresh token in body).
    """
    if not sc_refresh:
        raise HTTPException(status_code=401, detail="refresh token missing")

    # Validate refresh token
    user_id = await auth_service.validate_refresh_token(sc_refresh)
    if not user_id:
        raise HTTPException(status_code=401, detail="invalid refresh token")

    # Revoke old token (rotation)
    await auth_service.revoke_refresh_token(sc_refresh)

    # Issue new access + refresh pair
    new_access_token = auth_service.create_access_token(user_id)
    new_refresh_token = auth_service.create_refresh_token(user_id)
    await auth_service.store_refresh_token(user_id, new_refresh_token)

    # Create response with JSON content
    response = JSONResponse(
        content={
            "access_token": new_access_token,
            "token_type": "bearer",
        }
    )
    auth_service.set_auth_cookie(response, new_refresh_token)

    return response


@router.post("/logout")
async def logout(response: Response, sc_refresh: Optional[str] = Cookie(None)):
    """Logout by revoking refresh token and clearing cookie."""
    if sc_refresh:
        await auth_service.revoke_refresh_token(sc_refresh)

    auth_service.clear_auth_cookie(response)
    return {"ok": True}


@router.post("/verify/{token}")
async def verify_email(token: str):
    """Verify email using token from email link.

    Marks user's email as verified and clears the verification fields.
    """
    from hashlib import sha256

    # Hash the token to look up
    token_hash = sha256(token.encode()).hexdigest()
    now = datetime.now(timezone.utc)

    # Find user with matching verification hash and non-expired timestamp
    db = user_service._get_db_optional()
    if db is None:
        raise HTTPException(status_code=500, detail="database unavailable")

    users = db["users"]
    user = await users.find_one(
        {
            "email_verification_hash": token_hash,
            "email_verification_expires_at": {"$gt": now},
        }
    )
    if not user:
        raise HTTPException(status_code=400, detail="invalid or expired token")

    # Mark email as verified and clear verification fields
    await user_service.update_user_auth_fields(
        str(user["_id"]),
        {
            "email_verified": True,
            "email_verification_hash": None,
            "email_verification_expires_at": None,
        },
    )
    return {"message": "email verified"}


@router.post("/verify-email/resend")
async def resend_verification(payload: ResendVerificationRequest):
    """Resend verification email. Always 200 (no user enumeration)."""
    user = await user_service.get_user_by_email(payload.email)

    # Always return 200 to avoid enumeration
    if not user or user.get("email_verified", False):
        return {"ok": True}

    # Generate new token
    raw_token, token_hash = auth_service.generate_token()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
    await user_service.update_user_auth_fields(
        user["id"],
        {
            "email_verification_hash": token_hash,
            "email_verification_expires_at": expires_at,
        },
    )

    # Send email
    email_result = send_verification_email(user["email"], raw_token)

    result = {"ok": True}
    if "dev_link" in email_result:
        result["dev_verification_link"] = email_result["dev_link"]

    return result


@router.post("/password-reset/request")
async def request_password_reset(payload: PasswordResetRequest):
    """Request password reset. Always 200 (no user enumeration)."""
    user = await user_service.get_user_by_email(payload.email)

    # Always return 200 to avoid enumeration
    if not user:
        return {"ok": True}

    # Generate reset token with 1-hour TTL
    raw_token, token_hash = auth_service.generate_token()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    await user_service.update_user_auth_fields(
        user["id"],
        {
            "password_reset_hash": token_hash,
            "password_reset_expires_at": expires_at,
        },
    )

    # Send email
    email_result = send_password_reset_email(user["email"], raw_token)

    result = {"ok": True}
    if "dev_link" in email_result:
        result["dev_reset_link"] = email_result["dev_link"]

    return result


@router.post("/password-reset/confirm")
async def confirm_password_reset(payload: PasswordResetConfirmRequest):
    """Confirm password reset with token and new password."""
    from hashlib import sha256

    # Validate new password strength
    password_error = auth_service.validate_password_strength(payload.new_password)
    if password_error:
        raise HTTPException(status_code=400, detail=password_error)

    # Hash the token to look up
    token_hash = sha256(payload.token.encode()).hexdigest()
    now = datetime.now(timezone.utc)

    # Find user with matching reset hash and non-expired timestamp
    db = user_service._get_db_optional()
    if db is None:
        raise HTTPException(status_code=500, detail="database unavailable")

    users = db["users"]
    user = await users.find_one(
        {
            "password_reset_hash": token_hash,
            "password_reset_expires_at": {"$gt": now},
        }
    )
    if not user:
        raise HTTPException(status_code=400, detail="invalid or expired token")

    # Hash new password
    salt, hashed = auth_service.hash_password(payload.new_password)

    # Update password and clear reset fields
    # Also revoke all refresh tokens for security
    await user_service.update_user_auth_fields(
        str(user["_id"]),
        {
            "password_hash": hashed,
            "salt": salt,
            "password_reset_hash": None,
            "password_reset_expires_at": None,
        },
    )

    # Revoke all refresh tokens for this user
    refresh_tokens = db["refresh_tokens"]
    await refresh_tokens.update_many(
        {"user_id": str(user["_id"])}, {"$set": {"revoked": True}}
    )

    return {"ok": True}
