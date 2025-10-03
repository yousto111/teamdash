# app/routes/templates.py
from fastapi import APIRouter, Depends, Body, HTTPException
from bson import ObjectId
from datetime import datetime
from app.db.mongo import db
from app.core.deps import get_current_user

router = APIRouter(prefix="/api/templates", tags=["templates"])

def _oid(v): return v if isinstance(v, ObjectId) else ObjectId(v)

@router.get("", dependencies=[Depends(get_current_user)])
async def list_templates(user=Depends(get_current_user)):
    cur = db["email_templates"].find({"user_id": user["_id"]}).sort("updated_at", -1)
    items = []
    async for t in cur:
        t["_id"] = str(t["_id"]); t["user_id"] = str(t["user_id"])
        items.append(t)
    return {"items": items}

@router.post("", dependencies=[Depends(get_current_user)])
async def create_template(payload: dict = Body(...), user=Depends(get_current_user)):
    name = (payload.get("name") or "").strip() or "Untitled"
    subject = payload.get("subject") or ""
    body_text = payload.get("body_text") or ""
    body_html = payload.get("body_html") or ""
    weight = int(payload.get("weight") or 1)
    active = bool(payload.get("active", True))
    doc = {
        "user_id": user["_id"],
        "name": name,
        "subject": subject,
        "body_text": body_text,
        "body_html": body_html,
        "weight": max(0, weight),
        "active": active,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    res = await db["email_templates"].insert_one(doc)
    doc["_id"] = str(res.inserted_id); doc["user_id"] = str(user["_id"])
    return doc

@router.patch("/{tpl_id}", dependencies=[Depends(get_current_user)])
async def update_template(tpl_id: str, payload: dict = Body(...), user=Depends(get_current_user)):
    t = await db["email_templates"].find_one({"_id": _oid(tpl_id), "user_id": user["_id"]})
    if not t: raise HTTPException(404, "Not found")
    upd = {}
    for k in ("name", "subject", "body_text", "body_html", "active"):
        if k in payload: upd[k] = payload[k]
    if "weight" in payload:
        try: upd["weight"] = max(0, int(payload["weight"]))
        except: pass
    if not upd: return {"ok": True}
    upd["updated_at"] = datetime.utcnow()
    await db["email_templates"].update_one({"_id": t["_id"]}, {"$set": upd})
    return {"ok": True}

@router.delete("/{tpl_id}", dependencies=[Depends(get_current_user)])
async def delete_template(tpl_id: str, user=Depends(get_current_user)):
    await db["email_templates"].delete_one({"_id": _oid(tpl_id), "user_id": user["_id"]})
    return {"ok": True}