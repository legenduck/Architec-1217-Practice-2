"""로그 분석: 분석용 폴더(허용한 파일만), Codex와의 대화(가짜 app-server), 사이트의 주소."""

from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from conftest import FAKE_CODEX
from runner import log_analysis
from runner.config import Paths, Settings
from runner.log_analysis import AnalysisBusy, AnalysisError, AnalysisSession, build_folder, check_chat, check_window, import_text, load_instructions, saved_sessions, start_session, window_command
from runner.pipeline import run_pipeline
from runner.site_server import ANALYSIS_NO_CHAT, ANALYSIS_NO_WINDOW, ANALYSIS_WHILE_RUNNING, DEMO_NO_ANALYSIS, DemoPractice, Practice, make_server

PIPELINE = [
    {"kind": "P", "scope": 1, "spec": [1], "model": "gpt-6.1-terra", "effort": "low", "inputs": [], "prompt": ""},
    {"kind": "I", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": ["plan"], "prompt": ""},
    {"kind": "T", "scope": 1},
    {"kind": "I", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": ["test"], "prompt": ""},
]


@pytest.fixture
def run(paths: Paths, settings: Settings) -> Path:
    """가짜 Codex로 계획 → 구현 → 테스트 → 구현을 돌린 실행 폴더. 가짜 Codex의 프로그램은 늘 오류로 끝나 틀린 테스트가 많다."""
    summary = run_pipeline(PIPELINE, paths=paths, settings=settings)
    assert summary["status"] == "completed"
    return paths.run_history / summary["id"]


def wait_until(check, seconds: float = 30) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.05)
    raise AssertionError("기다리던 일이 일어나지 않았습니다.")


def codex_of(practice: Practice):
    """지금 열려 있는 분석 대화의 Codex 프로세스. 대화를 열면 뒤에서 띄우므로, 뜰 때까지 기다린다."""
    session = practice.analysis_session
    wait_until(lambda: session._process is not None)
    return session._process


def answered(session: AnalysisSession) -> bool:
    shot = session.snapshot()
    return shot["state"] != "starting" and all(message.get("done", True) for message in shot["messages"])


# ---------------------------------------------------------------------------
# 분석용 폴더
# ---------------------------------------------------------------------------


def test_the_analysis_folder_holds_the_records_but_not_the_grading_records(run: Path, tmp_path: Path) -> None:
    folder = build_folder(run, tmp_path / "analysis" / "files")
    names = sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file())
    # 채점 기록은 어디에도 없다. 작업의 요청문, Codex 기록, 산출물, 만든 코드, 요약은 있다.
    assert not any(name.endswith("grade.json") for name in names)
    for name in ("pipeline.json", "summary.json", "테스트 결과.md", "workspace/l2m.py", "blocks/01-P/prompt.txt", "blocks/01-P/events.jsonl", "blocks/01-P/plan.md", "blocks/02-I/메시지.md", "blocks/02-I/last-message.txt"):
        assert name in names, name
    assert not [name for name in names if name.startswith("blocks/03-T/")]  # 테스트 작업이 남긴 것은 채점 기록뿐이다
    # 틀린 테스트의 실패 메시지(입력과 기대 출력이 찍힌다)는 어느 파일에도 들어가지 않는다.
    for source in (run / "final" / "grade.json", run / "blocks" / "03-T" / "grade.json"):
        failed = [test for test in json.loads(source.read_text(encoding="utf-8"))["tests"] if test["status"] not in ("passed", "skipped")]
        assert failed
        secrets_ = {line.strip() for test in failed[:40] for line in str(test["message"]).splitlines() if len(line.strip()) >= 40}
        assert secrets_
        for path in folder.rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8", errors="replace")
                assert not [line for line in secrets_ if line in text], path


def test_test_results_are_given_at_the_level_the_pipeline_passes_on(run: Path, tmp_path: Path) -> None:
    """테스트 작업과 최종 채점 모두: 통과 개수와 틀린 테스트의 이름. 테스트 작업이 다음 작업에 넘긴 글과 같은 모양이다."""
    folder = build_folder(run, tmp_path / "files")
    text = (folder / "테스트 결과.md").read_text(encoding="utf-8")
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    final, middle = summary["final_grade"], summary["blocks"][2]["test"]
    assert "## 03 테스트 작업" in text and "## 최종 채점" in text
    assert f"1단계 테스트에서 {middle['passed']}/{middle['total']}개 통과" in text
    assert f"1~5단계 테스트에서 {final['passed']}/{final['total']}개 통과" in text
    assert f"틀린 테스트 {final['total'] - final['passed']}개의 이름" in text
    # 다음 작업에 넘어간 글(04 구현의 요청문)에 있는 테스트 결과가 그대로 들어 있다
    passed_on = (run / "blocks" / "04-I" / "prompt.txt").read_text(encoding="utf-8").split("- 테스트 결과: ")[1].split("\n\n")[0]
    assert passed_on in text


def test_a_run_without_final_grading_says_so(run: Path, tmp_path: Path) -> None:
    (run / "final" / "grade.json").unlink()
    text = (build_folder(run, tmp_path / "files") / "테스트 결과.md").read_text(encoding="utf-8")
    assert "최종 채점을 하지 않았습니다." in text


def test_the_folder_is_rebuilt_each_time(run: Path, tmp_path: Path) -> None:
    folder = build_folder(run, tmp_path / "files")
    (folder / "남은 파일.txt").write_text("x", encoding="utf-8")
    again = build_folder(run, tmp_path / "files")
    assert again == folder and not (again / "남은 파일.txt").exists()


# ---------------------------------------------------------------------------
# Codex와의 대화 (가짜 app-server)
# ---------------------------------------------------------------------------


def test_questions_go_to_one_conversation_and_answers_come_back(run: Path, paths: Paths, settings: Settings) -> None:
    session = start_session(paths, settings, run.name, run)
    try:
        assert session.snapshot()["state"] in ("starting", "ready")
        session.ask("이 실행에서 무엇이 틀렸나요?")
        with pytest.raises(AnalysisBusy):
            session.ask("답이 끝나기 전의 질문")
        wait_until(lambda: answered(session))
        shot = session.snapshot()
        assert shot["state"] == "ready" and shot["error"] == "" and shot["run"] == run.name
        question, answer = shot["messages"]
        assert question == {"role": "user", "text": "이 실행에서 무엇이 틀렸나요?", "imported": None}
        assert answer["done"] and answer["error"] == "" and answer["running"] == ""
        # 답은 Codex가 나눠 보낸 글을 이은 것이고, 실행한 명령이 함께 남는다
        assert answer["text"].startswith("기록을 확인하겠습니다.\n\n1번째 질문(16자)에 답합니다.")
        assert answer["commands"] == [{"command": "cmd /c dir /b", "exit_code": 0}]
        # Codex는 분석용 폴더에서 돈다: 채점 기록이 없는 그 폴더가 보인다
        assert "폴더에 있는 것: blocks, pipeline.json, summary.json, workspace, 테스트 결과.md." in answer["text"]
        # 지침은 대화 글이 아니라 따로 넘어간다
        assert f"지침은 {len(load_instructions(paths))}자입니다." in answer["text"]
        # 같은 대화에 이어서 묻는다
        session.ask("그럼 어느 작업이 가장 오래 걸렸나요?")
        wait_until(lambda: answered(session))
        shot = session.snapshot()
        assert len(shot["messages"]) == 4 and "2번째 질문" in shot["messages"][3]["text"]
    finally:
        session.close()
    assert session.snapshot()["state"] == "closed"
    with pytest.raises(AnalysisError):
        session.ask("닫은 뒤의 질문")


def test_empty_and_too_long_questions_are_refused(run: Path, paths: Paths, settings: Settings) -> None:
    session = start_session(paths, settings, run.name, run)
    try:
        with pytest.raises(ValueError):
            session.ask("   ")
        with pytest.raises(ValueError):
            session.ask("가" * (log_analysis.MAX_QUESTION_CHARS + 1))
        assert session.snapshot()["messages"] == []
    finally:
        session.close()


def test_an_answer_that_fails_leaves_the_conversation_usable(run: Path, paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "fail")
    session = start_session(paths, settings, run.name, run)
    try:
        session.ask("질문")
        wait_until(lambda: answered(session))
        shot = session.snapshot()
        assert shot["state"] == "ready" and shot["messages"][1]["error"] == "가짜 실패" and shot["messages"][1]["done"]
    finally:
        session.close()


def test_codex_that_never_answers_is_stopped_after_the_time_limit(run: Path, paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex가 멈춰도 사이트 쪽은 붙잡히지 않는다: 질문은 바로 돌아오고, 제한 시간 뒤에 Codex를 끝내고 실패로 남긴다."""
    monkeypatch.setenv("FAKE_CODEX_MODE", "slow")
    session = start_session(paths, settings, run.name, run, turn_timeout=1)
    try:
        started = time.monotonic()
        session.ask("질문")
        assert time.monotonic() - started < 1
        wait_until(lambda: session.snapshot()["state"] == "failed")
        shot = session.snapshot()
        assert "1초 안에 완료되지 않아" in shot["error"] and shot["messages"][1]["done"] and shot["messages"][1]["error"] == shot["error"]
        wait_until(lambda: session._process.poll() is not None)
        with pytest.raises(AnalysisError):
            session.ask("다시")
    finally:
        session.close()


def test_codex_that_ends_before_the_conversation_opens_is_reported(run: Path, paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "exit")
    session = start_session(paths, settings, run.name, run)
    try:
        session.ask("준비 중에 보낸 질문")
        wait_until(lambda: session.snapshot()["state"] == "failed")
        shot = session.snapshot()
        assert "Codex가 종료되었습니다." in shot["error"] and "로그인이 필요합니다" in shot["error"]
        assert shot["messages"][1]["done"] and shot["messages"][1]["error"]
    finally:
        session.close()


def test_codex_that_cannot_be_started_is_reported(run: Path, tmp_path: Path) -> None:
    session = AnalysisSession(run.name, run, [str(tmp_path / "없는-codex")], "지침")
    wait_until(lambda: session.snapshot()["state"] == "failed")
    assert "Codex를 실행하지 못했습니다" in session.snapshot()["error"]
    session.close()


def test_closing_right_after_opening_leaves_no_codex_behind(run: Path, paths: Paths, settings: Settings) -> None:
    """대화를 열자마자 닫아도(새 실행을 바로 시작한 경우) Codex가 남지 않는다. 띄우는 중이었다면 끝내고, 띄우기 전이었다면 띄우지 않는다."""
    for _ in range(5):
        session = start_session(paths, settings, run.name, run)
        session.close()
        assert session._ready.wait(10)
        assert session.snapshot()["state"] == "closed"
        process = session._process
        if process is not None:
            wait_until(lambda: process.poll() is not None)


def test_the_window_command_carries_the_same_settings_in_plain_ascii(paths: Paths, tmp_path: Path) -> None:
    instructions = load_instructions(paths)
    command = window_command(["codex"], Settings(), tmp_path, instructions, os_name="nt")
    assert command[:3] == ["codex", "-c", "windows.sandbox=unelevated"]
    # 창에 먼저 찍어 둔 안내를 Codex 화면이 가리지 않게 한다
    assert command[3] == "--no-alt-screen"
    # 대화형 Codex가 시작 화면에 업데이트 선택을 띄우지 않게 한다(거기서 Enter를 누르면 그 PC의 Codex가 업데이트된다)
    assert command[4:6] == ["-c", "check_for_update_on_startup=false"]
    assert command[6:15] == ["-C", str(tmp_path), "--sandbox", "read-only", "-a", "never", "-m", "gpt-6.1-terra", "-c"]
    assert command[15] == "model_reasoning_effort=medium"
    value = command[-1]
    assert value.startswith("developer_instructions=") and value.isascii() and "\n" not in value
    assert json.loads(value.split("=", 1)[1]) == instructions
    # 윈도우의 명령 하나 길이 제한(32,767자)에 한참 못 미쳐야 한다
    assert sum(len(part) + 3 for part in command) < 20000
    assert "windows.sandbox" not in " ".join(window_command(["codex"], Settings(), tmp_path, instructions, os_name="posix"))


def test_a_pc_set_up_without_a_sandbox_gets_analysis_without_one_too() -> None:
    """읽기 전용 권한이 기본이다. 샌드박스가 동작하지 않아 꺼 둔 PC에서만 파이프라인처럼 샌드박스 없이 연다."""
    assert log_analysis.sandbox_mode(Settings()) == "read-only"
    assert log_analysis.sandbox_mode(Settings(sandbox="read-only")) == "read-only"
    assert log_analysis.sandbox_mode(Settings(sandbox="danger-full-access")) == "danger-full-access"


# ---------------------------------------------------------------------------
# 사이트의 주소
# ---------------------------------------------------------------------------


class Site:
    def __init__(self, practice: Practice) -> None:
        self.practice = practice
        self.server = make_server(practice)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def call(self, path: str, method: str = "GET", body: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def close(self) -> None:
        self.practice.analysis_close()
        self.server.shutdown()
        self.server.server_close()


def test_the_site_opens_a_conversation_asks_and_polls_for_the_answer(run: Path, paths: Paths, settings: Settings) -> None:
    site = Site(Practice(paths, settings))
    address = f"/api/runs/{run.name}/analysis"
    try:
        state = site.call("/api/state")[1]["analysis"]
        assert state["model"] == "GPT-6.1-Terra" and state["effort"] == "medium" and state["window"] is (sys.platform == "win32")
        assert state["chat"] is True and state["chat_problem"] == ""  # 확인 결과를 받지 않았으면 쓸 수 있는 것으로 본다
        assert site.call(address) == (200, {"run": run.name, "state": "none", "error": "", "messages": []})
        # 글 없이 보내면 대화만 연다(Codex를 미리 띄운다)
        status, shot = site.call(address, "POST", {})
        assert status == 200 and shot["state"] in ("starting", "ready") and shot["messages"] == []
        folder = paths.log_analysis / run.name / "files"
        assert (folder / "테스트 결과.md").is_file() and not list(folder.rglob("grade.json"))
        # 질문은 바로 돌아오고, 답은 물어서 받는다
        status, shot = site.call(address, "POST", {"text": "무엇이 틀렸나요?"})
        assert status == 200 and [message["role"] for message in shot["messages"]] == ["user", "assistant"]
        wait_until(lambda: site.call(address)[1]["state"] == "ready" and site.call(address)[1]["messages"][-1]["done"])
        assert "1번째 질문" in site.call(address)[1]["messages"][1]["text"]
        assert site.call(address, "POST", {"text": 3})[0] == 400
        # 닫으면 Codex도 끝난다
        process = codex_of(site.practice)
        assert site.call(address + "/close", "POST", {}) == (200, {"closed": True})
        wait_until(lambda: process.poll() is not None)
        assert site.call(address)[1]["state"] == "none"
        assert site.call("/api/runs/20990101-000000-abcd/analysis")[0] == 404
        assert site.call("/api/runs/20990101-000000-abcd/analysis", "POST", {})[0] == 404
    finally:
        site.close()


def test_a_new_pipeline_run_ends_the_conversation_and_blocks_analysis_while_it_runs(run: Path, paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    site = Site(Practice(paths, settings))
    address = f"/api/runs/{run.name}/analysis"
    try:
        site.call(address, "POST", {})
        process = codex_of(site.practice)
        monkeypatch.setenv("FAKE_CODEX_DELAY", "0.5")
        assert site.call("/api/runs", "POST", {"blocks": PIPELINE[:2]})[0] == 201
        wait_until(lambda: process.poll() is not None)
        assert site.call(address)[1]["state"] == "none"
        status, data = site.call(address, "POST", {"text": "질문"})
        assert status == 409 and data["error"] == ANALYSIS_WHILE_RUNNING
        assert site.call(address + "/window", "POST", {})[0] == 409
        site.practice.stop()
        site.practice.wait(60)
        assert site.call(address, "POST", {})[0] == 200
    finally:
        site.practice.stop()
        site.practice.wait(60)
        site.close()


def test_asking_about_another_run_ends_the_conversation_about_the_first(run: Path, paths: Paths, settings: Settings) -> None:
    other = run_pipeline(PIPELINE[:2], paths=paths, settings=settings)["id"]
    site = Site(Practice(paths, settings))
    try:
        site.call(f"/api/runs/{run.name}/analysis", "POST", {})
        first = codex_of(site.practice)
        status, shot = site.call(f"/api/runs/{other}/analysis", "POST", {})
        assert status == 200 and shot["run"] == other
        wait_until(lambda: first.poll() is not None)
        assert site.call(f"/api/runs/{run.name}/analysis")[1]["state"] == "none"
    finally:
        site.close()


# ---------------------------------------------------------------------------
# 대화의 저장과 불러오기
# ---------------------------------------------------------------------------


def test_conversations_are_saved_per_run_with_a_running_number(run: Path, paths: Paths, settings: Settings) -> None:
    """질문을 한 대화는 실행마다 순번을 붙여 저장한다. 새 대화는 다음 순번이고, 질문이 없던 대화는 남기지 않는다."""
    folder = paths.log_analysis / run.name / "sessions"
    first = start_session(paths, settings, run.name, run)
    try:
        assert first.snapshot()["number"] is None
        first.ask("첫 대화의 질문")
        wait_until(lambda: answered(first))
        assert first.snapshot()["number"] == 1
        record = json.loads((folder / "1.json").read_text(encoding="utf-8"))
        assert record["run"] == run.name and record["number"] == 1 and record["model"] == "gpt-6.1-terra"
        assert [message["role"] for message in record["messages"]] == ["user", "assistant"]
        assert record["messages"][0] == {"role": "user", "text": "첫 대화의 질문", "imported": None}
        assert record["messages"][1]["done"] and "1번째 질문" in record["messages"][1]["text"] and record["messages"][1]["commands"]
    finally:
        first.close()
    unused = start_session(paths, settings, run.name, run)  # 열기만 하고 묻지 않은 대화
    unused.close()
    second = start_session(paths, settings, run.name, run)
    try:
        second.ask("둘째 대화의 질문")
        wait_until(lambda: answered(second))
    finally:
        second.close()
    assert sorted(path.name for path in folder.iterdir()) == ["1.json", "2.json"]
    assert [(item["run"], item["number"], item["questions"], item["first"]) for item in saved_sessions(paths)] == [
        (run.name, 1, 1, "첫 대화의 질문"),
        (run.name, 2, 1, "둘째 대화의 질문"),
    ]
    # 저장해 둔 대화는 Codex의 작업 폴더(분석용 폴더) 밖에 있다
    assert not list((paths.log_analysis / run.name / "files").rglob("1.json"))


def test_what_goes_into_another_conversation_is_the_questions_and_answers_with_a_heading(run: Path, paths: Paths, settings: Settings) -> None:
    session = start_session(paths, settings, run.name, run)
    try:
        session.ask("무엇이 틀렸나요?")
        wait_until(lambda: answered(session))
    finally:
        session.close()
    text, questions = import_text(paths, run.name, 1, "실행 1의 1번째 대화", ["- 실행 ID: " + run.name, "- 최종 채점: 1 / 270"])
    assert questions == 1
    assert text.startswith("[이전 분석 기록] 실행 1의 1번째 대화\n")
    assert "그 실행의 파일은 작업 폴더에 없습니다." in text and "- 최종 채점: 1 / 270" in text
    assert "## 질문 1\n무엇이 틀렸나요?" in text and "## 답변 1\n기록을 확인하겠습니다." in text
    # 지침과 Codex가 실행한 명령은 넣지 않는다
    assert "맡은 역할" not in text and "cmd /c dir" not in text
    with pytest.raises(AnalysisError):
        import_text(paths, run.name, 9, "없는 대화", [])


def test_failed_answers_are_not_offered_or_carried_over(run: Path, paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "fail")
    session = start_session(paths, settings, run.name, run)
    try:
        session.ask("실패로 끝나는 질문")
        wait_until(lambda: answered(session))
    finally:
        session.close()
    assert (paths.log_analysis / run.name / "sessions" / "1.json").is_file()  # 기록은 남는다
    assert saved_sessions(paths) == []  # 그러나 불러올 내용이 없으므로 목록에는 없다
    with pytest.raises(AnalysisError):
        import_text(paths, run.name, 1, "실행 1의 1번째 대화", [])


def test_the_site_lists_saved_conversations_and_puts_one_into_the_conversation_about_another_run(run: Path, paths: Paths, settings: Settings) -> None:
    other = run_pipeline(PIPELINE[:2], paths=paths, settings=settings)["id"]
    site = Site(Practice(paths, settings))
    first, second = f"/api/runs/{run.name}/analysis", f"/api/runs/{other}/analysis"
    try:
        assert site.call("/api/analysis/sessions") == (200, {"sessions": []})
        site.call(first, "POST", {"text": "첫 실행에서 무엇이 틀렸나요?"})
        wait_until(lambda: site.call(first)[1]["state"] == "ready" and site.call(first)[1]["messages"][-1]["done"])
        # 지금 열려 있는 대화 자신은 목록에 없다. 다른 실행의 분석을 열면(앞의 대화는 끝난다) 목록에 나온다.
        assert site.call("/api/analysis/sessions")[1]["sessions"] == []
        site.call(second, "POST", {})
        status, data = site.call("/api/analysis/sessions")
        assert status == 200 and len(data["sessions"]) == 1
        item = data["sessions"][0]
        assert (item["run"], item["number"], item["run_name"], item["label"], item["questions"]) == (run.name, 1, "실행 1", "실행 1의 1번째 대화", 1)
        assert item["first"] == "첫 실행에서 무엇이 틀렸나요?"
        # 불러오기: 그 대화의 글이 메시지 하나로 들어가고, 화면에는 불러왔다는 표시가 함께 간다
        status, shot = site.call(second + "/import", "POST", {"run": run.name, "number": 1})
        assert status == 200 and shot["run"] == other
        carried = shot["messages"][0]
        assert carried["imported"] == {"run": run.name, "number": 1, "label": "실행 1의 1번째 대화", "questions": 1}
        assert carried["text"].startswith("[이전 분석 기록] 실행 1의 1번째 대화") and f"- 실행 ID: {run.name}" in carried["text"]
        assert "- 작업 구성: 계획(GPT-6.1-Terra, low) → 구현(GPT-6-Luna, low) → 테스트(1~1단계) → 구현(GPT-6-Luna, low)" in carried["text"]
        assert "- 최종 채점: " in carried["text"] and "## 질문 1\n첫 실행에서 무엇이 틀렸나요?" in carried["text"]
        wait_until(lambda: site.call(second)[1]["messages"][-1]["done"])
        assert site.call(second)[1]["number"] == 1  # 둘째 실행의 1번째 대화로 저장된다
        # 불러온 글만 있는 대화는 다시 불러올 내용이 없다: 질문을 하나 하고 나면 그 질문과 답만 나온다
        site.call(second, "POST", {"text": "이번에는 해결됐나요?"})
        wait_until(lambda: site.call(second)[1]["messages"][-1]["done"])
        site.call(second + "/close", "POST", {})
        labels = [(entry["label"], entry["questions"], entry["first"]) for entry in site.call("/api/analysis/sessions")[1]["sessions"]]
        assert labels == [("실행 1의 1번째 대화", 1, "첫 실행에서 무엇이 틀렸나요?"), ("실행 2의 1번째 대화", 1, "이번에는 해결됐나요?")]
        # 잘못된 요청
        assert site.call(second + "/import", "POST", {"run": run.name, "number": 7})[0] == 400
        assert site.call(second + "/import", "POST", {"run": run.name, "number": "1"})[0] == 400
        assert site.call(second + "/import", "POST", {"run": "20990101-000000-abcd", "number": 1})[0] == 404  # 없는 실행
        assert site.call(second + "/import", "POST", {"run": "../etc", "number": 1})[0] == 404  # 실행 ID 모양이 아닌 것
    finally:
        site.close()


def test_the_window_is_offered_on_windows_only(run: Path, paths: Paths, settings: Settings) -> None:
    if sys.platform == "win32":
        pytest.skip("윈도우에서는 실제로 창이 뜬다")
    site = Site(Practice(paths, settings))
    try:
        status, data = site.call(f"/api/runs/{run.name}/analysis/window", "POST", {})
        assert status == 400 and "Windows에서만" in data["error"]
    finally:
        site.close()


# ---------------------------------------------------------------------------
# 시작할 때 하는 확인
# ---------------------------------------------------------------------------


def test_the_start_check_opens_a_conversation_without_asking_anything(paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    assert check_chat(paths, settings) == ""
    # 점검에 쓴 폴더와 기록은 남기지 않는다
    assert not [path for path in paths.log_analysis.iterdir()] if paths.log_analysis.is_dir() else True
    monkeypatch.setenv("FAKE_CODEX_MODE", "exit")
    problem = check_chat(paths, settings)
    assert "Codex가 종료되었습니다." in problem and "로그인이 필요합니다" in problem
    monkeypatch.setenv("FAKE_CODEX_MODE", "ok")
    assert "실행하지 못했습니다" in check_chat(paths, settings, codex=[str(paths.work_root / "없는-codex")])


def test_the_start_check_looks_for_the_options_the_window_needs(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    assert check_window(settings) == ""
    monkeypatch.setenv("FAKE_CODEX_MODE", "old-help")
    assert check_window(settings) == "이 Codex에 없는 옵션: --no-alt-screen"


def test_a_pc_that_cannot_use_the_chat_is_told_so_and_refused(run: Path, paths: Paths, settings: Settings) -> None:
    """시작할 때의 확인에서 못 쓴다고 나온 PC: 화면에 이유를 알리고, 요청은 거절한다. 실습의 다른 것은 그대로다."""
    site = Site(Practice(paths, settings, {"chat": "Codex가 종료되었습니다. (가짜 오류)", "window": "이 Codex에 없는 옵션: --no-alt-screen"}))
    address = f"/api/runs/{run.name}/analysis"
    try:
        state = site.call("/api/state")[1]["analysis"]
        assert state["chat"] is False and state["chat_problem"] == "Codex가 종료되었습니다. (가짜 오류)" and state["window"] is False
        status, data = site.call(address, "POST", {"text": "질문"})
        assert status == 400 and data["error"].startswith(ANALYSIS_NO_CHAT) and "가짜 오류" in data["error"]
        assert site.call(address + "/import", "POST", {"run": run.name, "number": 1})[0] == 400
        status, data = site.call(address + "/window", "POST", {})
        assert status == 400 and data["error"].startswith(ANALYSIS_NO_WINDOW)
        assert site.practice.analysis_session is None
        assert site.call("/api/runs")[0] == 200 and site.call(f"/api/runs/{run.name}")[0] == 200
    finally:
        site.close()


def test_the_demo_has_no_log_analysis(run: Path, paths: Paths) -> None:
    site = Site(DemoPractice(paths))
    try:
        assert site.call("/api/state")[1]["analysis"] is None
        for method, body in (("GET", None), ("POST", {})):
            status, data = site.call(f"/api/runs/{run.name}/analysis", method, body)
            assert status == 400 and data["error"] == DEMO_NO_ANALYSIS
    finally:
        site.close()


def test_the_fake_codex_used_here_is_the_runner_tests_one(settings: Settings) -> None:
    assert settings.codex_command == (sys.executable, str(FAKE_CODEX))


def test_what_a_conversation_spent_is_saved_with_it(run: Path, paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """누적 예상 크레딧에 쓰는 값: 대화가 모델을 부른 만큼을 Codex의 세션 기록에서 읽어, 저장하는 대화에 같이 남긴다."""
    monkeypatch.setenv("FAKE_CODEX_SESSIONS", "1")
    session = start_session(paths, settings, run.name, run)
    try:
        wait_until(lambda: session.snapshot()["state"] == "ready")
        assert session.spent() is None  # 대화를 열기만 해서는 모델을 부르지 않는다
        session.ask("첫 질문")
        wait_until(lambda: answered(session))
        one = session.spent()
        assert one["calls"] == 1 and one["usd"] > 0
        session.ask("둘째 질문")
        wait_until(lambda: answered(session))
        assert session.spent()["calls"] == 2 and session.spent()["usd"] > one["usd"]
    finally:
        session.close()
    record = json.loads((paths.log_analysis / run.name / "sessions" / "1.json").read_text(encoding="utf-8"))
    assert record["spent"]["calls"] == 2 and record["spent"]["usd"] == session.spent()["usd"]
