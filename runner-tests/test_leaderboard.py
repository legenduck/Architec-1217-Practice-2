"""리더보드에 다녀오기. 강사 서버를 흉내 내는 작은 서버를 띄우고, 사이트 서버를 거쳐 화면이 하는 요청을 보낸다."""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import pytest

from runner import leaderboard
from runner.config import Paths
from runner.run_history import save_summary
from runner.site_server import Practice

from test_site_server import Site

RUN_ID = "20261209-070613-65a2"
SUMMARY = {
    "id": RUN_ID,
    "status": "completed",
    "elapsed_seconds": 173.5,
    "pipeline": [{"kind": "I", "model": "gpt-6-luna", "effort": "medium", "scope": 5}],
    "blocks": [{"index": 1, "kind": "I", "final_message": "구현했습니다."}],
    "final_grade": {"status": "graded", "passed": 244, "total": 270},
    "totals": {"cost_usd": 0.0155, "calls": 21},
}


class Teacher:
    """강사 서버 흉내: 받은 요청을 적어 두고, 올라온 기록을 그대로 한 줄로 돌려준다."""

    def __init__(self) -> None:
        self.seen: list[dict] = []
        teacher = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:
                return

            def _reply(self, status: int, data: dict) -> None:
                body = json.dumps(data).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                url = urlparse(self.path)
                teacher.seen.append({"path": url.path, "name": parse_qs(url.query).get("name", [""])[0]})
                self._reply(200, {"entries": [], "scoring": "점수"})

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                teacher.seen.append({"path": self.path, "body": body})
                if body["name"] == "거절":
                    self._reply(400, {"detail": "이름은 1~20자로 적어 주세요."})
                else:
                    self._reply(200, {"saved": True, "message": "기록을 올렸습니다.", "entries": [{**body, "rank": 1, "score": 72.47, "mine": True}]})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def teacher():
    running = Teacher()
    yield running
    running.close()


@pytest.fixture
def site(paths: Paths):
    folder = paths.run_history / RUN_ID
    folder.mkdir(parents=True)
    save_summary(folder, SUMMARY)
    running = Site(Practice(paths))
    yield running
    running.close()


def closed_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_entering_fetches_the_board(site: Site, teacher: Teacher) -> None:
    status, data = site.call("/api/board?" + urlencode({"host": "127.0.0.1", "port": teacher.port, "name": " 홍 길동 "}))
    assert status == 200 and data == {"entries": [], "scoring": "점수"}
    assert teacher.seen == [{"path": "/api/leaderboard", "name": "홍 길동"}]


def test_upload_sends_the_result_and_the_pipeline(site: Site, teacher: Teacher) -> None:
    """결과 네 값과 함께 그 실행의 작업 구성(실행 기록의 pipeline 그대로)을 보낸다. 리더보드에서 구성을 자세히 보려는 것이다."""
    status, data = site.call("/api/board", "POST", {"host": "127.0.0.1", "port": str(teacher.port), "name": "홍길동", "run_id": RUN_ID})
    assert status == 200 and data["message"] == "기록을 올렸습니다."
    assert teacher.seen == [{
        "path": "/api/entries",
        "body": {"name": "홍길동", "passed": 244, "total": 270, "cost_usd": 0.0155, "elapsed_seconds": 173.5, "pipeline": SUMMARY["pipeline"]},
    }]


def test_reason_from_the_board_server_is_shown(site: Site, teacher: Teacher) -> None:
    status, data = site.call("/api/board", "POST", {"host": "127.0.0.1", "port": teacher.port, "name": "거절", "run_id": RUN_ID})
    assert (status, data) == (502, {"error": "이름은 1~20자로 적어 주세요."})


def test_bad_address_and_unreachable_server(site: Site) -> None:
    def enter(**values):
        return site.call("/api/board?" + urlencode({"host": "127.0.0.1", "port": "8000", "name": "홍길동", **values}))

    assert enter(host="http://evil/x")[1]["error"].startswith("IP를 다시 확인")
    assert enter(port="0")[1]["error"].startswith("포트를 다시 확인")
    assert enter(name="")[1]["error"].startswith("이름은")
    status, data = enter(port=str(closed_port()))
    assert status == 502 and data["error"].startswith("리더보드 서버에 연결할 수 없습니다")


def test_a_site_that_is_not_the_board_is_refused(site: Site) -> None:
    # 실습 사이트 자신은 리더보드 서버가 아니다.
    port = site.server.server_address[1]
    status, data = site.call("/api/board?" + urlencode({"host": "127.0.0.1", "port": port, "name": "홍길동"}))
    assert status == 502 and "리더보드 서버" in data["error"]


def test_unknown_and_unfinished_runs_cannot_be_uploaded(site: Site, teacher: Teacher, paths: Paths) -> None:
    body = {"host": "127.0.0.1", "port": teacher.port, "name": "홍길동"}
    assert site.call("/api/board", "POST", {**body, "run_id": "20261209-000000-0000"})[0] == 404
    assert site.call("/api/board", "POST", {**body, "run_id": "../x"})[0] == 404
    stopped = "20261209-080000-aaaa"
    (paths.run_history / stopped).mkdir()
    save_summary(paths.run_history / stopped, {"id": stopped, "status": "stopped", "final_grade": None, "totals": {"cost_usd": 0.01}})
    status, data = site.call("/api/board", "POST", {**body, "run_id": stopped})
    assert status == 502 and data["error"] == "최종 채점까지 끝난 실행만 올릴 수 있습니다."
    assert teacher.seen == []


def test_uploadable_needs_a_grade_and_a_cost() -> None:
    assert leaderboard.uploadable(SUMMARY) == {"passed": 244, "total": 270, "cost_usd": 0.0155, "elapsed_seconds": 173.5}
    assert leaderboard.uploadable({**SUMMARY, "final_grade": {"status": "error"}}) is None
    assert leaderboard.uploadable({**SUMMARY, "totals": {}}) is None
