# app/core/mailer.py
import aiosmtplib
from email.message import EmailMessage
from app.core.config import settings

class Mailer:
    def __init__(self):
        self.host = (settings.SMTP_HOST or "").strip()
        self.port = int(settings.SMTP_PORT or 0)
        self.user = (settings.SMTP_USER or "").strip()
        self.password = (settings.SMTP_PASS or "").strip()
        self.from_addr = (settings.SMTP_FROM or settings.SMTP_USER or "").strip()
        self.secure = (settings.SMTP_SECURE or "starttls").lower()  # "starttls" | "ssl"

    def _validate(self):
        if not (self.host and self.port and self.user and self.password and self.from_addr):
            raise RuntimeError("SMTP not configured: check SMTP_HOST/PORT/USER/PASS/FROM in .env")

    async def send(self, to: str, subject: str, html: str, text: str | None = None):
        self._validate()
        msg = EmailMessage()
        msg["From"] = self.from_addr
        msg["To"] = to
        msg["Subject"] = subject
        if text:
            msg.set_content(text)
            msg.add_alternative(html, subtype="html")
        else:
            msg.set_content(html, subtype="html")

        if self.secure == "ssl":
            # Port 465
            await aiosmtplib.send(
                msg,
                hostname=self.host,
                port=self.port,
                username=self.user,
                password=self.password,
                use_tls=True,
            )
        else:
            # Port 587 + STARTTLS
            await aiosmtplib.send(
                msg,
                hostname=self.host,
                port=self.port,
                username=self.user,
                password=self.password,
                start_tls=True,
            )

# export singleton for import in routes
mailer = Mailer()