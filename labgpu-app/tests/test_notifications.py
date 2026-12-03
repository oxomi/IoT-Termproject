"""가용 알림: 전환 시 구독별 알림 1개, 중복 수집·재평가에도 추가 생성 없음 (PostgreSQL)."""
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models import Notification, Subscription
from app.services.state import apply_state
from app.services.subscriptions import subscribe
from tests.conftest import at, get_gpu, gpu_item, login


def count(db, model):
    return db.execute(select(func.count()).select_from(model)).scalar_one()


def test_transition_creates_one_notification_per_subscription(db, settings, make_user, ingest):
    a, b = make_user(), make_user()
    ingest(0, [gpu_item(busy=True)])
    g = get_gpu(db)
    assert subscribe(db, a, g.id, at(1), settings).status == "created"
    assert subscribe(db, a, g.id, at(2), settings).status == "existing"  # PENDING은 1개만
    subscribe(db, b, g.id, at(2), settings)

    for t in (60, 120, 180):
        ingest(t, [gpu_item()])
    assert count(db, Notification) == 0
    ingest(240, [gpu_item()])  # 60~240: idle 180초 → AVAILABLE
    assert get_gpu(db).state == "AVAILABLE"
    assert count(db, Notification) == 2
    assert set(db.execute(select(Subscription.status)).scalars()) == {"TRIGGERED"}

    # 같은 상태에서 추가 수집·재평가·중복 sample → 알림 추가 없음
    ingest(300, [gpu_item()])
    gpu = get_gpu(db)
    apply_state(db, gpu, at(301), settings)
    db.commit()
    assert count(db, Notification) == 2


def test_no_duplicate_after_flapping(db, settings, make_user, ingest):
    u = make_user()
    ingest(0, [gpu_item(busy=True)])
    subscribe(db, u, get_gpu(db).id, at(1), settings)
    for t in (60, 120, 180, 240):
        ingest(t, [gpu_item()])
    ingest(300, [gpu_item(busy=True)])
    for t in (360, 420, 480, 540):
        ingest(t, [gpu_item()])
    assert count(db, Notification) == 1  # TRIGGERED 구독은 다시 알리지 않음
    # 새로 신청하면 다시 가능 (부분 UNIQUE: PENDING만 1개)
    ingest(600, [gpu_item(busy=True)])
    assert subscribe(db, u, get_gpu(db).id, at(601), settings).status == "created"


def test_already_available_returns_200(client, db, make_user, ingest, clock):
    make_user("carol")
    for t in (0, 60, 120, 180):
        ingest(t, [gpu_item()])
    clock.now = at(181)
    h = login(client, "carol")
    r = client.post("/api/v1/subscriptions", json={"gpu_id": str(get_gpu(db).id)}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "already_available"
    assert count(db, Subscription) == 0


def test_notifications_api_and_ownership(client, db, settings, make_user, ingest, clock):
    from app.main import app

    owner = make_user("dave")
    make_user("eve")
    ingest(0, [gpu_item(busy=True)])
    subscribe(db, owner, get_gpu(db).id, at(1), settings)
    for t in (60, 120, 180, 240):
        ingest(t, [gpu_item()])
    clock.now = at(241)

    h = login(client, "dave")
    data = client.get("/api/v1/notifications").json()
    assert data["unread_count"] == 1
    nid = data["items"][0]["id"]

    with TestClient(app) as other:
        h2 = login(other, "eve")
        assert other.patch(f"/api/v1/notifications/{nid}/read", headers=h2).status_code == 404
    db.expire_all()
    assert db.execute(select(Notification.read_at)).scalar_one() is None  # 데이터 미변경

    assert client.patch(f"/api/v1/notifications/{nid}/read", headers=h).status_code == 200
    assert client.get("/api/v1/notifications").json()["unread_count"] == 0


def test_gpu_list_exposes_my_subscription_id_for_card_cancel(client, db, ingest, make_user):
    ingest(0, [gpu_item(0, busy=True)])
    make_user("alice")
    h = login(client, "alice")
    gpu = client.get("/api/v1/gpus").json()["items"][0]
    assert gpu["my_subscription_id"] is None

    sub = client.post("/api/v1/subscriptions", json={"gpu_id": gpu["id"]}, headers=h).json()["subscription"]
    gpu = client.get("/api/v1/gpus").json()["items"][0]
    assert gpu["my_subscription_id"] == sub["id"]

    assert client.delete(f"/api/v1/subscriptions/{sub['id']}", headers=h).status_code == 204
    assert client.get("/api/v1/gpus").json()["items"][0]["my_subscription_id"] is None
