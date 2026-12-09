"""사이트 서버. 실제로 서버를 띄우고 화면이 하는 것과 같은 요청을 보낸다."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from runner.config import MAX_BLOCKS, Paths, Settings
from runner.site_server import START_PIPELINE, Practice, make_server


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
    assert luna["price"] == {"input": 0.1, "cached_input": 0.01, "output": 0.5}
    assert state["inputs"]["R"] == ["plan", "test"] and state["producers"]["plan"] == "P"
    assert state["kinds"]["P"] == {"name": "계획", "output": "plan.md"}
    assert sorted(state["roles"]) == ["I", "P", "R"] and state["roles"]["P"].startswith("# 역할: 계획")


def test_the_full_requirements_are_served_stage_by_stage_without_the_benchmark_marker(site: Site) -> None:
    status, data = site.call("/api/spec")
    assert status == 200 and [stage["stage"] for stage in data["stages"]] == [1, 2, 3, 4, 5]
    assert all(stage["text"].startswith("# LogQL") and "canary" not in stage["text"] for stage in data["stages"])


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
    monkeypatch.setenv("FAKE_CODEX_DELAY", "0.3")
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



def test_pre_run_records_are_served_like_run_history(tmp_path) -> None:
    """examples/ 아래 폴더 하나가 사전 실행 기록 하나다. 폴더 이름이 id이고, 요약만 있어도 읽힌다."""
    record = tmp_path / "examples" / "1-solo"
    record.mkdir(parents=True)
    summary = {"id": "20261209-000000-abcd", "name": "모델 하나", "status": "completed", "pipeline": [{"kind": "T", "scope": 5}], "blocks": [], "elapsed_seconds": 3.0}
    (record / "summary.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "examples" / "Not A Record").mkdir()
    running = Site(Practice(Paths.for_root(tmp_path, work_root=tmp_path)))
    try:
        status, data = running.call("/api/examples")
        assert status == 200 and [(run["id"], run["name"]) for run in data["examples"]] == [("1-solo", "모델 하나")]
        status, detail = running.call("/api/examples/1-solo")
        assert status == 200 and detail["running"] is False and detail["steps"] == []
        assert detail["summary"]["id"] == "1-solo" and detail["pipeline"] == [{"kind": "T", "scope": 5}]
        assert running.call("/api/examples/none")[0] == 404
        assert running.call("/api/examples/..")[0] == 404
    finally:
        running.close()
