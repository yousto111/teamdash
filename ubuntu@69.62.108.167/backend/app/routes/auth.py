# # from fastapi import APIRouter, Body, HTTPException
# # from pydantic import BaseModel, EmailStr
# # from app.db.mongo import db
# # from app.core.security import hash_password, verify_password, create_access_token, create_refresh_token, decode_refresh
# # from app.models.user import user_doc

# # router = APIRouter(prefix="/api/auth", tags=["auth"])

# # class SignupIn(BaseModel):
# #     email: EmailStr
# #     name: str
# #     password: str
# #     invite_code: str | None = None

# # @router.post("/signup")
# # async def signup(payload: SignupIn):
# #     exists = await db["users"].find_one({"email": payload.email.lower()})
# #     if exists: raise HTTPException(409, "Email exists")
# #     # first user becomes owner
# #     count = await db["users"].count_documents({})
# #     role = "owner" if count == 0 else "member"
# #     doc = user_doc(payload.email, payload.name, role)
# #     doc["password_hash"] = hash_password(payload.password)
# #     await db["users"].insert_one(doc)
# #     return {"ok": True}

# # class LoginIn(BaseModel):
# #     email: EmailStr
# #     password: str

# # @router.post("/login")
# # async def login(payload: LoginIn):
# #     u = await db["users"].find_one({"email": payload.email.lower(), "active": True})
# #     if not u or not verify_password(payload.password, u["password_hash"]):
# #         raise HTTPException(401, "Invalid credentials")
# #     access = create_access_token(u["email"], u["role"])
# #     refresh = create_refresh_token(u["email"])
# #     return {"access": access, "refresh": refresh, "role": u["role"], "name": u.get("name","")}

# # class RefreshIn(BaseModel):
# #     refresh: str

# # @router.post("/refresh")
# # async def refresh_token(payload: RefreshIn):
# #     data = decode_refresh(payload.refresh)
# #     email = data["sub"]
# #     u = await db["users"].find_one({"email": email, "active": True})
# #     if not u: raise HTTPException(401, "Invalid refresh")
# #     access = create_access_token(email, u["role"])
# #     return {"access": access}

# # app/routes/auth.py
# from fastapi import APIRouter, Depends, HTTPException, Body
# from datetime import timedelta, datetime
# from pydantic import BaseModel, EmailStr
# from app.db.mongo import db
# from app.core.security import create_access_token, verify_password, get_password_hash
# from app.core.deps import get_current_user
# from bson import ObjectId

# router = APIRouter(prefix="/api/auth", tags=["auth"])

# ACCESS_EXPIRE_MIN = 60 * 24  # 24h; adjust as you like

# class LoginIn(BaseModel):
#     email: EmailStr
#     password: str

# class SignupIn(BaseModel):
#     name: str
#     email: EmailStr
#     password: str

# def _user_public(u: dict) -> dict:
#     if not u:
#         return {}
#     u["_id"] = str(u["_id"])
#     return {"_id": u["_id"], "name": u.get("name",""), "email": u.get("email",""), "role": u.get("role","member")}

# @router.post("/login")
# async def login(payload: LoginIn):
#     u = await db["users"].find_one({"email": payload.email.lower()})
#     if not u or not verify_password(payload.password, u.get("password_hash","")):
#         raise HTTPException(status_code=401, detail="Invalid credentials")
#     claims = {"sub": str(u["_id"]), "role": u.get("role","member")}
#     access = create_access_token(claims, expires_minutes=ACCESS_EXPIRE_MIN)
#     return {"access": access, "refresh": "", "user": _user_public(u)}

# @router.post("/signup")
# async def signup(payload: SignupIn):
#     # allow creating first users; you can lock later
#     exists = await db["users"].find_one({"email": payload.email.lower()})
#     if exists:
#         raise HTTPException(400, "Email already in use")
#     doc = {
#         "name": payload.name.strip(),
#         "email": payload.email.lower(),
#         "password_hash": get_password_hash(payload.password),
#         "role": "owner",  # set first user as owner; adjust as needed
#         "created_at": datetime.utcnow(),
#     }
#     res = await db["users"].insert_one(doc)
#     doc["_id"] = res.inserted_id
#     return {"user": _user_public(doc)}

# @router.get("/me")
# async def me(current = Depends(get_current_user)):
#     # get_current_user should fetch from DB and attach role/email
#     return _user_public(current)
# app/routes/auth.py
from fastapi import APIRouter, Body, HTTPException, Depends
from pydantic import BaseModel, EmailStr
from datetime import datetime, timedelta
from bson import ObjectId
import random, string, asyncio

from app.db.mongo import db
from app.core.config import settings
from app.core.security import hash_password, verify_password, create_access_token  # your existing helpers
from app.core.deps import get_current_user
from app.core.mailer import mailer

router = APIRouter(prefix="/api/auth", tags=["auth"])

# ---------- helpers ----------
def _oid(v): return v if isinstance(v, ObjectId) else ObjectId(v)

def _code(n=6) -> str:
    return "".join(random.choices(string.digits, k=n))  # "123456"

async def _send_verification_email(to_email: str, code: str):
    subj = "Your Lets Consulting verification code"
    html = f"""
    <div style="font-family:Inter,Arial,sans-serif;font-size:16px;color:#111">
      <p>Hi,</p>
      <p>Your verification code is:</p>
      <p style="font-size:28px;letter-spacing:6px;font-weight:700">{code}</p>
      <p>This code expires in 15 minutes.</p>
      <hr/>
      <p style="font-size:12px;color:#666">Lets Consulting</p>
    </div>
    """
    await mailer.send(to_email, subj, html)

# ---------- models ----------
class SignupIn(BaseModel):
    name: str
    email: EmailStr
    password: str

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class VerifyIn(BaseModel):
    email: EmailStr
    code: str

class ResendIn(BaseModel):
    email: EmailStr

# ---------- routes ----------
@router.post("/signup")
async def signup(body: SignupIn):
    email = body.email.lower().strip()

    existing = await db["users"].find_one({"email": email})
    if existing:
        raise HTTPException(409, "Email already registered")

    user = {
        "name": body.name.strip(),
        "email": email,
        "password": hash_password(body.password),
        "role": "owner" if (await db["users"].count_documents({}) == 0) else "member",
        "created_at": datetime.utcnow(),
        # verification fields
        "is_verified": False,
        "verify_code": _code(),
        "verify_expires": datetime.utcnow() + timedelta(minutes=15),
        "verify_last_sent": datetime.utcnow(),
    }
    res = await db["users"].insert_one(user)

    # fire and forget
    asyncio.create_task(_send_verification_email(email, user["verify_code"]))

    return {"ok": True, "needs_verification": True, "user_id": str(res.inserted_id), "email": email}

@router.post("/verify")
async def verify_code(body: VerifyIn):
    email = body.email.lower().strip()
    u = await db["users"].find_one({"email": email})
    if not u:
        raise HTTPException(404, "User not found")

    if u.get("is_verified"):
        return {"ok": True, "already_verified": True}

    if not u.get("verify_code") or not u.get("verify_expires"):
        raise HTTPException(400, "No active verification code")

    if datetime.utcnow() > u["verify_expires"]:
        raise HTTPException(400, "Verification code expired")

    if body.code.strip() != str(u["verify_code"]):
        raise HTTPException(400, "Invalid code")

    await db["users"].update_one({"_id": u["_id"]}, {
        "$set": {"is_verified": True},
        "$unset": {"verify_code": "", "verify_expires": "", "verify_last_sent": ""}
    })
    return {"ok": True}

@router.post("/resend-code")
async def resend_code(body: ResendIn):
    email = body.email.lower().strip()
    u = await db["users"].find_one({"email": email})
    if not u:
        raise HTTPException(404, "User not found")

    if u.get("is_verified"):
        return {"ok": True, "already_verified": True}

    last = u.get("verify_last_sent")
    if last and (datetime.utcnow() - last).total_seconds() < 60:  # 1 min cooldown
        raise HTTPException(429, "Please wait a minute before requesting another code")

    code = _code()
    await db["users"].update_one({"_id": u["_id"]}, {
        "$set": {"verify_code": code, "verify_expires": datetime.utcnow() + timedelta(minutes=15), "verify_last_sent": datetime.utcnow()}
    })
    asyncio.create_task(_send_verification_email(email, code))
    return {"ok": True}

@router.post("/login")
async def login(body: LoginIn):
    email = body.email.lower().strip()
    u = await db["users"].find_one({"email": email})
    if not u or not verify_password(body.password, u["password"]):
        raise HTTPException(401, "Invalid credentials")

    if not u.get("is_verified"):
        # don’t log in, tell client to verify
        raise HTTPException(403, "Email not verified")

    # issue token the way your app already does
    sub = str(u["_id"])  # use ObjectId in sub so SSE works well
    access = create_access_token(sub=sub, role=u.get("role","member"))
    return {"access": access, "user": {"_id": str(u["_id"]), "email": u["email"], "name": u.get("name",""), "role": u.get("role","member")}}

@router.get("/me")
async def me(user = Depends(get_current_user)):
    return {"_id": str(user["_id"]), "email": user["email"], "name": user.get("name",""), "role": user.get("role","member")}