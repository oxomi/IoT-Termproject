"""Agent CSV 파싱 (DB 불필요)."""
from agent import collector

GPU_CSV = """0, GPU-aaa, NVIDIA GeForce RTX 3090, 24576, 15200, 85
1, GPU-bbb, NVIDIA GeForce RTX 3090, 24576, 3, 0
2, GPU-ccc, NVIDIA GeForce RTX 3090, 24576, [N/A], [N/A]
"""
APPS_CSV = """GPU-aaa, 1234, 15000
GPU-aaa, 1300, 100
"""


def test_parse_gpus_marks_na_invalid():
    gpus = collector.parse_gpus(GPU_CSV)
    assert [g["uuid"] for g in gpus] == ["GPU-aaa", "GPU-bbb", "GPU-ccc"]
    assert gpus[0]["memory_used_mib"] == 15200 and gpus[0]["utilization_pct"] == 85 and gpus[0]["valid"]
    assert gpus[2]["valid"] is False


def test_collect_maps_users_with_alias(monkeypatch):
    outputs = {"--query-gpu": GPU_CSV, "--query-compute-apps": APPS_CSV}
    monkeypatch.setattr(collector, "run", lambda cmd, timeout=10: next(v for k, v in outputs.items() if cmd[1].startswith(k)))
    owners = {1234: "kim", 1300: "stranger"}
    gpus = collector.collect({"kim": "student-a"}, owner=owners.get)
    assert gpus[0]["process_count"] == 2
    assert gpus[0]["users"] == ["stranger", "student-a"]  # 가명이 없으면 리눅스 계정명
    assert gpus[1]["process_count"] == 0 and gpus[1]["users"] == []


def test_collect_marks_owner_unknown_only_when_proc_lookup_fails(monkeypatch):
    outputs = {"--query-gpu": GPU_CSV, "--query-compute-apps": APPS_CSV}
    monkeypatch.setattr(collector, "run", lambda cmd, timeout=10: next(v for k, v in outputs.items() if cmd[1].startswith(k)))
    gpus = collector.collect({}, owner=lambda pid: None)
    assert gpus[0]["users"] == ["unregistered"]


def test_collect_apps_failure_marks_invalid(monkeypatch):
    def fake_run(cmd, timeout=10):
        if cmd[1].startswith("--query-compute-apps"):
            raise collector.CollectError("boom")
        return GPU_CSV
    monkeypatch.setattr(collector, "run", fake_run)
    assert all(g["valid"] is False for g in collector.collect({}))


def test_window_max_added_to_gpus():
    from agent.client import add_window_max

    gpus = [{"uuid": "A", "utilization_pct": 0}, {"uuid": "B", "utilization_pct": 30}]
    add_window_max(gpus, {"A": 70, "B": 10})
    assert [g["utilization_max_pct"] for g in gpus] == [70, 30]
