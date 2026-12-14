# -*- coding: utf-8 -*-
"""Băm mật khẩu (PBKDF2, thư viện chuẩn) và token đăng nhập (JWT)."""
import hashlib, hmac, os, time
import jwt
from .config import JWT_SECRET, JWT_HOURS

def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2${salt.hex()}${dk.hex()}"

def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not stored.startswith("pbkdf2$"):
        return False
    _, salt_hex, dk_hex = stored.split("$")
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 200_000)
    return hmac.compare_digest(dk.hex(), dk_hex)

def create_token(user_id: str) -> str:
    """Token CHỈ chứa user_id. Vai trò luôn được tra lại trong CSDL ở mỗi yêu cầu."""
    now = int(time.time())
    return jwt.encode({"sub": user_id, "iat": now, "exp": now + JWT_HOURS * 3600}, JWT_SECRET, algorithm="HS256")

def decode_token(token: str) -> str | None:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"]).get("sub")
    except jwt.PyJWTError:
        return None
