"""
Authentication service implementing Argon2 login, JWT access tokens,
refresh token rotation with reuse detection, logout revocation, and audit logs.
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple

import jwt
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..core.logging_config import setup_logging
from ..core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_csrf_token,
    hash_token,
    verify_password,
)
from ..middleware.rate_limit import login_rate_limiter
from ..models.orm import User
from ..repositories.auth_repository import AuthRepository

logger = setup_logging()


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AuthRepository(db)

    def authenticate(
        self,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Tuple[User, str, str, str]:
        normalized_email = email.lower().strip()
        rate_key = f"{ip_address or 'unknown'}:{normalized_email}"
        login_rate_limiter.check(rate_key)

        user = self.repo.get_user_by_email(normalized_email)
        if not user or not verify_password(password, user.password_hash):
            login_rate_limiter.record_failure(rate_key)
            self.repo.record_audit_log(
                event_type="auth.login",
                status="failed",
                user_id=user.id if user else None,
                ip_address=ip_address,
                details="Invalid email or password",
            )
            logger.warning("Failed login attempt recorded.")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if not user.is_active:
            self.repo.record_audit_log(
                event_type="auth.login",
                status="blocked",
                user_id=user.id,
                ip_address=ip_address,
                details="Inactive account",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive.",
            )

        login_rate_limiter.reset(rate_key)
        session_id = str(uuid.uuid4())
        access_token = create_access_token(user.id, user.email, user.role.name)
        refresh_token, expires_at = create_refresh_token(user.id, session_id)
        csrf_token = generate_csrf_token()

        self.repo.create_refresh_session(
            session_id=session_id,
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.repo.record_audit_log(
            event_type="auth.login",
            status="success",
            user_id=user.id,
            ip_address=ip_address,
            details=f"Role={user.role.name}",
        )
        return user, access_token, refresh_token, csrf_token

    def rotate_refresh_token(
        self,
        raw_refresh_token: Optional[str],
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Tuple[User, str, str, str]:
        if not raw_refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token missing.",
            )

        try:
            payload = decode_token(raw_refresh_token)
        except jwt.ExpiredSignatureError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired.")
        except jwt.InvalidTokenError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

        if payload.get("type") != "refresh":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type.")

        token_digest = hash_token(raw_refresh_token)
        session_row = self.repo.get_refresh_session_by_hash(token_digest)
        if not session_row:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session not found.")

        if session_row.revoked:
            # Refresh token reuse detected — revoke all active sessions for this user
            self.repo.revoke_all_user_sessions(session_row.user_id)
            self.repo.record_audit_log(
                event_type="auth.refresh_reuse",
                status="revoked_all",
                user_id=session_row.user_id,
                ip_address=ip_address,
                details="Revoked refresh token reused; all sessions invalidated.",
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has been revoked. Please log in again.",
            )

        exp = session_row.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= datetime.now(timezone.utc):
            self.repo.revoke_session(session_row)
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session expired.")

        user = self.repo.get_user_by_id(session_row.user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or missing.")

        new_session_id = str(uuid.uuid4())
        new_access_token = create_access_token(user.id, user.email, user.role.name)
        new_refresh_token, new_expires_at = create_refresh_token(user.id, new_session_id)
        new_csrf_token = generate_csrf_token()

        self.repo.revoke_session(session_row, replaced_by=new_session_id)
        self.repo.create_refresh_session(
            session_id=new_session_id,
            user_id=user.id,
            token_hash=hash_token(new_refresh_token),
            expires_at=new_expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.repo.record_audit_log(
            event_type="auth.refresh",
            status="success",
            user_id=user.id,
            ip_address=ip_address,
            details="Rotated refresh session",
        )
        return user, new_access_token, new_refresh_token, new_csrf_token

    def logout(self, raw_refresh_token: Optional[str], ip_address: Optional[str] = None) -> None:
        if not raw_refresh_token:
            return
        session_row = self.repo.get_refresh_session_by_hash(hash_token(raw_refresh_token))
        if session_row and not session_row.revoked:
            self.repo.revoke_session(session_row)
            self.repo.record_audit_log(
                event_type="auth.logout",
                status="success",
                user_id=session_row.user_id,
                ip_address=ip_address,
                details="Refresh session revoked on logout",
            )
