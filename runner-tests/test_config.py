"""설정과 Codex 실행 파일 찾기."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from runner.config import MODELS, CodexNotFound, Paths, Settings, find_codex, load_settings


def test_exe_install_is_run_directly(tmp_path: Path) -> None:
    """설치 스크립트로 설치한 경우: codex.exe를 그대로 실행한다."""
    exe = tmp_path / "codex.exe"
    exe.touch()
    assert find_codex(which=lambda name: str(exe) if name == "codex" else None, os_name="nt") == [str(exe)]


def test_npm_install_runs_node_with_the_launcher_script(tmp_path: Path) -> None:
    """npm으로 설치한 경우: codex.cmd를 거치지 않고 node로 codex.js를 직접 실행한다."""
    cmd = tmp_path / "codex.cmd"
    cmd.touch()
    script = tmp_path / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
    script.parent.mkdir(parents=True)
    script.touch()
    found = {"codex": str(cmd), "node": "C:/Program Files/nodejs/node.exe"}
    assert find_codex(which=found.get, os_name="nt") == ["C:/Program Files/nodejs/node.exe", str(script)]


def test_npm_install_without_node_falls_back_to_the_cmd_file(tmp_path: Path) -> None:
    cmd = tmp_path / "codex.cmd"
    cmd.touch()
    assert find_codex(which={"codex": str(cmd)}.get, os_name="nt") == [str(cmd)]


def test_missing_codex_is_reported() -> None:
    with pytest.raises(CodexNotFound):
        find_codex(which=lambda name: None)


def test_explicit_command_wins() -> None:
    assert find_codex(("C:/tools/codex.exe",), which=lambda name: None) == ["C:/tools/codex.exe"]


def _paths_with_settings(tmp_path: Path, data: dict) -> Paths:
    (tmp_path / "settings.json").write_text(json.dumps(data), encoding="utf-8")
    return Paths.for_root(tmp_path)


def test_defaults_without_a_settings_file(tmp_path: Path) -> None:
    settings = load_settings(Paths.for_root(tmp_path))
    assert settings == Settings()
    assert settings.timeout_seconds == 1200  # 블록 하나의 제한 시간(20분)
    assert settings.sandbox == "workspace-write" and settings.windows_sandbox == "unelevated"


def test_settings_file_can_change_the_sandbox_and_timeout(tmp_path: Path) -> None:
    settings = load_settings(_paths_with_settings(tmp_path, {"windows_sandbox": None, "timeout_seconds": 600}))
    assert settings.windows_sandbox is None and settings.timeout_seconds == 600


@pytest.mark.parametrize(
    "data",
    [
        {"sandbox": "everything"},
        {"windows_sandbox": "admin"},
        {"timeout_seconds": 5},
        {"typo": 1},
        {"codex_command": "codex"},
        {"model": "gpt-6-luna"},  # 모델과 effort는 블록마다 정한다
    ],
)
def test_bad_settings_are_rejected(tmp_path: Path, data: dict) -> None:
    with pytest.raises(ValueError):
        load_settings(_paths_with_settings(tmp_path, data))


def test_models_are_the_three_for_this_practice() -> None:
    """Codex 0.173.0의 모델 목록에서 확인한 effort. Luna에는 ultra가 없다."""
    assert set(MODELS) == {"gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna"}
    assert "ultra" in MODELS["gpt-6.2-sol"] and "ultra" not in MODELS["gpt-6-luna"]
