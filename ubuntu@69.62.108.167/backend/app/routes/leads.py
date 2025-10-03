from fastapi import APIRouter, Depends, Query, Body, HTTPException
from fastapi.responses import StreamingResponse
from app.db.mongo import db
from app.core.deps import get_current_user, require_role
from app.core.config import settings

from bson import ObjectId
from pydantic import BaseModel
from pymongo import ASCENDING, DESCENDING
from pymongo.collation import Collation

import os, asyncio, re, json, io, csv
import httpx
import jwt
from datetime import datetime

router = APIRouter(prefix="/api/leads", tags=["leads"])

# -----------------------------
# Helpers
# -----------------------------
from app.core.config import settings
GOOGLE_KEY = settings.GOOGLE_PLACES_KEY
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

async def _fetch_json(client, url, params):
    r = await client.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()

async def _scrape_emails(client, url):
    if not url or not str(url).startswith("http"):
        return []
    emails = set()
    for path in ["", "/contact", "/contact-us", "/about", "/about-us"]:
        try:
            r = await client.get(url.rstrip("/") + path, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200 and "text/html" in r.headers.get("content-type", ""):
                for e in EMAIL_RE.findall(r.text):
                    emails.add(e)
        except Exception:
            pass
    return list(emails)

def _jwt_verify(token: str):
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(401, "Invalid token")

def _oid(v):
    return v if isinstance(v, ObjectId) else ObjectId(v)

def _to_str_ids(items):
    for it in items:
        it["_id"] = str(it["_id"])
        if it.get("owner_id"): it["owner_id"] = str(it["owner_id"])
        if it.get("assigned_to"): it["assigned_to"] = str(it["assigned_to"])
    return items

# used to stop active streams
ACTIVE_FLAGS: dict[str, bool] = {}

# -----------------------------
# List / Import
# -----------------------------
@router.get("/", dependencies=[Depends(get_current_user)])
async def list_leads(
    q: str = "",
    keyword: str | None = None,
    status: str | None = None,
    mine: bool = True,
    page: int = 1,
    size: int = 25,
    sort: str = Query("name_asc", description="name_asc|name_desc|created_desc|created_asc"),
    user = Depends(get_current_user),
):
    filt = {}
    if mine:
        filt["owner_id"] = user["_id"]
    if q:
        filt["$or"] = [
            {"name": {"$regex": q, "$options": "i"}},
            {"website": {"$regex": q, "$options": "i"}},
            {"email": {"$regex": q, "$options": "i"}},
        ]
    if status:
        filt["status"] = status
    if keyword:
        filt["keyword"] = {"$regex": f"^{keyword}$", "$options": "i"}

    # Sorting map and case-insensitive alphabetical collation
    sort_map = {
        "name_asc":    [("name", ASCENDING)],
        "name_desc":   [("name", DESCENDING)],
        "created_desc":[("created_at", DESCENDING)],
        "created_asc": [("created_at", ASCENDING)],
    }
    order = sort_map.get(sort, sort_map["name_asc"])
    collation = Collation(locale="en", strength=1)  # case-insensitive A→Z

    cursor = (
        db["leads"]
        .find(filt, collation=collation)
        .sort(order)
        .skip((page - 1) * size)
        .limit(size)
    )
    items = await cursor.to_list(size)
    total = await db["leads"].count_documents(filt)
    return {"items": _to_str_ids(items), "total": total, "page": page, "size": size}

@router.post("/import", dependencies=[Depends(require_role("owner", "admin"))])
async def import_leads(payload: dict = Body(...), user = Depends(get_current_user)):
    rows = payload.get("rows", [])
    if not rows:
        return {"inserted": 0}
    for r in rows:
        r["status"] = r.get("status", "pending")
        r["owner_id"] = user["_id"]
        r["keyword"] = r.get("keyword", "")
        r["created_at"] = datetime.utcnow()
    res = await db["leads"].insert_many(rows)
    return {"inserted": len(res.inserted_ids)}

# -----------------------------
# Patch (status / assignment)
# -----------------------------
class LeadPatch(BaseModel):
    status: str | None = None
    assigned_to: str | None = None  # user id

@router.patch("/{lead_id}", dependencies=[Depends(get_current_user)])
async def patch_lead(lead_id: str, body: LeadPatch, user = Depends(get_current_user)):
    lead = await db["leads"].find_one({"_id": _oid(lead_id), "owner_id": user["_id"]})
    if not lead:
        raise HTTPException(404, "Not found")

    update = {}
    if body.status is not None:
        update["status"] = body.status
    if body.assigned_to is not None:
        update["assigned_to"] = _oid(body.assigned_to) if body.assigned_to else None
    if not update:
        return {"ok": True}
    await db["leads"].update_one({"_id": lead["_id"]}, {"$set": update})
    return {"ok": True}

# -----------------------------
# CSV Export
# -----------------------------
@router.get("/export", dependencies=[Depends(get_current_user)])
async def export_csv(keyword: str | None = None, status: str | None = None, user = Depends(get_current_user)):
    filt = {"owner_id": user["_id"]}
    if keyword: filt["keyword"] = {"$regex": f"^{keyword}$", "$options": "i"}
    if status: filt["status"] = status
    cur = db["leads"].find(filt).sort("created_at", -1)

    async def stream():
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["name","email","phone","website","city","country","status","keyword"])
        yield buf.getvalue(); buf.seek(0); buf.truncate(0)
        async for d in cur:
            w.writerow([
                d.get("name",""),
                d.get("email","") or d.get("email_found",""),
                d.get("phone",""),
                d.get("website",""),
                d.get("city",""),
                d.get("country",""),
                d.get("status",""),
                d.get("keyword",""),
            ])
            yield buf.getvalue(); buf.seek(0); buf.truncate(0)

    return StreamingResponse(stream(), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=leads.csv"})

# -----------------------------
# Daily sender settings
# -----------------------------
@router.get("/settings/sender", dependencies=[Depends(get_current_user)])
async def get_sender_settings(user = Depends(get_current_user)):
    s = await db["user_settings"].find_one({"user_id": user["_id"]}) or {}
    return {
        "daily_email_limit": s.get("daily_email_limit", 10),
        "sent_today": s.get("sent_today", 0),
        "paused": s.get("paused", False),
    }

class SenderPatch(BaseModel):
    daily_email_limit: int | None = None
    paused: bool | None = None
    reset_counter: bool | None = None

@router.patch("/settings/sender", dependencies=[Depends(get_current_user)])
async def patch_sender_settings(body: SenderPatch, user = Depends(get_current_user)):
    s = await db["user_settings"].find_one({"user_id": user["_id"]}) or {"user_id": user["_id"]}
    if body.daily_email_limit is not None: s["daily_email_limit"] = body.daily_email_limit
    if body.paused is not None: s["paused"] = body.paused
    if body.reset_counter: s["sent_today"] = 0
    s["updated_at"] = datetime.utcnow()
    await db["user_settings"].update_one({"user_id": user["_id"]}, {"$set": s}, upsert=True)
    return {"ok": True}

# -----------------------------
# Collector (non-stream)
# -----------------------------
@router.post("/collect", dependencies=[Depends(require_role("owner", "admin"))])
async def collect_from_google(payload: dict = Body(...), user = Depends(get_current_user)):
    """
    payload: { "query": "travel agency", "location": "Marrakech", "limit": 60, "scrape_emails": true }
    """
    if not GOOGLE_KEY:
        raise HTTPException(400, "GOOGLE_PLACES_KEY not configured")

    query = (payload.get("query") or "").strip()
    location = (payload.get("location") or "").strip()
    limit = int(payload.get("limit") or 60)
    scrape = bool(payload.get("scrape_emails", True))
    if not query:
        raise HTTPException(422, "query is required")

    text_query = f"{query} {location}".strip() if location else query
    inserted, seen = 0, set()

    async with httpx.AsyncClient() as client:
        base_ts = "https://maps.googleapis.com/maps/api/place/textsearch/json"
        params = {"query": text_query, "key": GOOGLE_KEY}
        while True:
            data = await _fetch_json(client, base_ts, params)
            for r in data.get("results", []):
                if inserted >= limit: break
                pid = r.get("place_id")
                if not pid or pid in seen: continue
                seen.add(pid)
                d = await _fetch_json(client, "https://maps.googleapis.com/maps/api/place/details/json", {
                    "place_id": pid,
                    "fields": "name,formatted_address,international_phone_number,website,types",
                    "key": GOOGLE_KEY
                })
                res = d.get("result", {})
                name = res.get("name",""); addr = res.get("formatted_address","")
                phone = res.get("international_phone_number","")
                website = res.get("website","")
                emails = await _scrape_emails(client, website) if scrape else []

                doc = {
                    "name": name,
                    "phone": phone,
                    "email": ";".join(emails),
                    "website": website,
                    "city": location,
                    "country": "",
                    "status": "pending",
                    "assigned_to": None,
                    "owner_id": user["_id"],
                    "keyword": query,
                    "last_contacted_at": "",
                    "notes": addr,
                    "created_at": datetime.utcnow()
                }
                await db["leads"].update_one(
                    {"owner_id": user["_id"], "name": name, "website": website},
                    {"$setOnInsert": doc},
                    upsert=True
                )
                inserted += 1
            if inserted >= limit: break
            token = data.get("next_page_token")
            if not token: break
            await asyncio.sleep(2)
            params = {"pagetoken": token, "key": GOOGLE_KEY}
    return {"ok": True, "inserted": inserted, "query": text_query}

# -----------------------------
# Collector (streaming SSE) + Stop
# -----------------------------
@router.get("/collect/stream")
async def collect_stream(
    token: str = Query(..., description="access token as query param"),
    query: str = Query("travel agency"),
    location: str = Query("Marrakech"),
    limit: int = Query(40, ge=1, le=200),
    scrape_emails: bool = Query(True),
):
    if not GOOGLE_KEY:
        raise HTTPException(400, "GOOGLE_PLACES_KEY not configured")

    # Parse JWT (EventSource can't send headers)
    claims = _jwt_verify(token)
    role = (claims.get("role") or "").lower()
    if role not in ("owner", "admin"):
        raise HTTPException(403, "Forbidden")

    # Resolve user from JWT subject: accept ObjectId (preferred) or email fallback
    sub = claims.get("sub")
    user = None
    if sub:
        try:
            user = await db["users"].find_one({"_id": ObjectId(sub)})
        except Exception:
            user = None
        if not user:
            user = await db["users"].find_one({"email": sub})
    if not user:
        raise HTTPException(401, "User not found")

    text_query = f"{query} {location}".strip() if location else query
    base_ts = "https://maps.googleapis.com/maps/api/place/textsearch/json"
    det_url = "https://maps.googleapis.com/maps/api/place/details/json"

    flag_key = f"{str(user['_id'])}:{text_query}:{limit}"
    ACTIVE_FLAGS[flag_key] = True

    async def event_gen():
        inserted, seen = 0, set()
        try:
            async with httpx.AsyncClient() as client:
                params = {"query": text_query, "key": GOOGLE_KEY}
                while True:
                    if not ACTIVE_FLAGS.get(flag_key, False):
                        break
                    data = await _fetch_json(client, base_ts, params)
                    for r in data.get("results", []):
                        if not ACTIVE_FLAGS.get(flag_key, False):
                            break
                        if inserted >= limit:
                            break
                        pid = r.get("place_id")
                        if not pid or pid in seen:
                            continue
                        seen.add(pid)
                        d = await _fetch_json(client, det_url, {
                            "place_id": pid,
                            "fields": "name,formatted_address,international_phone_number,website,types",
                            "key": GOOGLE_KEY
                        })
                        res = d.get("result", {})
                        name = res.get("name","")
                        addr = res.get("formatted_address","")
                        phone = res.get("international_phone_number","")
                        website = res.get("website","")
                        emails = await _scrape_emails(client, website) if scrape_emails else []

                        doc = {
                            "name": name,
                            "phone": phone,
                            "email": ";".join(emails),
                            "website": website,
                            "city": location,
                            "country": "",
                            "status": "pending",
                            "assigned_to": None,
                            "owner_id": user["_id"],
                            "keyword": query,
                            "last_contacted_at": "",
                            "notes": addr,
                            "created_at": datetime.utcnow()
                        }
                        await db["leads"].update_one(
                            {"owner_id": user["_id"], "name": name, "website": website},
                            {"$setOnInsert": doc},
                            upsert=True
                        )
                        inserted += 1
                        yield f"data: {json.dumps({'type':'tick','inserted':inserted,'name':name})}\n\n"

                    if inserted >= limit:
                        break
                    token = data.get("next_page_token")
                    if not token:
                        break
                    await asyncio.sleep(2)
                    params = {"pagetoken": token, "key": GOOGLE_KEY}
        except Exception as e:
            yield f"data: {json.dumps({'type':'error','message':str(e)})}\n\n"
        finally:
            ACTIVE_FLAGS.pop(flag_key, None)
            yield f"data: {json.dumps({'type':'done','inserted':inserted})}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")

@router.post("/collect/stop")
async def stop_collect(body: dict = Body(...)):
    token = body.get("token") or ""
    claims = _jwt_verify(token)
    # stop all streams for this user (by ObjectId if available, else by email)
    sub = claims.get("sub")
    user = None
    if sub:
        try:
            user = await db["users"].find_one({"_id": ObjectId(sub)})
        except Exception:
            user = None
        if not user:
            user = await db["users"].find_one({"email": sub})
    uid = str(user["_id"]) if user else (sub or "")
    for k in list(ACTIVE_FLAGS.keys()):
        if k.startswith(f"{uid}:"):
            ACTIVE_FLAGS[k] = False
    return {"ok": True}