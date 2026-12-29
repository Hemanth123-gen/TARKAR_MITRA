"""Citizen e-mail sender: real mail server = STARTTLS + login; no username = local test inbox (no login)."""
import smtplib

from app.config import get_settings
from app.integrations import mailer


class FakeSMTP:
    calls: list = []

    def __init__(self, host, port, timeout):
        FakeSMTP.calls.append(("connect", host, port))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        FakeSMTP.calls.append(("starttls",))

    def login(self, user, password):
        FakeSMTP.calls.append(("login", user, bool(password)))

    def send_message(self, msg):
        FakeSMTP.calls.append(("send", msg["To"], msg["Subject"], msg["From"]))


def _run(monkeypatch, **settings):
    s = get_settings()
    for k, v in settings.items():
        monkeypatch.setattr(s, k, v)
    FakeSMTP.calls = []
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    mailer._send_sync("citizen@example.com", "Takrar Mitra: Complaint received GRV-00001", "body")
    return FakeSMTP.calls


def test_real_mail_server_uses_starttls_and_login(monkeypatch):
    calls = _run(monkeypatch, smtp_host="smtp.gmail.com", smtp_port=587, smtp_username="takrar@gmail.com",
                 smtp_password="app-password", mail_from="takrar@gmail.com")
    assert calls[0] == ("connect", "smtp.gmail.com", 587)
    assert calls[1] == ("starttls",) and calls[2] == ("login", "takrar@gmail.com", True)
    assert calls[3][1] == "citizen@example.com" and "Takrar Mitra" in calls[3][3]
    assert mailer.configured_for_real()


def test_local_test_inbox_has_no_login(monkeypatch):
    calls = _run(monkeypatch, smtp_host="mailpit", smtp_port=1025, smtp_username="", smtp_password="")
    assert [c[0] for c in calls] == ["connect", "send"]
    assert not mailer.configured_for_real()
