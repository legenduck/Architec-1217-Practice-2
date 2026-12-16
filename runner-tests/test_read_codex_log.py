"""이벤트 기록 읽기. Windows에서 실제로 받은 기록을 기준으로 확인한다."""

from __future__ import annotations

from conftest import REAL_LOG

from runner.read_codex_log import clean_command, read_log, summarize

WORKSPACE = "C:\\Users\\codexuser\\codex-test\\ws1"


def test_real_windows_log_is_read_as_steps() -> None:
    log = read_log(REAL_LOG / "events.jsonl", WORKSPACE)
    assert log.thread_id == "01a238ec-ec91-7920-a85e-c2cbb6057010"
    assert log.completed and not log.failed and log.bad_lines == 0
    assert [step.kind for step in log.steps].count("command") == 11
    assert [step.kind for step in log.steps].count("message") == 2
    assert log.usage["input_tokens"] == 315360
    assert log.final_message.startswith("[요금 규정 v3.2]")


def test_failed_attempts_are_visible() -> None:
    log = read_log(REAL_LOG / "events.jsonl", WORKSPACE)
    failed = [step for step in log.commands if step.status == "failed"]
    assert len(failed) == 5
    # PowerShell 명령은 시작하지 못하고 죽었다(0xC0000142).
    assert [step.shell for step in failed[:2]] == ["powershell", "powershell"]
    assert failed[0].exit_code == -1073741502
    (change,) = [step for step in log.steps if step.kind == "file_change"]
    assert change.status == "failed"
    assert {c["path"]: c["kind"] for c in change.changes} == {
        "config.txt": "update",
        "obsolete.txt": "delete",
        "result.txt": "add",
    }


def test_shell_wrapper_is_removed_from_commands() -> None:
    assert clean_command('"C:\\WINDOWS\\system32\\cmd.exe" /c dir') == ("cmd", "dir")
    assert clean_command("\"C:\\WINDOWS\\system32\\cmd.exe\" /c 'del obsolete.txt'") == ("cmd", "del obsolete.txt")
    assert clean_command(
        '"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -Command "Get-ChildItem -Force -Name"'
    ) == ("powershell", "Get-ChildItem -Force -Name")
    assert clean_command("bash -lc 'cat docs/a.md'") == ("bash", "cat docs/a.md")
    assert clean_command("/bin/bash -lc ls") == ("bash", "ls")
    assert clean_command("python -m pytest -q") == ("", "python -m pytest -q")


def test_broken_lines_are_counted_not_fatal(tmp_path) -> None:
    path = tmp_path / "events.jsonl"
    path.write_text('{"type":"thread.started","thread_id":"abc"}\nnot json\n[1,2]\n', encoding="utf-8")
    log = read_log(path)
    assert log.thread_id == "abc" and log.bad_lines == 2 and not log.completed


def test_missing_file_is_an_empty_log(tmp_path) -> None:
    log = read_log(tmp_path / "none.jsonl")
    assert log.steps == [] and not log.completed


# 프록시를 거치는 교육장 PC에서 Codex를 부를 때마다 온 알림(2026-12-10 점검 결과).
NOTICES = [
    {"type": "error", "message": f"Reconnecting... {attempt}/5 (stream disconnected before completion: URL error: Proxy URL scheme not supported)"}
    for attempt in (2, 3, 4, 5)
]
START = [{"type": "thread.started", "thread_id": "abc"}, {"type": "turn.started"}]
WORK = [{"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": "완료"}}]
DONE = [{"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 0, "output_tokens": 5}}]


def test_notices_before_a_completed_turn_are_not_a_failure() -> None:
    """다시 붙는다는 알림이 몇 번 온 뒤에 일을 정상적으로 끝냈으면 완료다."""
    log = summarize(START + NOTICES + WORK + DONE)
    assert log.completed and not log.failed and log.error == ""
    assert len(log.notices) == 4 and log.notices[0].startswith("Reconnecting... 2/5")


def test_notices_without_a_completed_turn_are_a_failure() -> None:
    """알림만 남기고 그 차례를 끝내지 못했으면 실패다. 이유는 마지막 알림이다."""
    log = summarize(START + NOTICES + WORK)
    assert log.failed and not log.completed
    assert log.error.startswith("Reconnecting... 5/5")


def test_a_notice_after_the_turn_completed_is_a_failure() -> None:
    log = summarize(START + WORK + DONE + NOTICES[:1])
    assert log.failed and not log.completed


def test_a_failed_turn_is_a_failure_even_after_notices() -> None:
    """Codex가 이번 차례를 끝내지 못했다고 직접 알리면 실패다."""
    log = summarize(START + NOTICES + [{"type": "turn.failed", "error": {"message": "stream disconnected"}}])
    assert log.failed and not log.completed and log.error == "stream disconnected"


def test_failed_commands_are_not_notices() -> None:
    """명령이 실패한 것(종료 코드가 0이 아님)은 알림이 아니다. 작업의 성공·실패와 상관없다."""
    command = {"type": "item.completed", "item": {"id": "item_1", "type": "command_execution", "command": "rg --files", "aggregated_output": "", "exit_code": 1, "status": "failed"}}
    log = summarize(START + [command] + WORK + DONE)
    assert log.completed and log.notices == [] and log.commands[0].status == "failed"


def test_tool_call_markers_are_not_steps() -> None:
    """Codex CLI 0.178.0은 명령과 파일 수정마다 tool_call 항목을 하나씩 더 남긴다. 그 항목은 단계로 넣지 않는다."""
    events = [
        {"type": "thread.started", "thread_id": "t"},
        {"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": "확인하겠습니다."}},
        {"type": "item.started", "item": {"id": "item_1", "type": "tool_call", "tool": "exec"}},
        {"type": "item.started", "item": {"id": "item_2", "type": "command_execution", "command": "powershell.exe -Command 'dir'", "status": "in_progress"}},
        {"type": "item.completed", "item": {"id": "item_2", "type": "command_execution", "command": "powershell.exe -Command 'dir'", "aggregated_output": "a.txt", "exit_code": 0, "status": "completed"}},
        {"type": "item.completed", "item": {"id": "item_1", "type": "tool_call", "tool": "exec"}},
        {"type": "item.started", "item": {"id": "item_3", "type": "tool_call", "tool": "exec"}},
        {"type": "item.completed", "item": {"id": "item_4", "type": "file_change", "changes": [{"path": "a.txt", "kind": "update"}], "status": "completed"}},
        {"type": "item.completed", "item": {"id": "item_3", "type": "tool_call", "tool": "exec"}},
        {"type": "item.completed", "item": {"id": "item_5", "type": "agent_message", "text": "끝났습니다."}},
        {"type": "turn.completed", "usage": {"input_tokens": 1, "cached_input_tokens": 0, "output_tokens": 1}},
    ]
    log = summarize(events)
    assert [step.kind for step in log.steps] == ["message", "command", "file_change", "message"]
    assert [step.index for step in log.steps] == [1, 2, 3, 4]
    assert log.completed and log.final_message == "끝났습니다."


def test_other_unknown_items_are_still_shown() -> None:
    """모르는 항목은 지금처럼 '기타'로 남긴다. 빼는 것은 도구를 불렀다는 표시뿐이다."""
    log = summarize([{"type": "item.completed", "item": {"id": "item_0", "type": "web_search", "query": "x"}}])
    assert [(step.kind, step.item_type) for step in log.steps] == [("other", "web_search")]
