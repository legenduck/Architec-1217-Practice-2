"""이벤트 기록 읽기. Windows에서 실제로 받은 기록을 기준으로 확인한다."""

from __future__ import annotations

from conftest import REAL_LOG

from runner.read_codex_log import clean_command, read_log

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
