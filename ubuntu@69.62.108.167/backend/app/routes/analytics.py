# app/routes/analytics.py
from fastapi import APIRouter, Depends
from datetime import datetime, date
from bson import ObjectId
from app.db.mongo import db
from app.core.deps import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

@router.get("/summary")
async def summary(user = Depends(get_current_user)):
    # sent today from user_settings (already maintained by your send code)
    s = await db["user_settings"].find_one({"user_id": user["_id"]}) or {}
    sent_today = int(s.get("sent_today", 0))

    # opens/clicks today from outreach_events
    today = date.today().isoformat()
    opens_today = await db["outreach_events"].count_documents({
        "user_id": user["_id"], "type":"open",
        "created_at": {"$gte": datetime.fromisoformat(today)}
    })
    clicks_today = await db["outreach_events"].count_documents({
        "user_id": user["_id"], "type":"click",
        "created_at": {"$gte": datetime.fromisoformat(today)}
    })

    cursor = db["outreach_events"]\
        .find({"user_id": user["_id"]})\
        .sort("created_at", -1).limit(10)
    events = await cursor.to_list(10)
    for e in events:
        e["_id"] = str(e["_id"])
        if e.get("lead_id"): e["lead_id"] = str(e["lead_id"])
        if e.get("user_id"): e["user_id"] = str(e["user_id"])

    return {
        "sent_today": sent_today,
        "opens_today": opens_today,
        "clicks_today": clicks_today,
        "last_events": events,
    }