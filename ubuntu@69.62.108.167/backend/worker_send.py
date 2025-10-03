import os, asyncio, aiosmtplib
from email.message import EmailMessage
from datetime import datetime
from app.db.mongo import db

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.hostinger.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USER = os.getenv("SMTP_USER")        # e.g. app password
SMTP_PASS = os.getenv("SMTP_PASS")
FROM_EMAIL = os.getenv("FROM_EMAIL", "contact@letsconsultings.com")

async def send_one(msg):
    return await aiosmtplib.send(msg, hostname=SMTP_HOST, port=SMTP_PORT, start_tls=True, username=SMTP_USER, password=SMTP_PASS)

async def loop():
    while True:
        doc = await db["outbox"].find_one_and_update(
            {"status": "queued"},
            {"$set": {"status": "sending", "locked_at": datetime.utcnow()}},
        )
        if not doc:
            await asyncio.sleep(3)
            continue

        try:
            m = EmailMessage()
            m["From"] = FROM_EMAIL
            m["To"] = doc["to"]
            m["Subject"] = doc["subject"]
            m.set_content(doc["body"])
            await send_one(m)
            await db["outbox"].update_one({"_id": doc["_id"]}, {"$set": {"status": "sent", "sent_at": datetime.utcnow()}})
        except Exception as e:
            await db["outbox"].update_one({"_id": doc["_id"]}, {"$set": {"status": "failed", "error": str(e)}})

if __name__ == "__main__":
    asyncio.run(loop())