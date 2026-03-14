from __future__ import annotations

import smtplib
from email.message import EmailMessage

from .config import settings


class MailSender:
    def __init__(self) -> None:
        self.host = settings.smtp_host
        self.port = settings.smtp_port
        self.user = settings.smtp_user
        self.password = settings.smtp_password
        self.use_tls = settings.smtp_use_tls
        self.sender = settings.smtp_from or self.user

    def is_configured(self) -> bool:
        return bool(self.host and self.user and self.password and self.sender)

    def send_text(self, to: str, subject: str, body: str) -> None:
        if not self.is_configured():
            # Development fallback: log the email to the console instead of sending
            print(f"[DEV] send mail to={to} subject={subject}\n{body}")
            return

        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)

        if self.use_tls:
            with smtplib.SMTP(self.host, self.port, timeout=15) as server:
                server.starttls()
                server.login(self.user, self.password)
                server.send_message(msg)
        else:
            with smtplib.SMTP_SSL(self.host, self.port, timeout=15) as server:
                server.login(self.user, self.password)
                server.send_message(msg)


mailer = MailSender()


