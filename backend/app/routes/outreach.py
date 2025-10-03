# app/routes/outreach.py

from fastapi import APIRouter, Depends, Body, HTTPException
from pydantic import BaseModel
from datetime import datetime, date
from bson import ObjectId
from typing import Optional, List
import os, re, uuid, urllib.parse

from app.db.mongo import db
from app.core.deps import get_current_user
from app.core.mailer import mailer
from app.core.config import settings

router = APIRouter(prefix="/api/outreach", tags=["outreach"])

# -----------------------------
# Tracking helpers (pixel + click redirect)
# -----------------------------
PUBLIC_BASE = getattr(settings, "PUBLIC_BASE_URL", None) or os.getenv(
    "PUBLIC_BASE_URL", "http://localhost:8000"
)

_LINK_RE = re.compile(r'href="(https?://[^"]+)"', re.IGNORECASE)
VAR_RE = re.compile(r"{{\s*(\w+)\s*}}")

def _inject_pixel_and_rewrite_links(html: str, token: str) -> str:
    """Rewrite all links to /api/track/c/<token>?u=<url> and append a 1x1 tracking pixel."""
    if not html:
        html = ""

    def _repl(m):
        url = m.group(1)
        tracked = f'{PUBLIC_BASE}/api/track/c/{token}?u={urllib.parse.quote(url, safe="")}'
        return f'href="{tracked}"'

    out = _LINK_RE.sub(_repl, html)

    pixel = (
        f'<img src="{PUBLIC_BASE}/api/track/o/{token}.png" '
        f'width="1" height="1" style="display:none" alt="">'
    )
    lower = out.lower()
    idx = lower.rfind("</body>")
    if idx != -1:
        out = out[:idx] + pixel + out[idx:]
    else:
        out += pixel
    return out

def _text_to_html(s: str) -> str:
    """Convert plain text to basic HTML so the pixel can load."""
    s = (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")
    return (
        "<div style='font-family:system-ui, -apple-system, Segoe UI, Roboto, sans-serif;"
        " font-size:14px; color:#111;'>"
        f"{s}</div>"
    )

def render_template(template: str, ctx: dict) -> str:
    def _repl(m):
        key = m.group(1)
        return str(ctx.get(key, "") or "")
    return VAR_RE.sub(_repl, template or "")

# -----------------------------
# Models
# -----------------------------
class PreviewIn(BaseModel):
    lead_ids: List[str]
    subject: str
    body: str

class SendIn(PreviewIn):
    templateId: Optional[str] = None

# -----------------------------
# Preview
# -----------------------------
@router.post("/preview")
async def preview(body: PreviewIn, user = Depends(get_current_user)):
    ids = [ObjectId(i) for i in body.lead_ids[:500]]
    leads = await db["leads"].find(
        {"_id": {"$in": ids}, "owner_id": user["_id"]}
    ).to_list(len(ids))

    items = []
    for ld in leads:
        ctx = {
            "name": ld.get("name", ""),
            "city": ld.get("city", ""),
            "keyword": ld.get("keyword", ""),
            "website": ld.get("website", ""),
            "email": (ld.get("email") or ld.get("email_found") or ""),
        }
        items.append({
            "lead_id": str(ld["_id"]),
            "to": ctx["email"],
            "subject": render_template(body.subject, ctx),
            "body": render_template(body.body, ctx),
        })

    # return both keys for frontend compatibility
    return {"items": items, "previews": items}

# -----------------------------
# Send (with tracking)
# -----------------------------
@router.post("/send")
async def send(body: SendIn, user = Depends(get_current_user)):
    # daily cap
    s = await db["user_settings"].find_one({"user_id": user["_id"]}) or {}
    daily_cap = int(s.get("daily_email_limit", 10))
    sent_today = int(s.get("sent_today", 0))
    last_reset = s.get("last_reset")
    if not last_reset or date.fromisoformat(str(last_reset)[:10]) != date.today():
        sent_today = 0

    remaining = max(0, daily_cap - sent_today)
    if remaining <= 0:
        raise HTTPException(429, "Daily email limit reached")

    # fetch leads (respect remaining)
    ids = [ObjectId(i) for i in body.lead_ids[:remaining]]
    leads = await db["leads"].find(
        {"_id": {"$in": ids}, "owner_id": user["_id"]}
    ).to_list(len(ids))

    success = 0
    failed = 0

    for ld in leads:
        to = (ld.get("email") or ld.get("email_found") or "").strip()
        if not to:
            failed += 1
            continue

        ctx = {
            "name": ld.get("name", ""),
            "city": ld.get("city", ""),
            "keyword": ld.get("keyword", ""),
            "website": ld.get("website", ""),
            "email": to,
        }

        subject = render_template(body.subject, ctx)
        # body may be plain text from UI; make HTML, then inject tracking
        text_body = render_template(body.body, ctx)
        html_body = _text_to_html(text_body)

        # --- tracking: unique token + rewrite links + pixel
        token = uuid.uuid4().hex
        html_tracked = _inject_pixel_and_rewrite_links(html_body, token)

        try:
            # send via Hostinger SMTP (mailer handles auth)
            await mailer.send(to=to, subject=subject, html=html_tracked)
            success += 1

            # lead counters
            now = datetime.utcnow()
            await db["leads"].update_one(
                {"_id": ld["_id"]},
                {"$set": {"status": "contacted", "last_contacted_at": now, "last_emailed_at": now},
                 "$inc": {"email_sent_count": 1}}
            )

            # outreach log with token for opens/clicks
            await db["outreach_logs"].insert_one({
                "token": token,
                "user_id": user["_id"],
                "lead_id": ld["_id"],
                "to": to,
                "subject": subject,
                "provider": "smtp.hostinger",
                "status": "sent",
                "sent_at": now,
                "created_at": now,
                "open_count": 0,
                "click_count": 0,
                "template_id": ObjectId(body.templateId) if body.templateId else None,
            })

        except Exception as e:
            failed += 1
            await db["outreach_logs"].insert_one({
                "user_id": user["_id"],
                "lead_id": ld["_id"],
                "to": to,
                "subject": subject,
                "error": str(e),
                "provider": "smtp.hostinger",
                "status": "error",
                "created_at": datetime.utcnow(),
            })

    # bump user counter
    new_sent = sent_today + success
    await db["user_settings"].update_one(
        {"user_id": user["_id"]},
        {"$set": {
            "sent_today": new_sent,
            "daily_email_limit": daily_cap,
            "last_reset": datetime.utcnow()
        }},
        upsert=True
    )

    return {
        "ok": True,
        "queued": success,
        "sent": success,
        "failed": failed,
        "remaining": max(0, daily_cap - new_sent),
        "stats": [{"name": "current", "count": success}],
    }

# -----------------------------
# Logs
# -----------------------------
@router.get("/logs")
async def get_logs(
    page: int = 1,
    size: int = 50,
    status: Optional[str] = None,
    q: Optional[str] = None,
    user = Depends(get_current_user),
):
    """
    Paginated outreach logs for the current user.
    Filters:
      - status: "sent" | "error"
      - q: search in "to" or "subject"
    """
    filt = {"user_id": user["_id"]}
    if status:
        filt["status"] = status
    if q:
        filt["$or"] = [
            {"to": {"$regex": q, "$options": "i"}},
            {"subject": {"$regex": q, "$options": "i"}},
        ]

    cursor = (
        db["outreach_logs"]
        .find(filt)
        .sort("created_at", -1)
        .skip((page - 1) * size)
        .limit(size)
    )

    items = await cursor.to_list(size)
    for it in items:
        it["_id"] = str(it["_id"])
        if it.get("lead_id"):
            try:
                it["lead_id"] = str(it["lead_id"])
            except Exception:
                pass
        if it.get("user_id"):
            try:
                it["user_id"] = str(it["user_id"])
            except Exception:
                pass
        if it.get("template_id"):
            try:
                it["template_id"] = str(it["template_id"])
            except Exception:
                pass

    total = await db["outreach_logs"].count_documents(filt)
    return {"items": items, "total": total, "page": page, "size": size}

# -----------------------------
# Template picker helper
# -----------------------------
async def _pick_template(user_id, explicit_tpl_id: Optional[str]):
    if explicit_tpl_id:
        t = await db["email_templates"].find_one(
            {"_id": ObjectId(explicit_tpl_id), "user_id": user_id}
        )
        return t
    # weighted random among active
    templ = []
    async for t in db["email_templates"].find({"user_id": user_id, "active": True}):
        w = int(t.get("weight", 1) or 1)
        templ.extend([t] * max(1, w))
    if not templ:
        return None
    import random
    return random.choice(templ)