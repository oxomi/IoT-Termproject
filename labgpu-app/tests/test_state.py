"""상태 판별 순수 함수 테스트 (DB 불필요)."""
from app.models import GpuState
from app.services.state import GpuReading, evaluate_state, is_busy, next_idle_since
from tests.conftest import at


def reading(last=0, idle_since=0, valid=True, procs=0, vram=10, util=0):
    return GpuReading(valid=valid, last_collected_at=at(last) if last is not None else None,
                      idle_since=at(idle_since) if idle_since is not None else None,
                      process_count=procs, memory_used_mib=vram, utilization_pct=util)


def run_samples(samples, s):
    """samples: [(t, valid, busy)] → 각 샘플 직후의 상태 목록"""
    idle_since, prev_t, prev_valid, states = None, None, False, []
    for t, valid, busy in samples:
        idle_since = next_idle_since(prev_idle_since=idle_since, prev_collected_at=at(prev_t) if prev_t is not None else None,
                                     prev_valid=prev_valid, collected_at=at(t), valid=valid, busy=busy, s=s)
        r = GpuReading(valid=valid, last_collected_at=at(t), idle_since=idle_since,
                       process_count=1 if busy else 0, memory_used_mib=10, utilization_pct=0)
        states.append(evaluate_state(r, at(t + 1), False, s))
        prev_t, prev_valid = t, valid
    return states


def test_idle_0_60_120_180_becomes_available(settings):
    states = run_samples([(0, True, False), (60, True, False), (120, True, False), (180, True, False)], settings)
    assert states == [GpuState.CHECKING] * 3 + [GpuState.AVAILABLE]


def test_busy_in_middle_resets_idle(settings):
    states = run_samples([(0, True, False), (60, True, False), (120, True, True), (180, True, False),
                          (240, True, False), (300, True, False), (360, True, False)], settings)
    assert states[2] is GpuState.IN_USE
    assert states[3:6] == [GpuState.CHECKING] * 3
    assert states[6] is GpuState.AVAILABLE  # 180초부터 다시 세서 360초에 충족


def test_sample_gap_over_90s_resets_idle(settings):
    states = run_samples([(0, True, False), (60, True, False), (160, True, False), (220, True, False),
                          (280, True, False), (340, True, False)], settings)
    assert states[:5] == [GpuState.CHECKING] * 5  # 60→160 공백 100초: 160부터 다시
    assert states[5] is GpuState.AVAILABLE


def test_error_sample_resets_idle(settings):
    states = run_samples([(0, True, False), (60, True, False), (120, False, False), (180, True, False)], settings)
    assert states[2] is GpuState.UNKNOWN
    assert states[3] is GpuState.CHECKING


def test_stale_over_150s_is_unknown(settings):
    r = reading(last=0, idle_since=-600)
    assert evaluate_state(r, at(150), False, settings) is GpuState.AVAILABLE
    assert evaluate_state(r, at(151), False, settings) is GpuState.UNKNOWN


def test_no_data_is_unknown(settings):
    assert evaluate_state(reading(last=None, idle_since=None), at(0), False, settings) is GpuState.UNKNOWN


def test_busy_beats_reservation(settings):
    assert evaluate_state(reading(procs=1), at(1), True, settings) is GpuState.IN_USE


def test_idle_with_imminent_reservation_is_reserved(settings):
    assert evaluate_state(reading(last=0, idle_since=-600), at(1), True, settings) is GpuState.RESERVED


def test_busy_thresholds(settings):
    assert not is_busy(0, 256, 10, settings)  # 상시 6% 정도의 가벼운 사용은 사용 중 아님
    assert not is_busy(0, 0, 6, settings)
    assert is_busy(0, 257, 0, settings)
    assert is_busy(0, 0, 11, settings)
    assert is_busy(1, 0, 0, settings)


def test_idle_hold_is_shareable_except_overdue_occupancy(settings):
    """유휴 점유는 공유 가능하지만 종료 초과 작업은 계속 보호한다."""
    from app.services.state import is_idle_hold

    def held(compute_idle_since, util=0):
        return GpuReading(valid=True, last_collected_at=at(0), idle_since=None, process_count=1,
                          memory_used_mib=5300, utilization_pct=util, compute_idle_since=at(compute_idle_since))

    assert evaluate_state(held(-179), at(1), False, settings) is GpuState.IN_USE
    assert evaluate_state(held(-180), at(1), False, settings) is GpuState.AVAILABLE
    assert is_idle_hold(held(-180), settings)
    assert evaluate_state(held(-180), at(1), True, settings) is GpuState.RESERVED
    assert evaluate_state(held(-180), at(1), False, settings, overdue_occupancy=True) is GpuState.IN_USE


def test_compute_idle_resets_when_util_rises(settings):
    kw = dict(prev_idle_since=at(-600), prev_collected_at=at(-60), prev_valid=True, collected_at=at(0), valid=True, s=settings)
    assert next_idle_since(busy=True, **kw) is None
    assert next_idle_since(busy=False, **kw) == at(-600)
