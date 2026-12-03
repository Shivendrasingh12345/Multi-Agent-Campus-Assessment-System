# Authentication & Security Design — Phase 1

## Controls Implemented
1. **Password Hashing:** Argon2id via `argon2-cffi`. Plaintext passwords are never stored or logged.
2. **JWT Access Tokens:** Short-lived (15 min default) signed HS256 tokens carrying `sub`, `email`, `role`, `type="access"`, `jti`, `iat`, `exp`.
3. **Refresh Token Rotation & Revocation:** Stored in `HttpOnly` cookie (`campus_refresh_token`) with SHA-256 digest persisted in `refresh_sessions`. Every refresh revokes the prior session and issues a new one. Reusing a revoked refresh token invalidates all active sessions for that user and logs `auth.refresh_reuse`.
4. **CSRF Protection:** Double-submit cookie pattern (`campus_csrf_token` cookie matched against `X-CSRF-Token` header) enforced on `/api/v1/auth/refresh` and `/api/v1/auth/logout`.
5. **Login Rate Limiting:** Sliding-window limiter (`LOGIN_RATE_LIMIT_MAX_ATTEMPTS` per `LOGIN_RATE_LIMIT_WINDOW_SECONDS`) returning `HTTP 429`.
6. **Backend RBAC & Ownership:** Enforced via FastAPI dependencies (`require_roles`) and course ownership verification on `POST /api/v1/assessments`.
7. **Privilege Escalation Prevention:** `ProfileUpdateRequest` uses Pydantic `extra="forbid"`, rejecting unauthorized fields such as `role` or `is_active` with `HTTP 422`.
8. **Audit Logging:** All login successes/failures, refresh rotations, reuse detections, and logouts are recorded in `audit_logs`.
