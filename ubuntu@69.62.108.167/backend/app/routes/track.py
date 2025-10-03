# app/routes/track.py
from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import Response, RedirectResponse
from bson import ObjectId
from datetime import datetime
from urllib.parse import unquote
from app.db.mongo import db

router = APIRouter(prefix="/api/track", tags=["track"])

# 1x1 transparent GIF
TRANSPARENT_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04"
    b"\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)

async def _inc_counters(token: str, field: str):
    """field: 'open_count' or 'click_count'."""
    log = await db["outreach_logs"].find_one({"token": token})
    if not log:
        return
    await db["outreach_logs"].update_one(
        {"_id": log["_id"]},
        {"$inc": {field: 1},
         "$set": {f"last_{field.split('_')[0]}_at": datetime.utcnow()}}
    )
    # also reflect on the lead doc
    lead_id = log.get("lead_id")
    if lead_id:
        await db["leads"].update_one(
            {"_id": lead_id},
            {"$inc": {field: 1},
             "$set": {f"last_{field.split('_')[0]}_at": datetime.utcnow()}}
        )
    # store raw event (optional but useful for Settings history)
    await db["outreach_events"].insert_one({
        "token": token,
        "lead_id": lead_id,
        "user_id": log.get("user_id"),
        "type": "open" if field == "open_count" else "click",
        "ts": datetime.utcnow()
    })

@router.get("/o/{token}.png")
async def track_open(token: str):
    # increment and return a 1x1 image
    await _inc_counters(token, "open_count")
    return Response(content=TRANSPARENT_GIF, media_type="image/gif")

@router.get("/c/{token}")
async def track_click(token: str, u: str = Query(..., description="original url")):
    await _inc_counters(token, "click_count")
    try:
        url = unquote(u)
    except Exception:
        url = u
    # basic safety: only allow http(s)
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(400, "Invalid redirect URL")
    return RedirectResponse(url)