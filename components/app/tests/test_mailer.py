from email.message import EmailMessage
from app.core import mailer as mailer_module

def test_mail_sender_not_configured_prints_dev(capsys, monkeypatch):
    """
    Unit test:
    - Construct a MailSender with no SMTP configuration
    - When calling send_text, it should not use smtplib, but print a [DEV] log instead
    """
    # Build a "blank" settings object
    class DummySettings:
        smtp_host = None
        smtp_port = 587
        smtp_user = None
        smtp_password = None
        smtp_use_tls = True
        smtp_from = None

    monkeypatch.setattr(mailer_module, "settings", DummySettings())

    sender = mailer_module.MailSender()
    assert sender.is_configured() is False

    sender.send_text("to@example.com", "Subject", "Body")
    captured = capsys.readouterr()
    assert "[DEV] send mail to=to@example.com subject=Subject" in captured.out
    assert "Body" in captured.out


def test_mail_sender_with_tls_uses_smtp(monkeypatch):
    """
    Unit test:
    - Simulate a fully configured settings object
    - Mock smtplib.SMTP
    - Verify that starttls, login, and send_message are called
    """
    class DummySettings:
        smtp_host = "smtp.example.com"
        smtp_port = 587
        smtp_user = "user@example.com"
        smtp_password = "secret"
        smtp_use_tls = True
        smtp_from = "noreply@example.com"

    monkeypatch.setattr(mailer_module, "settings", DummySettings())

    calls = {"starttls": 0, "login": 0, "send_message": 0}

    class DummySMTP:
        def __init__(self, host, port, timeout):
            assert host == "smtp.example.com"
            assert port == 587

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            pass

        def starttls(self):
            calls["starttls"] += 1

        def login(self, user, pwd):
            assert user == "user@example.com"
            assert pwd == "secret"
            calls["login"] += 1

        def send_message(self, msg: EmailMessage):
            assert msg["To"] == "to@example.com"
            assert msg["Subject"] == "Hello"
            calls["send_message"] += 1

    monkeypatch.setattr(mailer_module.smtplib, "SMTP", DummySMTP)

    sender = mailer_module.MailSender()
    assert sender.is_configured() is True

    sender.send_text("to@example.com", "Hello", "World")

    assert calls["starttls"] == 1
    assert calls["login"] == 1
    assert calls["send_message"] == 1