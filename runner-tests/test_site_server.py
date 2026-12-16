"""사이트 서버. 실제로 서버를 띄우고 화면이 하는 것과 같은 요청을 보낸다."""

from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.request
import zipfile

import pytest

from runner.config import MAX_BLOCKS, Paths, Settings
from runner.site_server import START_PIPELINE, LiveRun, Practice, make_server


class Site:
    def __init__(self, practice: Practice) -> None:
        self.practice = practice
        self.server = make_server(practice)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def call(self, path: str, method: str = "GET", body: dict | None = None, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw, status, kind = response.read(), response.status, response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as error:
            raw, status, kind = error.read(), error.code, error.headers.get("Content-Type", "")
        return status, (json.loads(raw) if "json" in kind else raw.decode("utf-8"))

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def site(paths: Paths):
    running = Site(Practice(paths))
    yield running
    running.close()


def test_state_carries_what_the_design_page_needs(site: Site) -> None:
    status, state = site.call("/api/state")
    assert status == 200
    assert state["practice"]["title"] == "실습 2: 효율적인 AI 협업 개발 파이프라인 설계"
    assert state["checkpoints"] == 5 and state["max_blocks"] == MAX_BLOCKS
    assert [model["id"] for model in state["models"]] == ["gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna"]
    luna = state["models"][2]
    assert all(model["efforts"] == ["low", "medium", "high", "xhigh"] for model in state["models"])
    # 화면에서 고르지 않게 하는 조합: 계획의 Sol xhigh, 구현과 리뷰의 xhigh 전부와 Sol high
    assert state["hidden_choices"] == {
        "P": {"gpt-6.2-sol": ["xhigh"]},
        "I": {"gpt-6.2-sol": ["high", "xhigh"], "gpt-6.1-terra": ["xhigh"], "gpt-6-luna": ["xhigh"]},
        "R": {"gpt-6.2-sol": ["high", "xhigh"], "gpt-6.1-terra": ["xhigh"], "gpt-6-luna": ["xhigh"]},
    }
    assert luna["price"] == {"input": 0.1, "cached_input": 0.01, "output": 0.5}
    assert state["inputs"]["R"] == ["plan", "test"] and state["producers"]["plan"] == "P"
    assert state["kinds"]["P"] == {"name": "계획", "output": "plan.md"}
    assert sorted(state["roles"]) == ["I", "P", "R"] and state["roles"]["P"].startswith("# 역할 나누기") and "# 맡은 역할: 계획" in state["roles"]["P"]


def test_the_full_requirements_are_served_stage_by_stage_without_the_benchmark_marker(site: Site) -> None:
    status, data = site.call("/api/spec")
    assert status == 200 and [stage["stage"] for stage in data["stages"]] == [1, 2, 3, 4, 5]
    assert all(stage["text"].startswith("# ") and "canary" not in stage["text"] for stage in data["stages"])


def test_a_run_folder_is_downloaded_as_one_zip(site: Site, paths: Paths) -> None:
    """결과 화면의 "이 실행의 로그 다운로드": 실행 폴더 전체를 ZIP 하나로 받는다. 실행하며 생긴 찌꺼기는 뺀다."""
    run_id = "20990101-000000-abcd"
    folder = paths.run_history / run_id
    (folder / "blocks" / "01-I").mkdir(parents=True)
    (folder / "workspace" / "__pycache__").mkdir(parents=True)
    (folder / "summary.json").write_text("{}", encoding="utf-8")
    (folder / "blocks" / "01-I" / "events.jsonl").write_text('{"type":"turn.completed"}\n', encoding="utf-8")
    (folder / "workspace" / "메시지.md").write_text("한글", encoding="utf-8")
    (folder / "workspace" / "__pycache__" / "l2m.cpython-312.pyc").write_bytes(b"x")
    with urllib.request.urlopen(f"{site.base}/api/runs/{run_id}/download", timeout=30) as response:
        assert response.headers["Content-Type"] == "application/zip"
        assert response.headers["Content-Disposition"] == f'attachment; filename="practice2-run-{run_id}.zip"'
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    assert sorted(archive.namelist()) == [
        f"{run_id}/blocks/01-I/events.jsonl",
        f"{run_id}/summary.json",
        f"{run_id}/workspace/메시지.md",
    ]
    assert archive.read(f"{run_id}/workspace/메시지.md").decode("utf-8") == "한글"
    assert site.call("/api/runs/20990101-000000-9999/download")[0] == 404
    assert site.call("/api/runs/../etc/download")[0] == 404


def test_all_logs_are_downloaded_as_one_zip(site: Site, paths: Paths) -> None:
    """결과 화면 오른쪽 위의 "전체 로그 파일 다운로드": 실행 기록 전부와, 저장해 둔 로그 분석 대화를 ZIP 하나로 받는다."""
    first, second = "20990101-000000-abcd", "20990102-000000-ef01"
    for run_id in (first, second):
        folder = paths.run_history / run_id
        (folder / "blocks" / "01-I").mkdir(parents=True)
        (folder / "summary.json").write_text("{}", encoding="utf-8")
        (folder / "blocks" / "01-I" / "events.jsonl").write_text('{"type":"turn.completed"}\n', encoding="utf-8")
    (paths.run_history / first / "workspace" / "__pycache__").mkdir(parents=True)
    (paths.run_history / first / "workspace" / "__pycache__" / "l2m.cpython-312.pyc").write_bytes(b"x")
    (paths.run_history / "이름이-다른-폴더").mkdir()
    (paths.log_analysis / first / "sessions").mkdir(parents=True)
    (paths.log_analysis / first / "sessions" / "1.json").write_text('{"messages": []}', encoding="utf-8")
    (paths.log_analysis / first / "files").mkdir()
    (paths.log_analysis / first / "files" / "summary.json").write_text("{}", encoding="utf-8")  # 분석용 폴더(사본)는 넣지 않는다
    with urllib.request.urlopen(f"{site.base}/api/logs/download", timeout=30) as response:
        assert response.headers["Content-Type"] == "application/zip"
        assert response.headers["Content-Disposition"].startswith('attachment; filename="practice2-logs-') and response.headers["Content-Disposition"].endswith('.zip"')
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    assert sorted(archive.namelist()) == [
        f"log-analysis/{first}/sessions/1.json",
        f"run-history/{first}/blocks/01-I/events.jsonl",
        f"run-history/{first}/summary.json",
        f"run-history/{second}/blocks/01-I/events.jsonl",
        f"run-history/{second}/summary.json",
    ]


def test_all_logs_can_be_downloaded_even_before_the_first_run(site: Site) -> None:
    with urllib.request.urlopen(f"{site.base}/api/logs/download", timeout=30) as response:
        assert zipfile.ZipFile(io.BytesIO(response.read())).namelist() == []


def test_the_first_pipeline_is_empty(site: Site) -> None:
    """처음에는 작업이 하나도 없다. 빈 구성은 실행할 수 없으므로 확인 결과는 맞지 않음이다."""
    status, data = site.call("/api/pipeline")
    assert status == 200 and data["saved"] is False and data["ok"] is False
    assert data["blocks"] == START_PIPELINE == []


def test_a_pipeline_is_saved_and_checked_like_the_runner(site: Site, paths: Paths) -> None:
    blocks = [
        {"kind": "P", "scope": 1, "spec": [1, 2], "model": "gpt-6.2-sol", "effort": "high", "inputs": [], "prompt": ""},
        {"kind": "I", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "medium", "inputs": ["plan"], "prompt": "빠르게"},
        {"kind": "T", "scope": 1},
    ]
    status, saved = site.call("/api/pipeline", "PUT", {"blocks": blocks})
    assert status == 200 and saved == {"saved": True, "ok": True, "error": ""}
    assert site.call("/api/pipeline")[1] == {"blocks": blocks, "saved": True, "ok": True, "error": ""}
    # 맞지 않는 구성도 저장은 한다(고치는 중일 수 있다). 무엇이 틀렸는지 함께 돌려준다.
    status, saved = site.call("/api/pipeline", "PUT", {"blocks": [blocks[1]]})
    assert saved["saved"] is True and saved["ok"] is False and "앞에 없습니다" in saved["error"]
    assert json.loads((paths.work_root / "my-pipeline" / "pipeline.json").read_text(encoding="utf-8")) == [blocks[1]]
    # 처음 구성으로 되돌린다.
    status, data = site.call("/api/pipeline/reset", "POST", {})
    assert data["blocks"] == START_PIPELINE and data["saved"] is False


def test_bad_requests_are_refused(site: Site) -> None:
    assert site.call("/api/pipeline", "PUT", {"blocks": "x"})[0] == 400
    assert site.call("/api/pipeline", "PUT", {})[0] == 400
    assert site.call("/api/nothing")[0] == 404


def test_only_this_pc_and_this_page_are_served(site: Site) -> None:
    status, _ = site.call("/api/pipeline", "PUT", {"blocks": []}, headers={"Origin": "http://example.com"})
    assert status == 403
    assert site.call("/api/state", headers={"Host": "evil.example"})[0] == 403
    assert site.server.server_address[0] == "127.0.0.1"


def test_pages_are_served_and_nothing_outside_the_site_folder(site: Site) -> None:
    status, page = site.call("/")
    assert status == 200 and "<title>실습 2" in page
    for name in ("style.css", "app.js", "design.js", "util.js"):
        assert site.call("/" + name)[0] == 200, name
    assert site.call("/../runner/config.py")[0] == 404
    assert site.call("/%2e%2e/settings.json")[0] == 404


def test_the_page_loads_nothing_from_outside(paths: Paths) -> None:
    """아웃바운드가 막힌 PC에서도 화면이 온전히 떠야 한다."""
    for path in (paths.root / "site").iterdir():
        text = path.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
        assert "http://" not in text and "https://" not in text, path.name


def test_second_server_cannot_take_the_same_port(paths: Paths) -> None:
    first = make_server(Practice(paths))
    try:
        with pytest.raises(OSError):
            make_server(Practice(paths), first.server_address[1])
    finally:
        first.server_close()


def test_a_run_starts_in_the_background_and_reports_progress_block_by_block(
    paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 가짜 Codex가 일 사이에 쉬게 해서, 실행이 "도는 중"인 것을 두 번 물어볼 동안 끝나지 않게 한다.
    # 채점이 빨라진 뒤로는 0.3초로는 모자랐다(윈도우에서 두 번째로 묻기 전에 끝났다).
    monkeypatch.setenv("FAKE_CODEX_DELAY", "1")
    site = Site(Practice(paths, settings))
    try:
        blocks = [
            {"kind": "P", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": [], "prompt": ""},
            {"kind": "I", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": ["plan"], "prompt": ""},
        ]
        status, data = site.call("/api/runs", "POST", {"blocks": blocks})
        assert status == 201
        run_id = data["id"]
        # 돌고 있는 동안에도 진행을 묻는다: 실행 중이고, 돌고 있는 블록이 있다
        status, detail = site.call(f"/api/runs/{run_id}")
        assert status == 200 and detail["running"] is True and detail["elapsed"] >= 0
        assert site.call("/api/runs")[1]["running"] == run_id
        site.practice.wait(180)
        status, detail = site.call(f"/api/runs/{run_id}")
        assert status == 200 and detail["running"] is False and detail["summary"]["status"] == "completed"
        assert [record["status"] for record in detail["blocks"]] == ["completed", "completed"]
        # 블록마다의 Codex 기록을 이어 붙인다: 가짜 Codex는 블록마다 일 4개
        assert [step["block"] for step in detail["steps"]] == [1] * 4 + [2] * 4
        assert [step["index"] for step in detail["steps"]] == list(range(1, 9))
        # 끝난 실행은 최종 채점에서 틀린 테스트를 함께 준다(가짜 Codex의 프로그램은 늘 오류로 끝난다)
        assert detail["final_failed_count"] == detail["summary"]["final_grade"]["total"] - detail["summary"]["final_grade"]["passed"] > 0
        assert len(detail["final_failures"]) == 50 and set(detail["final_failures"][0]) == {"name", "checkpoint", "group", "message"}
        assert [step["index"] for step in site.call(f"/api/runs/{run_id}?after=6")[1]["steps"]] == [7, 8]
        assert site.call("/api/runs")[1] == {"runs": [detail["summary"]], "running": None}
        # 맞지 않는 구성은 시작하지 않고 이유를 돌려준다. 없는 실행은 찾을 수 없다.
        status, data = site.call("/api/runs", "POST", {"blocks": [blocks[1]]})
        assert status == 400 and "앞에 없습니다" in data["error"]
        assert site.call("/api/runs/20990101-000000-abcd")[0] == 404
        assert site.call("/api/runs/../etc")[0] == 404
    finally:
        site.close()


def test_the_credit_total_adds_up_every_recorded_model_call(site: Site, paths: Paths) -> None:
    """화면 오른쪽 위의 "누적 예상 크레딧": 실행 기록의 작업들과 저장된 로그 분석 대화가 쓴 것을 더해, 달러 × 25로 준다."""
    assert site.call("/api/usage") == (200, {"usd": 0.0, "credits": 0.0, "unknown": 0})

    def run(run_id: str, blocks: list[dict]) -> None:
        folder = paths.run_history / run_id
        folder.mkdir(parents=True)
        (folder / "summary.json").write_text(json.dumps({"id": run_id, "status": "completed", "blocks": blocks}), encoding="utf-8")

    run("20261216-000001-aaaa", [
        {"index": 1, "kind": "I", "status": "completed", "cost": {"usd": 0.10}, "spent": {"usd": 0.10, "calls": 3}},
        {"index": 2, "kind": "T", "status": "completed"},  # 테스트는 모델을 부르지 않는다
    ])
    run("20261216-000002-bbbb", [
        {"index": 1, "kind": "P", "status": "completed", "cost": {"usd": 0.02}},  # 예전 기록: spent가 없으면 비용을 쓴다
        {"index": 2, "kind": "I", "status": "timeout", "cost": None, "spent": {"usd": 0.03, "calls": 1}},  # 끝내지 못했어도 부른 만큼
        {"index": 3, "kind": "R", "status": "stopped", "cost": None, "spent": None},  # 모르는 것은 더하지 않고 센다
    ])
    sessions = paths.log_analysis / "20261216-000001-aaaa" / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "1.json").write_text(json.dumps({"run": "20261216-000001-aaaa", "number": 1, "messages": [], "spent": {"usd": 0.01, "calls": 2}}), encoding="utf-8")
    (sessions / "2.json").write_text(json.dumps({"run": "20261216-000001-aaaa", "number": 2, "messages": [], "spent": None}), encoding="utf-8")
    assert site.call("/api/usage") == (200, {"usd": 0.16, "credits": 4.0, "unknown": 2})


def test_the_credit_total_answers_before_the_run_folder_is_ready(site: Site) -> None:
    """실행을 막 시작해 실행 폴더가 아직 없는 동안(live.folder가 None)에 물어도 오류 없이 지금까지의 합을 준다."""
    site.practice.live = LiveRun()  # start()가 막 넣은 상태: 폴더는 아직 없고, 끝나지 않았다
    assert site.call("/api/usage") == (200, {"usd": 0.0, "credits": 0.0, "unknown": 0})


def test_the_credit_total_rises_while_a_block_runs_and_stays_after_it_is_stopped(
    paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """돌고 있는 작업이 지금까지 쓴 것도 더한다. 그 작업을 중단해도 부른 만큼은 남는다."""
    import time

    monkeypatch.setenv("FAKE_CODEX_SESSIONS", "1")
    monkeypatch.setenv("FAKE_CODEX_MODE", "slow")
    site = Site(Practice(paths, settings))
    try:
        block = {"kind": "I", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": [], "prompt": ""}
        assert site.call("/api/runs", "POST", {"blocks": [block]})[0] == 201
        end = time.monotonic() + 30
        while site.call("/api/usage")[1]["credits"] == 0 and time.monotonic() < end:
            time.sleep(0.1)
        while_running = site.call("/api/usage")[1]
        assert while_running["credits"] > 0 and site.call("/api/runs")[1]["running"]
        assert site.call("/api/stop", "POST", {})[0] == 200
        site.practice.wait(60)
        after = site.call("/api/usage")[1]
        assert site.call("/api/runs")[1]["running"] is None
        assert after["credits"] == while_running["credits"] and after["unknown"] == 0
    finally:
        site.close()
