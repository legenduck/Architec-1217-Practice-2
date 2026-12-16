"""데모 모드: 새 실행 없이 미리 돌려 둔 기록을 방문자마다 빨리 감아 다시 보여 준다. 기록이 있는 구성만 실행된다."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from runner import leaderboard
from runner.block_prompt import NotReady
from runner.config import Paths
from runner.pipeline import run_pipeline
from runner.site_server import DEMO_NO_BOARD, DEMO_NO_RUN, Busy, DemoPractice, make_server

SOLO = [{"kind": "I", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": [], "prompt": ""}]
PLANNED = [
    {"kind": "P", "scope": 1, "spec": [1], "model": "gpt-6.1-terra", "effort": "low", "inputs": [], "prompt": ""},
    {"kind": "I", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": ["plan"], "prompt": ""},
    {"kind": "T", "scope": 1},
]
# 기록이 없는 구성: 모델만 다르다.
OTHER = [{**SOLO[0], "model": "gpt-6.1-terra"}]


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def records(paths: Paths, settings, monkeypatch: pytest.MonkeyPatch) -> dict:
    """가짜 Codex로 두 구성을 한 번씩 돌려 둔 기록. {"solo": 실행 ID, "planned": 실행 ID}"""
    # 가짜 Codex가 일 사이에 조금씩 쉬게 한다. 쉬지 않으면 작업이 0.0초로 기록되기도 해서,
    # "막 시작했을 때 첫 작업이 도는 중"을 볼 수 없다(0초짜리 작업은 시작하자마자 끝난 것으로 보인다).
    monkeypatch.setenv("FAKE_CODEX_DELAY", "0.1")
    ids = {}
    for name, blocks in (("planned", PLANNED), ("solo", SOLO)):
        summary = run_pipeline(blocks, paths=paths, settings=settings)
        assert summary["status"] == "completed"
        ids[name] = summary["id"]
    return ids


@pytest.fixture
def demo(records: dict, paths: Paths):
    clock = Clock()
    return DemoPractice(paths, speed=10, clock=clock), clock


def test_the_recorded_pipelines_are_offered(demo, records: dict) -> None:
    practice, _ = demo
    state = practice.visitor("a" * 32).state()
    assert state["demo"]["speed"] == 10 and "데모" in state["demo"]["notice"]
    # 작업 수가 적은 구성부터.
    assert [(preset["id"], preset["blocks"]) for preset in state["demo"]["presets"]] == [(records["solo"], SOLO), (records["planned"], PLANNED)]
    assert state["running"] is None


def test_only_recorded_pipelines_can_run(demo, paths: Paths) -> None:
    practice, _ = demo
    visitor = practice.visitor("a" * 32)
    assert visitor.pipeline() == {"blocks": [], "saved": False, "ok": False, "error": visitor.pipeline()["error"]}
    assert visitor.save_pipeline(SOLO) == {"saved": True, "ok": True, "error": ""}
    # 기록이 없는 구성은 저장은 되지만(고쳐 볼 수 있다) 실행할 수 없다고 알린다.
    assert visitor.save_pipeline(OTHER) == {"saved": True, "ok": False, "error": DEMO_NO_RUN}
    assert visitor.pipeline()["blocks"] == OTHER
    with pytest.raises(NotReady, match=DEMO_NO_RUN):
        visitor.start(OTHER)
    assert visitor.running_id() is None
    assert visitor.reset_pipeline()["blocks"] == []
    assert not practice.draft_file.exists()  # 방문자의 구성은 파일로 남기지 않는다
    with pytest.raises(ValueError):
        visitor.save_pipeline([{"kind": "I", "prompt": "가" * 70_000}])


def test_run_is_replayed_block_by_block_then_shown_as_done(demo, records: dict) -> None:
    practice, clock = demo
    visitor = practice.visitor("a" * 32)
    assert visitor.runs() == []  # 실행하기 전에는 아무 기록도 보이지 않는다

    run_id = visitor.start(PLANNED)
    assert run_id == records["planned"] and visitor.running_id() == run_id
    assert [(run["id"], run["status"]) for run in visitor.runs()] == [(run_id, "running")]

    record = practice.by_id[run_id]
    lengths = [block["elapsed_seconds"] for block in record["blocks"]]
    first = visitor.run_detail(run_id)  # 막 시작: 첫 작업이 도는 중
    assert first["running"] is True and first["summary"]["status"] == "running"
    assert [(block["index"], block["status"]) for block in first["blocks"]] == [(1, "running")]
    assert "tokens" not in first["blocks"][0] and first["summary"]["final_grade"] is None
    assert "final_failures" not in first

    clock.now += (lengths[0] + lengths[1] / 2) / 10  # 10배속으로 둘째 작업의 절반쯤
    half = visitor.run_detail(run_id)
    assert [(block["index"], block["status"]) for block in half["blocks"]] == [(1, "completed"), (2, "running")]
    assert half["elapsed"] == pytest.approx(lengths[0] + lengths[1] / 2, abs=0.2)
    assert 0 < half["step_count"] and all(step["block"] in (1, 2) for step in half["steps"])
    assert [step["index"] for step in half["steps"]] == list(range(1, half["step_count"] + 1))
    assert visitor.run_detail(run_id, after=half["step_count"])["steps"] == []  # 이미 받은 일은 다시 보내지 않는다

    clock.now = 1000.0 + (sum(lengths) + 0.01) / 10  # 작업은 다 끝나고 최종 채점 중
    grading = visitor.run_detail(run_id)
    assert grading["running"] is True and [block["status"] for block in grading["blocks"]] == ["completed"] * 3
    assert grading["summary"]["final_grade"] is None

    clock.now += record["elapsed_seconds"] / 10  # 끝을 지남
    done = visitor.run_detail(run_id)
    assert done["running"] is False and done["summary"]["status"] == "completed"
    assert done["summary"]["final_grade"]["passed"] == record["final_grade"]["passed"]
    assert done["step_count"] >= half["step_count"]
    assert visitor.running_id() is None
    assert [run["status"] for run in visitor.runs()] == ["completed"]


def test_runs_not_started_yet_stay_hidden_and_keep_the_visitors_order(demo, records: dict) -> None:
    practice, clock = demo
    visitor = practice.visitor("a" * 32)
    visitor.start(PLANNED)
    clock.now += 10_000
    with pytest.raises(KeyError):
        visitor.run_detail(records["solo"])  # 실행하기 전에는 볼 수 없다
    visitor.start(SOLO)
    clock.now += 10_000
    assert [run["id"] for run in visitor.runs()] == [records["planned"], records["solo"]]  # 기록 시각이 아니라 실행한 순서


def test_visitors_do_not_see_each_other(demo) -> None:
    practice, _ = demo
    first, second = practice.visitor("a" * 32), practice.visitor("b" * 32)
    first.save_pipeline(SOLO)
    first.start(SOLO)
    assert second.runs() == [] and second.running_id() is None and second.pipeline()["blocks"] == []
    second.start(SOLO)  # 다른 방문자가 재생 중이어도 따로 볼 수 있다


def test_one_replay_at_a_time_and_stop_skips_to_the_end(demo) -> None:
    practice, _ = demo
    visitor = practice.visitor("a" * 32)
    run_id = visitor.start(SOLO)
    with pytest.raises(Busy):
        visitor.start(PLANNED)
    assert visitor.stop() is True
    assert visitor.running_id() is None and visitor.stop() is False
    assert visitor.run_detail(run_id)["summary"]["status"] == "completed"


def test_the_leaderboard_is_off(demo) -> None:
    practice, _ = demo
    visitor = practice.visitor("a" * 32)
    with pytest.raises(leaderboard.BoardError, match=DEMO_NO_BOARD):
        visitor.board("127.0.0.1", "8000", "홍길동")
    with pytest.raises(leaderboard.BoardError, match=DEMO_NO_BOARD):
        visitor.board_upload("127.0.0.1", "8000", "홍길동", "20261209-000000-0000")


def test_http_cookie_and_outside_address(demo, records: dict) -> None:
    practice, _ = demo
    server = make_server(practice)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    outside = {"Host": "demo.example.com"}

    def call(path: str, body: dict | None = None, method: str | None = None, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(base + path, data=data, method=method, headers={**outside, "Content-Type": "application/json", **(headers or {})})
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response), response.headers.get("Set-Cookie")

    try:
        # Cloudflare를 거치면 Host가 공개 주소로 온다. 데모는 그래도 열린다.
        state, cookie = call("/api/state")
        assert state["demo"]["speed"] == 10
        assert cookie and cookie.startswith("practice2_demo=")
        mine = {"Cookie": cookie.split(";")[0], "Origin": "https://demo.example.com"}

        assert call("/api/pipeline", {"blocks": SOLO}, "PUT", mine)[0] == {"saved": True, "ok": True, "error": ""}
        assert call("/api/pipeline", headers=mine)[0]["blocks"] == SOLO
        assert call("/api/pipeline")[0]["blocks"] == []  # 쿠키가 없으면 다른 방문자다
        run_id = call("/api/runs", {"blocks": SOLO}, "POST", mine)[0]["id"]
        assert run_id == records["solo"]
        assert call("/api/runs", headers=mine)[0]["running"] == run_id  # 같은 쿠키 = 같은 방문자
        assert call(f"/api/runs/{run_id}", headers=mine)[0]["running"] is True

        with pytest.raises(urllib.error.HTTPError) as refused:  # 다른 사이트에서 보낸 요청
            call("/api/runs", {"blocks": SOLO}, "POST", {"Origin": "https://evil.example.com"})
        assert refused.value.code == 403
        with pytest.raises(urllib.error.HTTPError) as no_record:  # 기록이 없는 구성
            call("/api/runs", {"blocks": OTHER}, "POST", {"Origin": "https://demo.example.com"})
        assert no_record.value.code == 400 and json.load(no_record.value) == {"error": DEMO_NO_RUN}
        with pytest.raises(urllib.error.HTTPError) as hidden:  # 실행하지 않은 방문자에게는 기록이 보이지 않는다
            call(f"/api/runs/{run_id}")
        assert hidden.value.code == 404
        with pytest.raises(urllib.error.HTTPError) as board:
            call("/api/board?host=127.0.0.1&port=8000&name=a", headers=mine)
        assert board.value.code == 502 and json.load(board.value) == {"error": DEMO_NO_BOARD}
    finally:
        server.shutdown()
        server.server_close()
