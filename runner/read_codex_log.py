"""Codex가 내보낸 이벤트 기록(events.jsonl)을 읽어 사람이 볼 수 있는 단계로 정리한다.

기록의 형식은 `codex exec --json`이 정한다. Windows에서 실제로 받은 기록
(runner-tests/real-logs)을 기준으로 만들었다.

  thread.started   {"thread_id": ...}
  item.completed   {"item": {"type": "agent_message", "text": ...}}
  item.completed   {"item": {"type": "command_execution", "command": ..., "aggregated_output": ...,
                             "exit_code": ..., "status": "completed" | "failed"}}
  item.completed   {"item": {"type": "file_change", "changes": [{"path": ..., "kind": ...}], "status": ...}}
  turn.completed   {"usage": {"input_tokens": ..., "cached_input_tokens": ..., "output_tokens": ...}}
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

# 명령을 감싸는 셸. 기록에는 `"C:\WINDOWS\system32\cmd.exe" /c '...'`처럼 남는다.
SHELLS = {
    "cmd": "cmd",
    "cmd.exe": "cmd",
    "powershell": "powershell",
    "powershell.exe": "powershell",
    "pwsh": "powershell",
    "pwsh.exe": "powershell",
    "bash": "bash",
    "bash.exe": "bash",
    "sh": "bash",
    "zsh": "bash",
}
# 셸에게 "뒤따르는 것이 실행할 명령"이라고 알리는 옵션.
COMMAND_FLAGS = {"/c", "/k", "-c", "-lc", "-command", "-encodedcommand"}


@dataclass
class Step:
    """Codex가 한 일 하나."""

    index: int
    kind: str  # "message" | "command" | "file_change" | "other"
    status: str = ""  # "completed" | "failed" | ""
    text: str = ""  # message일 때 Codex가 한 말
    shell: str = ""  # command일 때 "cmd" | "powershell" | "bash" | ""
    command: str = ""  # 셸 껍데기를 벗긴 명령
    exit_code: int | None = None
    output: str = ""
    changes: list[dict] = field(default_factory=list)  # file_change일 때 [{"path", "kind"}]
    item_type: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LogSummary:
    thread_id: str | None = None
    steps: list[Step] = field(default_factory=list)
    usage: dict | None = None  # turn.completed의 usage
    turns_completed: int = 0
    failed: bool = False
    error: str = ""
    bad_lines: int = 0

    @property
    def completed(self) -> bool:
        """Codex가 요청 하나를 정상적으로 끝냈다."""
        return self.turns_completed == 1 and not self.failed and self.bad_lines == 0

    @property
    def final_message(self) -> str:
        for step in reversed(self.steps):
            if step.kind == "message":
                return step.text
        return ""

    @property
    def commands(self) -> list[Step]:
        return [step for step in self.steps if step.kind == "command"]


def load_events(path: Path) -> tuple[list[dict], int]:
    """줄마다 JSON 하나. 깨진 줄은 세기만 하고 건너뛴다."""
    events: list[dict] = []
    bad = 0
    if not path.exists():
        return events, bad
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            bad += 1
            continue
        if isinstance(event, dict):
            events.append(event)
        else:
            bad += 1
    return events, bad


def clean_command(raw: str) -> tuple[str, str]:
    """`"...\\cmd.exe" /c 'dir'` → ("cmd", "dir"). 셸로 감싸지 않은 명령은 그대로 돌려준다."""
    text = raw.strip()
    if text.startswith('"'):
        end = text.find('"', 1)
        if end == -1:
            return "", text
        exe, rest = text[1:end], text[end + 1 :]
    else:
        exe, _, rest = text.partition(" ")
    name = re.split(r"[\\/]", exe)[-1].lower()
    if name not in SHELLS:
        return "", text
    rest = rest.strip()
    # 명령 앞의 셸 옵션을 걷어 낸다: /d /c, -NoProfile -Command, -lc ...
    while rest:
        token, _, tail = rest.partition(" ")
        lowered = token.lower()
        if lowered in COMMAND_FLAGS:
            rest = tail.strip()
            break
        if lowered.startswith(("-", "/")) and len(token) <= 20 and not lowered.startswith("//"):
            rest = tail.strip()
            if lowered == "-executionpolicy":  # 값이 하나 따라온다.
                rest = rest.partition(" ")[2].strip()
            continue
        break
    if len(rest) >= 2 and rest[0] == rest[-1] and rest[0] in "'\"":
        rest = rest[1:-1]
    return SHELLS[name], rest


def _relative(path: str, workspace: str | None) -> str:
    """기록의 절대 경로를 작업 폴더 기준 경로로 바꾼다."""
    normalized = path.replace("\\", "/")
    if workspace:
        root = workspace.replace("\\", "/").rstrip("/") + "/"
        if normalized.lower().startswith(root.lower()):
            return normalized[len(root) :]
    return normalized


def summarize(events: Iterable[dict], bad_lines: int = 0, workspace: str | Path | None = None) -> LogSummary:
    """이벤트를 순서대로 읽어 단계 목록을 만든다."""
    summary = LogSummary(bad_lines=bad_lines)
    seen: set[str] = set()
    root = str(workspace) if workspace is not None else None
    for event in events:
        kind = event.get("type")
        if kind == "thread.started":
            value = event.get("thread_id")
            summary.thread_id = value if isinstance(value, str) else None
        elif kind == "turn.completed":
            summary.turns_completed += 1
            usage = event.get("usage")
            if isinstance(usage, dict):
                summary.usage = usage
        elif kind in ("turn.failed", "error"):
            summary.failed = True
            detail = event.get("error") or event.get("message") or ""
            if isinstance(detail, dict):
                detail = detail.get("message", "")
            summary.error = str(detail)[:500]
        elif kind == "item.completed":
            item = event.get("item")
            if not isinstance(item, dict):
                summary.bad_lines += 1
                continue
            item_id = item.get("id")
            if isinstance(item_id, str):
                if item_id in seen:
                    continue
                seen.add(item_id)
            summary.steps.append(_step(len(summary.steps) + 1, item, root))
    return summary


def _step(index: int, item: dict, workspace: str | None) -> Step:
    item_type = str(item.get("type", ""))
    status = str(item.get("status") or "")
    if item_type == "agent_message":
        return Step(index, "message", status, text=str(item.get("text") or ""), item_type=item_type)
    if item_type == "command_execution":
        shell, command = clean_command(str(item.get("command") or ""))
        exit_code = item.get("exit_code")
        return Step(
            index,
            "command",
            status,
            shell=shell,
            command=command,
            exit_code=exit_code if isinstance(exit_code, int) else None,
            output=str(item.get("aggregated_output") or ""),
            item_type=item_type,
        )
    if item_type == "file_change":
        changes = [
            {"path": _relative(str(change.get("path", "")), workspace), "kind": str(change.get("kind", ""))}
            for change in item.get("changes") or []
            if isinstance(change, dict)
        ]
        return Step(index, "file_change", status, changes=changes, item_type=item_type)
    return Step(index, "other", status, text=str(item.get("text") or ""), item_type=item_type)


def read_log(path: Path, workspace: str | Path | None = None) -> LogSummary:
    events, bad = load_events(path)
    return summarize(events, bad, workspace)
