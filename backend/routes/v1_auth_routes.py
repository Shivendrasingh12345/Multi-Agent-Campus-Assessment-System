"""
Phase 1 Auth & User Profile API routes (/api/v1/auth/* and /api/v1/users/profile).
"""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..database.session import get_db
from ..middleware.auth_deps import get_current_user, verify_csrf
from ..models.orm import User
from ..schemas.auth import LoginRequest, ProfileUpdateRequest, TokenResponse, UserSummary
from ..services.auth_service import AuthService

router = APIRouter(prefix="/api/v1", tags=["Phase 1 Auth & Profile"])


def _to_user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name if user.role else "student",
        phone=user.phone,
        bio=user.bio,
        is_active=user.is_active,
    )


def _set_auth_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    settings = get_settings()
    max_age = settings.refresh_token_expire_days * 86400
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(key=settings.refresh_cookie_name, path="/api/v1/auth")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


@router.post("/auth/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    service = AuthService(db)
    user, access_token, refresh_token, csrf_token = service.authenticate(
        email=payload.email,
        password=payload.password,
        ip_address=ip,
        user_agent=ua,
    )
    _set_auth_cookies(response, refresh_token, csrf_token)
    return TokenResponse(
        access_token=access_token,
        csrf_token=csrf_token,
        user=_to_user_summary(user),
    )


@router.post("/auth/refresh", response_model=TokenResponse)
def refresh_token(
    request: Request,
    response: Response,
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.refresh_cookie_name)
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    service = AuthService(db)
    user, new_access, new_refresh, new_csrf = service.rotate_refresh_token(
        raw_refresh_token=raw_refresh,
        ip_address=ip,
        user_agent=ua,
    )
    _set_auth_cookies(response, new_refresh, new_csrf)
    return TokenResponse(
        access_token=new_access,
        csrf_token=new_csrf,
        user=_to_user_summary(user),
    )


@router.post("/auth/logout")
def logout(
    request: Request,
    response: Response,
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.refresh_cookie_name)
    ip = request.client.host if request.client else None
    AuthService(db).logout(raw_refresh_token=raw_refresh, ip_address=ip)
    _clear_auth_cookies(response)
    return {"status": "logged_out"}


@router.get("/auth/me", response_model=UserSummary)
def get_me(current_user: User = Depends(get_current_user)):
    return _to_user_summary(current_user)


@router.get("/users/profile", response_model=UserSummary)
def get_profile(current_user: User = Depends(get_current_user)):
    return _to_user_summary(current_user)


@router.patch("/users/profile", response_model=UserSummary)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Only permitted profile fields may be updated; role_id and is_active are never modifiable here.
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone.strip()
    if payload.bio is not None:
        current_user.bio = payload.bio.strip()
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return _to_user_summary(current_user)
