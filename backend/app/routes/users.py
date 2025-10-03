from fastapi import APIRouter, Depends, Body
from app.db.mongo import db
from app.core.deps import require_role

router = APIRouter(prefix="/api/users", tags=["users"])

@router.get("/", dependencies=[Depends(require_role("owner","admin"))])
async def list_users():
    users = await db["users"].find({}, {"password_hash":0}).to_list(1000)
    for u in users: u["_id"] = str(u["_id"])
    return {"items": users}

@router.post("/role", dependencies=[Depends(require_role("owner"))])
async def set_role(payload: dict = Body(...)):
    email = payload.get("email"); role = payload.get("role")
    await db["users"].update_one({"email": email}, {"$set":{"role": role}})
    return {"ok": True}