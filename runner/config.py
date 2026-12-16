"""실습 조건과 경로를 한곳에 모아 둔다.

PC마다 바꿔야 하는 값은 실습 레포 최상위의 settings.json에 적는다(없으면 기본값).
이 러너는 Codex의 전역 설정(~/.codex)을 고치지 않는다.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[1]

# 블록마다 고르는 모델과 그 모델에 쓸 수 있는 effort.
# effort는 Codex 0.173.0의 모델 목록(codex debug models)에 있는 값이다.
MODELS: dict[str, tuple[str, ...]] = {
    "gpt-6.2-sol": ("low", "medium", "high", "xhigh", "max", "ultra"),
    "gpt-6.1-terra": ("low", "medium", "high", "xhigh", "max", "ultra"),
    "gpt-6-luna": ("low", "medium", "high", "xhigh", "max"),
}
# 파이프라인 하나에 넣을 수 있는 블록 수.
MAX_BLOCKS = 20

SANDBOX_MODES = ("read-only", "workspace-write", "danger-full-access")
WINDOWS_SANDBOXES = ("unelevated", "elevated", "mxc")


@dataclass(frozen=True)
class Paths:
    """실습 레포 안의 위치. work_root 아래에는 실행하면서 생기는 것만 둔다."""

    root: Path
    work_root: Path

    @classmethod
    def for_root(cls, root: Path = REPO_ROOT, work_root: Path | None = None) -> "Paths":
        # Codex는 작업 폴더로 옮겨 가서 실행되므로, 경로는 어디서 보아도 같은 절대 경로로 둔다.
        root = Path(root).resolve()
        return cls(root=root, work_root=Path(work_root).resolve() if work_root else root)

    @property
    def task(self) -> Path:
        """과제 폴더: 명세와 숨긴 테스트."""
        return self.root / "tasks" / "l2m"

    @property
    def prompts(self) -> Path:
        """블록에 들어가는 고정 지침."""
        return self.root / "prompts"

    @property
    def settings_file(self) -> Path:
        return self.root / "settings.json"

    @property
    def run_history(self) -> Path:
        return self.work_root / "run-history"

    @property
    def log_analysis(self) -> Path:
        """로그 분석용 폴더를 두는 곳. 실행마다 허용한 파일만 복사해 만든다(runner/log_analysis.py)."""
        return self.work_root / "log-analysis"


@dataclass(frozen=True)
class Settings:
    """Codex를 실행하는 조건. 모델과 effort는 블록마다 정하므로 여기에 없다."""

    # 블록 하나의 제한 시간(초). 20분(사용자 결정 2026-12-16: 15분에서 늘림. 응답이 느린 시간대에 Sol medium 구현이 11분 반까지 갔다).
    timeout_seconds: int = 1200
    # Codex가 실행하는 명령의 권한 범위. workspace-write: 작업 폴더 안에서만 쓰기, 네트워크 차단.
    sandbox: str = "workspace-write"
    # Windows 전용. None이면 그 PC의 Codex 설정을 그대로 따른다.
    windows_sandbox: str | None = "unelevated"
    # None이면 PATH에서 찾는다. 직접 지정하려면 ["C:/.../codex.exe"]처럼 적는다.
    codex_command: tuple[str, ...] | None = None

    def validate(self) -> "Settings":
        if self.sandbox not in SANDBOX_MODES:
            raise ValueError(f"sandbox는 {', '.join(SANDBOX_MODES)} 중 하나여야 합니다: {self.sandbox!r}")
        if self.windows_sandbox is not None and self.windows_sandbox not in WINDOWS_SANDBOXES:
            raise ValueError(
                f"windows_sandbox는 {', '.join(WINDOWS_SANDBOXES)} 또는 null이어야 합니다: {self.windows_sandbox!r}"
            )
        if not isinstance(self.timeout_seconds, int) or not 10 <= self.timeout_seconds <= 3600:
            raise ValueError("timeout_seconds는 10~3600 사이의 정수여야 합니다.")
        return self

    def for_record(self) -> dict:
        """실행 기록에 남길 값."""
        return {
            "timeout_seconds": self.timeout_seconds,
            "sandbox": self.sandbox,
            "windows_sandbox": self.windows_sandbox if os.name == "nt" else None,
        }


def load_settings(paths: Paths) -> Settings:
    """settings.json이 있으면 그 값으로 기본값을 덮어쓴다."""
    settings = Settings()
    if paths.settings_file.exists():
        try:
            data = json.loads(paths.settings_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(f"settings.json을 읽을 수 없습니다: {error}") from None
        if not isinstance(data, dict):
            raise ValueError("settings.json은 { } 형태여야 합니다.")
        known = {name for name in Settings.__dataclass_fields__}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(f"settings.json에 모르는 항목이 있습니다: {', '.join(unknown)}")
        if data.get("codex_command") is not None:
            command = data["codex_command"]
            if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
                raise ValueError("codex_command는 문자열 목록이어야 합니다.")
            data["codex_command"] = tuple(command)
        settings = replace(settings, **data)
    return settings.validate()


class CodexNotFound(RuntimeError):
    """Codex 실행 파일을 찾지 못했다."""


def find_codex(
    explicit: tuple[str, ...] | None = None,
    *,
    which: Callable[[str], str | None] = shutil.which,
    os_name: str = os.name,
) -> list[str]:
    """Codex를 실행할 명령을 돌려준다. 설치 방법이 달라도 같은 방식으로 부를 수 있게 한다.

    - 설치 스크립트로 설치한 경우: codex.exe를 그대로 실행한다.
    - npm으로 설치한 경우: Windows에서는 codex.cmd(배치 파일)가 생긴다. 배치 파일을 거치면
      따옴표나 특수문자가 든 인자가 깨질 수 있으므로, 그 배치 파일이 하는 일(node로 codex.js 실행)을
      직접 한다.
    """
    if explicit:
        return list(explicit)
    found = which("codex")
    if not found:
        raise CodexNotFound(
            "Codex를 찾을 수 없습니다. Codex CLI가 설치되어 있고 PATH에 있는지 확인하세요."
        )
    path = Path(found)
    if os_name == "nt" and path.suffix.lower() in (".cmd", ".bat"):
        script = path.parent / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
        bundled_node = path.parent / "node.exe"
        node = str(bundled_node) if bundled_node.exists() else which("node")
        if script.exists() and node:
            return [node, str(script)]
    return [str(path)]
