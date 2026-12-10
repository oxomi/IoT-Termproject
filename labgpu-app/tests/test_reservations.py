"""예약: 충돌 409, 인접 허용, 동시 요청, 즉시 예약 조건 (PostgreSQL)."""
import threading
from datetime import datetime, timedelta

import pytest

from app.db import get_sessionmaker
from app.errors import ApiError
from app.models import GpuState
from app.services.reservations import create_reservation
from tests.conftest import at, get_gpu, gpu_item, login


@pytest.fixture
def available_gpu(db, ingest):
    for t in (0, 60, 120, 180):
        ingest(t, [gpu_item()])
    g = get_gpu(db)
    assert g.state == GpuState.AVAILABLE.value
    return g


NOW = at(181)


def reserve(db, settings, user, gpu, start_min, end_min, now=NOW):
    return create_reservation(db, user, gpu.id, now + timedelta(minutes=start_min),
                              now + timedelta(minutes=end_min), now, settings)


def test_overlap_rejected_adjacent_allowed(db, settings, make_user, available_gpu):
    a, b = make_user(), make_user()
    reserve(db, settings, a, available_gpu, 60, 120)
    with pytest.raises(ApiError) as e:
        reserve(db, settings, b, available_gpu, 90, 150)
    assert e.value.status_code == 409 and e.value.code == "RESERVATION_CONFLICT"
    with pytest.raises(ApiError):
        reserve(db, settings, b, available_gpu, 30, 61)
    reserve(db, settings, b, available_gpu, 120, 180)  # [start,end) 인접 허용
    reserve(db, settings, b, available_gpu, 30, 60)


def test_concurrent_overlapping_requests_one_wins(db, settings, make_user, available_gpu):
    users = [make_user(), make_user()]
    barrier = threading.Barrier(2)
    results = []

    def worker(u):
        session = get_sessionmaker()()
        try:
            barrier.wait()
            create_reservation(session, u, available_gpu.id, NOW + timedelta(hours=1), NOW + timedelta(hours=2),
                               NOW, settings)
            results.append(201)
        except ApiError as e:
            results.append(e.status_code)
        finally:
            session.close()

    threads = [threading.Thread(target=worker, args=(u,)) for u in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 409]


def test_immediate_requires_available_and_fresh(db, settings, make_user, ingest):
    u = make_user()
    ingest(0, [gpu_item(busy=True)])
    g = get_gpu(db)
    with pytest.raises(ApiError) as e:
        reserve(db, settings, u, g, 0, 60, now=at(1))
    assert e.value.code == "GPU_NOT_AVAILABLE"
    reserve(db, settings, u, g, 30, 90, now=at(1))  # 미래 예약은 IN_USE여도 가능


def test_immediate_reservation_on_available(db, settings, make_user, available_gpu):
    r = reserve(db, settings, make_user(), available_gpu, 0, 60)
    assert r.status == "CONFIRMED"
    assert get_gpu(db).state == GpuState.RESERVED.value


def test_unknown_gpu_blocked(db, settings, make_user, ingest):
    ingest(0, [gpu_item()])
    g = get_gpu(db)
    with pytest.raises(ApiError) as e:
        reserve(db, settings, make_user(), g, 30, 60, now=at(200))  # 150초 초과 → UNKNOWN
    assert e.value.code == "GPU_UNKNOWN"


def test_validation(db, settings, make_user, available_gpu):
    u = make_user()
    for start, end, code in ((60, 30, "INVALID_RANGE"), (10, 10 + 24 * 60 + 1, "TOO_LONG"),
                             (-10, 30, "START_IN_PAST")):
        with pytest.raises(ApiError) as e:
            reserve(db, settings, u, available_gpu, start, end)
        assert e.value.code == code


def test_reservation_api_and_409_body(client, db, make_user, available_gpu, clock):
    make_user("alice")
    clock.now = NOW
    h = login(client, "alice")
    body = {"gpu_id": str(available_gpu.id), "start_at": (NOW + timedelta(hours=1)).isoformat(),
            "end_at": (NOW + timedelta(hours=2)).isoformat()}
    assert client.post("/api/v1/reservations", json=body).status_code == 403  # CSRF 없음
    assert client.post("/api/v1/reservations", json=body, headers=h).status_code == 201
    r = client.post("/api/v1/reservations", json=body, headers=h)
    assert r.status_code == 409
    err = r.json()["error"]
    assert (err["code"], err["message"]) == ("RESERVATION_CONFLICT", "이미 예약된 시간입니다.")
    assert err["conflict"]["user_display_name"] == "alice" and err["conflict"]["is_mine"] is True
    items = client.get("/api/v1/reservations?mine=true").json()["items"]
    assert len(items) == 1 and items[0]["is_mine"]


def test_still_running_after_reservation_end_stays_in_use(client, db, settings, make_user, ingest, clock):
    u = make_user("bob", alias="bob")
    for t in (0, 60, 120, 180):
        ingest(t, [gpu_item()])
    g = get_gpu(db)
    reserve(db, settings, u, g, 0, 10, now=at(181))  # 181s ~ 781s
    ingest(240, [gpu_item(busy=True, users=["bob"])])
    clock.now = at(241)
    login(client, "bob")
    item = client.get("/api/v1/gpus").json()["items"][0]
    assert item["state"] == "IN_USE" and item["end_status"] == "SCHEDULED"
    ingest(840, [gpu_item(busy=True, users=["bob"])])  # 예약 종료(781s) 이후에도 사용 중
    clock.now = at(841)
    item = client.get("/api/v1/gpus").json()["items"][0]
    assert item["state"] == "IN_USE" and item["end_status"] == "OVERDUE"


def test_overdue_idle_process_is_not_available_for_immediate_reservation(
    client, db, settings, make_user, ingest, clock
):
    owner = make_user("owner", alias="owner")
    next_user = make_user("next-user")
    for t in (0, 60, 120, 180):
        ingest(t, [gpu_item()])
    gpu = get_gpu(db)
    reserve(db, settings, owner, gpu, 0, 1, now=at(181))
    held = gpu_item(process_count=1, memory_used_mib=5300, utilization_pct=0, users=["owner"])
    for t in (240, 300, 360, 420):
        ingest(t, [held])
    clock.now = at(421)
    login(client, "next-user")
    item = client.get("/api/v1/gpus").json()["items"][0]
    assert item["state"] == "IN_USE"
    assert item["idle_hold"] is True
    assert item["end_status"] == "OVERDUE"
    with pytest.raises(ApiError) as error:
        reserve(db, settings, next_user, gpu, 0, 60, now=at(421))
    assert error.value.code == "GPU_NOT_AVAILABLE"


def test_username_matches_process_owner_even_when_alias_is_set(
    client, db, settings, make_user, ingest, clock
):
    owner = make_user("pnudtn11", alias="other-alias", display_name="test")
    for t in (0, 60, 120, 180):
        ingest(t, [gpu_item()])
    gpu = get_gpu(db)
    reserve(db, settings, owner, gpu, 0, 2, now=at(181))
    held = gpu_item(process_count=1, memory_used_mib=5300, utilization_pct=0, users=["pnudtn11"])
    ingest(240, [gpu_item(busy=True, users=["pnudtn11"])])
    clock.now = at(241)
    login(client, "pnudtn11")
    item = client.get("/api/v1/gpus").json()["items"][0]
    assert item["end_status"] == "SCHEDULED"
    assert datetime.fromisoformat(item["expected_end_at"]) == at(301)
    for t in (300, 360, 420, 480):
        ingest(t, [held])
    clock.now = at(481)
    item = client.get("/api/v1/gpus").json()["items"][0]
    assert item["state"] == "IN_USE" and item["end_status"] == "OVERDUE"


def test_unregistered_idle_occupancy_allows_immediate_registration(
    client, db, settings, make_user, ingest, clock
):
    user = make_user("sharing-user")
    held = gpu_item(process_count=1, memory_used_mib=5300, utilization_pct=0,
                    users=["unregistered"])
    for t in (0, 60, 120, 180):
        ingest(t, [held])
    gpu = get_gpu(db)
    clock.now = at(181)
    login(client, "sharing-user")
    item = client.get("/api/v1/gpus").json()["items"][0]
    assert item["state"] == "AVAILABLE" and item["idle_hold"] is True
    assert reserve(db, settings, user, gpu, 0, 60, now=at(181)).status == "CONFIRMED"



def test_cancel_future_and_return_active(db, settings, make_user, available_gpu):
    from app.services.reservations import cancel_reservation

    alice, bob = make_user("alice"), make_user("bob")
    future = reserve(db, settings, alice, available_gpu, 30, 90)
    # 남의 예약은 404 (존재 여부 숨김)
    with pytest.raises(ApiError) as e:
        cancel_reservation(db, bob, future.id, NOW, settings)
    assert e.value.status_code == 404
    assert cancel_reservation(db, alice, future.id, NOW, settings) == "cancelled"
    assert cancel_reservation(db, alice, future.id, NOW, settings) == "already_cancelled"
    reserve(db, settings, bob, available_gpu, 30, 90)  # 취소한 시간대는 다시 예약 가능

    # 진행 중 예약 반납 → RESERVED가 풀리고 AVAILABLE (bob 예약은 30분 뒤라 10분 리드 밖)
    active = reserve(db, settings, alice, available_gpu, 0, 20)
    assert get_gpu(db).state == GpuState.RESERVED.value
    assert cancel_reservation(db, alice, active.id, NOW + timedelta(seconds=30), settings) == "returned"
    db.expire_all()
    assert get_gpu(db).state == GpuState.AVAILABLE.value


def test_cancel_api_requires_csrf_and_ended_is_409(client, db, settings, make_user, available_gpu, clock):
    alice = make_user("alice")
    r = reserve(db, settings, alice, available_gpu, 30, 60)
    h = login(client, "alice")
    clock.now = NOW
    assert client.delete(f"/api/v1/reservations/{r.id}").status_code == 403
    clock.now = NOW + timedelta(minutes=61)
    res = client.delete(f"/api/v1/reservations/{r.id}", headers=h)
    assert res.status_code == 409 and res.json()["error"]["code"] == "RESERVATION_ENDED"
    clock.now = NOW + timedelta(minutes=10)
    res = client.delete(f"/api/v1/reservations/{r.id}", headers=h)
    assert res.status_code == 200 and res.json()["status"] == "cancelled"
