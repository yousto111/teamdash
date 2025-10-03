# import bcrypt, jwt
# from datetime import datetime, timedelta
# from app.core.config import settings

# def hash_password(pw:str)->bytes:
#     return bcrypt.hashpw(pw.encode(), bcrypt.gensalt())

# def verify_password(pw:str, hashed:bytes)->bool:
#     try:
#         return bcrypt.checkpw(pw.encode(), hashed)
#     except: return False

# def create_access_token(sub:str, role:str):
#     payload = {
#         "sub": sub, "role": role,
#         "exp": datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MIN),
#         "iat": datetime.utcnow()
#     }
#     return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")

# def create_refresh_token(sub:str):
#     payload = {
#         "sub": sub,
#         "exp": datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
#         "iat": datetime.utcnow()
#     }
#     return jwt.encode(payload, settings.JWT_REFRESH_SECRET, algorithm="HS256")

# def decode_access(token:str):
#     return jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])

# def decode_refresh(token:str):
#     return jwt.decode(token, settings.JWT_REFRESH_SECRET, algorithms=["HS256"])

# app/core/security.py
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt

from app.core.config import settings  # must have JWT_SECRET and ACCESS_TOKEN_EXPIRE_MIN

ALGO = "HS256"

def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False

def create_access_token(*, sub: str, role: str = "member", expires_minutes: int | None = None) -> str:
    exp_min = int(expires_minutes or (getattr(settings, "ACCESS_TOKEN_EXPIRE_MIN", 30) or 30))
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "role": role,
        "exp": now + timedelta(minutes=exp_min),
        "iat": now,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=ALGO)