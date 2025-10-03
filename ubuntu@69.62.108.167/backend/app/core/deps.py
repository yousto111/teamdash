# from fastapi import Depends, HTTPException, Header
# from app.db.mongo import db
# from app.core.security import decode_access

# async def get_current_user(authorization: str = Header(...)):
#     try:
#         scheme, token = authorization.split()
#         if scheme.lower() != "bearer": raise ValueError
#         data = decode_access(token)
#         email = data["sub"]
#         user = await db["users"].find_one({"email": email, "active": True})
#         if not user: raise ValueError
#         return user
#     except:
#         raise HTTPException(status_code=401, detail="Invalid or expired token")

# def require_role(*roles):
#     async def _checker(user=Depends(get_current_user)):
#         if user.get("role") not in roles:
#             raise HTTPException(status_code=403, detail="Forbidden")
#         return user
#     return _checker

# app/core/deps.py
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import jwt, JWTError
from app.core.config import settings  # holds JWT_SECRET
from app.db.mongo import db
from bson import ObjectId

bearer = HTTPBearer(auto_error=False)

async def get_current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    if not creds or creds.scheme.lower() != "bearer":
        raise HTTPException(401, "Not authenticated")
    token = creds.credentials
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
        uid = payload.get("sub")
        if not uid:
            raise HTTPException(401, "Invalid token")
        u = await db["users"].find_one({"_id": ObjectId(uid)})
        if not u:
            raise HTTPException(401, "User not found")
        return u
    except JWTError:
        raise HTTPException(401, "Invalid token")

def require_role(*roles):
    roles_up = {r.lower() for r in roles}
    async def _inner(user = Depends(get_current_user)):
        role = (user.get("role") or "member").lower()
        if role not in roles_up:
            raise HTTPException(403, "Forbidden")
        return user
    return _inner