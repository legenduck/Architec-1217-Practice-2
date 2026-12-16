"""run_codex: Codex를 띄우는 방식과, 멈추라는 요청이 있었을 때의 기록."""

from __future__ import annotations

import dataclasses
import sys
import threading
from pathlib import Path

from runner.config import Settings
from runner.run_codex import build_command, process_group_options, run_codex


def test_codex_runs_in_its_own_process_group() -> None:
    # 윈도우: 창의 Ctrl+C가 Codex에 바로 가지 않게 새 프로세스 그룹으로 띄운다(CREATE_NEW_PROCESS_GROUP = 0x200).
    assert process_group_options("nt") == {"creationflags": 0x200}
    assert process_group_options("posix") == {"start_new_session": True}


def quick_run(tmp_path: Path, stop: threading.Event | None):
    return run_codex(
        [sys.executable, "-c", "print('done')"],
        prompt="",
        workspace=tmp_path,
        events_path=tmp_path / "events.jsonl",
        stderr_path=tmp_path / "stderr.txt",
        timeout_seconds=30,
        stop_event=stop,
    )


def test_stop_request_is_recorded_as_stopped_even_if_codex_ended_first(tmp_path: Path) -> None:
    # 창의 Ctrl+C가 Codex에도 전달돼 Codex가 먼저 꺼져도, 멈추라는 요청이 있었으면 "중단"이다.
    stop = threading.Event()
    stop.set()
    assert quick_run(tmp_path, stop).status == "stopped"


def test_run_without_stop_request_is_finished(tmp_path: Path) -> None:
    assert quick_run(tmp_path, threading.Event()).status == "finished"
    assert quick_run(tmp_path, None).status == "finished"


def test_the_time_each_event_arrived_is_written_next_to_the_events(tmp_path: Path) -> None:
    """Codex의 이벤트에는 시각이 없어서, 도착한 때를 event-times.txt에 줄마다 적는다(줄 번호가 events.jsonl과 같다)."""
    code = "import time\nfor n in range(3):\n    print(n, flush=True)\n    time.sleep(0.2)"
    run_codex([sys.executable, "-c", code], "", tmp_path, tmp_path / "events.jsonl", tmp_path / "stderr.txt", 30)
    events = (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
    times = [float(line) for line in (tmp_path / "event-times.txt").read_text(encoding="ascii").splitlines()]
    assert events == ["0", "1", "2"] and len(times) == 3
    assert times == sorted(times) and times[2] - times[0] >= 0.3


def test_command_line_matches_what_was_tried_on_windows(tmp_path: Path) -> None:
    """모델과 effort는 블록마다 넘긴다. 나머지는 실습 1에서 윈도우로 확인한 명령과 같다."""
    settings = Settings()
    command = build_command(["codex.exe"], settings, tmp_path / "ws", tmp_path / "last.txt", "gpt-6.1-terra", "high", os_name="nt")
    assert command == [
        "codex.exe", "-c", "windows.sandbox=unelevated",
        "exec", "--json", "--sandbox", "workspace-write", "--skip-git-repo-check",
        "-C", str(tmp_path / "ws"), "-o", str(tmp_path / "last.txt"),
        "--model", "gpt-6.1-terra", "-c", "model_reasoning_effort=high", "-",
    ]  # fmt: skip
    # Windows가 아니면 Windows 샌드박스 옵션을 넘기지 않는다.
    posix = build_command(["codex"], settings, tmp_path, tmp_path / "l", "gpt-6-luna", "low", os_name="posix")
    assert "windows.sandbox=unelevated" not in posix
    # null이면 PC의 Codex 설정을 따른다.
    relaxed = dataclasses.replace(settings, windows_sandbox=None)
    assert "-c" not in build_command(["codex.exe"], relaxed, tmp_path, tmp_path / "l", "gpt-6-luna", "low", os_name="nt")[:3]
