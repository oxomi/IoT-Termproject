"""메일 알림: 알림 생성 시 outbox(PENDING) 기록 → 워커가 발송·재시도·만료 처리 (PostgreSQL)."""
from datetime import timedelta

from sqlalchemy import select

from app.models import Notification
from app.services.mailer import process_outbox
from app.services.subscriptions import subscribe
from tests.conftest import at, get_gpu, gpu_item, login


def make_available_with_subscribers(db, settings, ingest, *users):
    ingest(0, [gpu_item(busy=True)])
    for u in users:
        subscribe(db, u, get_gpu(db).id, at(1), settings)
    for t in (60, 120, 180, 240):
        ingest(t, [gpu_item()])
    assert get_gpu(db).state == "AVAILABLE"


def statuses(db):
    db.expire_all()
    return {n.user.username: n for n in db.execute(select(Notification)).scalars()}


def test_only_users_with_email_are_queued_and_sent(db, settings, make_user, ingest):
    a = make_user("alice", email="alice@example.com")
    b = make_user("bob")
    make_available_with_subscribers(db, settings, ingest, a, b)
    n = statuses(db)
    assert n["alice"].email_status == "PENDING"
    assert n["bob"].email_status is None

    outbox = []
    sent = process_outbox(settings, now=at(241), sender=lambda s, to, subj, body: outbox.append((to, subj, body)))
    assert sent == 1
    assert outbox[0][0] == "alice@example.com"
    assert "GPU 0" in outbox[0][1]
    n = statuses(db)
    assert n["alice"].email_status == "SENT" and n["alice"].emailed_at == at(241)

    # 다시 돌려도 재발송 없음
    assert process_outbox(settings, now=at(260), sender=lambda *a: outbox.append(a)) == 0
    assert len(outbox) == 1


def test_smtp_failure_retries_then_fails(db, settings, make_user, ingest):
    a = make_user("alice", email="alice@example.com")
    make_available_with_subscribers(db, settings, ingest, a)

    def boom(*_):
        raise OSError("smtp down")

    for i in range(1, settings.mail_max_attempts + 1):
        assert process_outbox(settings, now=at(241 + i), sender=boom) == 0
        n = statuses(db)["alice"]
        assert n.email_attempts == i
    assert n.email_status == "FAILED"


def test_old_pending_mail_expires(db, settings, make_user, ingest):
    a = make_user("alice", email="alice@example.com")
    make_available_with_subscribers(db, settings, ingest, a)
    late = at(241) + timedelta(minutes=settings.mail_max_age_minutes, seconds=1)  # 알림 생성 시각 = at(241)
    outbox = []
    assert process_outbox(settings, now=late, sender=lambda *x: outbox.append(x)) == 0
    assert outbox == []
    assert statuses(db)["alice"].email_status == "EXPIRED"


def test_signup_and_update_email(client, db, make_user):
    r = client.post("/api/v1/auth/signup", json={"username": "dave", "password": "1", "email": "  "})
    assert r.status_code == 201 and r.json()["email"] is None
    h = {"X-CSRF-Token": r.json()["csrf_token"]}

    r = client.patch("/api/v1/auth/me", json={"email": "dave@example.com"}, headers=h)
    assert r.status_code == 200 and r.json()["email"] == "dave@example.com"
    assert client.patch("/api/v1/auth/me", json={"email": "not-an-email"}, headers=h).status_code == 422
    assert client.patch("/api/v1/auth/me", json={"email": "dave@example.com"}).status_code == 403  # CSRF
    r = client.patch("/api/v1/auth/me", json={"email": ""}, headers=h)
    assert r.json()["email"] is None

    r = client.post("/api/v1/auth/signup", json={"username": "erin", "password": "1", "email": "erin@example.com"})
    assert r.status_code == 201 and r.json()["email"] == "erin@example.com"


def test_notifications_page_shows_email_setting(client, db, make_user):
    make_user("frank", email="frank@example.com")
    assert 'name="email"' in client.get("/signup").text  # 로그인 전: 회원가입에 이메일(선택) 칸
    login(client, "frank")
    html = client.get("/notifications").text
    assert "알림 받는 방법" in html and 'value="frank@example.com"' in html
    assert "메일 발송이 설정되지 않아" in html  # 테스트 환경은 SMTP 미설정


def test_email_toggle_keeps_address_and_stops_mail(client, db, settings, make_user, ingest):
    a = make_user("alice", email="alice@example.com")
    h = login(client, "alice")
    r = client.patch("/api/v1/auth/me", json={"email_enabled": False}, headers=h)
    assert r.json()["email"] == "alice@example.com" and r.json()["email_enabled"] is False

    db.expire_all()
    make_available_with_subscribers(db, settings, ingest, a)
    assert statuses(db)["alice"].email_status is None  # 꺼 두면 메일 대기열에 안 들어감

    r = client.patch("/api/v1/auth/me", json={"email_enabled": True}, headers=h)
    assert r.json()["email_enabled"] is True and r.json()["email"] == "alice@example.com"
