"""
Repository layer for User, RefreshSession, and AuditLog database operations.
All queries use SQLAlchemy parameterized statements.
"""

from datetime import datetime
from typing import Optional
from sqlalchemy.orm import Session, joinedload

from ..models.orm import AuditLog, RefreshSession, User


class AuthRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_user_by_email(self, email: str) -> Optional[User]:
        return (
            self.db.query(User)
            .options(joinedload(User.role))
            .filter(User.email == email.lower().strip())
            .first()
        )

    def get_user_by_id(self, user_id: int) -> Optional[User]:
        return (
            self.db.query(User)
            .options(joinedload(User.role))
            .filter(User.id == user_id)
            .first()
        )

    def create_refresh_session(
        self,
        session_id: str,
        user_id: int,
        token_hash: str,
        expires_at: datetime,
        ip_address: Optional[str],
        user_agent: Optional[str],
    ) -> RefreshSession:
        sess = RefreshSession(
            id=session_id,
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.db.add(sess)
        self.db.commit()
        return sess

    def get_refresh_session_by_hash(self, token_hash: str) -> Optional[RefreshSession]:
        return (
            self.db.query(RefreshSession)
            .filter(RefreshSession.token_hash == token_hash)
            .first()
        )

    def revoke_session(self, sess: RefreshSession, replaced_by: Optional[str] = None) -> None:
        sess.revoked = True
        if replaced_by:
            sess.replaced_by_session_id = replaced_by
        self.db.commit()

    def revoke_all_user_sessions(self, user_id: int) -> None:
        (
            self.db.query(RefreshSession)
            .filter(RefreshSession.user_id == user_id, RefreshSession.revoked.is_(False))
            .update({"revoked": True})
        )
        self.db.commit()

    def record_audit_log(
        self,
        event_type: str,
        status: str,
        user_id: Optional[int] = None,
        ip_address: Optional[str] = None,
        details: Optional[str] = None,
    ) -> None:
        self.db.add(
            AuditLog(
                user_id=user_id,
                event_type=event_type,
                status=status,
                ip_address=ip_address,
                details=details,
            )
        )
        self.db.commit()
