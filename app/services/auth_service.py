import base64
import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from app.services.database import get_connection

ALGORITHM = "HS256"
_DEV_FALLBACK_SECRET = secrets.token_urlsafe(32)
security = HTTPBearer(auto_error=False)


class AuthUser(BaseModel):
    id: str
    email: str
    full_name: str = ""
    created_at: str


def get_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if secret:
        return secret
    return _DEV_FALLBACK_SECRET


def get_jwt_expire_minutes() -> int:
    raw = os.getenv("JWT_EXPIRE_MINUTES", "1440").strip()
    try:
        minutes = int(raw)
        return max(1, minutes)
    except ValueError:
        return 1440


def _prepare_password_bytes(password: str) -> bytes:
    digest = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.b64encode(digest)


def hash_password(password: str) -> str:
    hashed = bcrypt.hashpw(_prepare_password_bytes(password), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_prepare_password_bytes(password), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user: AuthUser, expires_delta: Optional[timedelta] = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=get_jwt_expire_minutes()))
    payload = {
        "sub": user.id,
        "email": user.email,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=ALGORITHM)


def get_user_by_email(email: str) -> Optional[dict]:
    normalized = email.strip().lower()
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, email, full_name, password_hash, created_at FROM users WHERE email = ?",
            (normalized,),
        )
        row = cursor.fetchone()
    finally:
        conn.close()

    if not row:
        return None
    return {
        "id": row[0],
        "email": row[1],
        "full_name": row[2] or "",
        "password_hash": row[3],
        "created_at": row[4],
    }


def get_user_by_id(user_id: str) -> Optional[AuthUser]:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, email, full_name, created_at FROM users WHERE id = ?",
            (user_id,),
        )
        row = cursor.fetchone()
    finally:
        conn.close()

    if not row:
        return None
    return AuthUser(
        id=row[0],
        email=row[1],
        full_name=row[2] or "",
        created_at=row[3],
    )


def register_user(email: str, password: str, full_name: str = "") -> AuthUser:
    normalized_email = email.strip().lower()
    if get_user_by_email(normalized_email):
        raise ValueError("An account with this email already exists.")

    user_id = f"usr_{uuid.uuid4().hex[:16]}"
    created_at = datetime.now(timezone.utc).isoformat()
    password_hash = hash_password(password)
    clean_name = full_name.strip()

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO users (id, email, full_name, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, normalized_email, clean_name, password_hash, created_at),
        )
        conn.commit()
    finally:
        conn.close()

    return AuthUser(
        id=user_id,
        email=normalized_email,
        full_name=clean_name,
        created_at=created_at,
    )


def authenticate_user(email: str, password: str) -> Optional[AuthUser]:
    record = get_user_by_email(email)
    if not record:
        return None
    if not verify_password(password, record["password_hash"]):
        return None
    return AuthUser(
        id=record["id"],
        email=record["email"],
        full_name=record["full_name"],
        created_at=record["created_at"],
    )


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> AuthUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        payload = jwt.decode(token, get_jwt_secret(), algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not isinstance(user_id, str) or not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def resolve_authorized_user_id(requested_user_id: Optional[str], current_user: AuthUser) -> str:
    """Enforce that any supplied user_id matches the authenticated token identity."""
    if requested_user_id is None or not requested_user_id.strip() or requested_user_id == "me":
        return current_user.id
    if requested_user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access another user's resources.",
        )
    return current_user.id
