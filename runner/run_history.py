"""실행 기록: 실행마다의 요약을 저장하고 다시 읽는다."""

from __future__ import annotations

import json
from pathlib import Path

from .config import Paths


def save_summary(run_folder: Path, summary: dict) -> None:
    """쓰는 도중에 읽혀도 깨진 파일이 보이지 않도록 임시 파일에 쓴 뒤 바꿔치기한다."""
    target = run_folder / "summary.json"
    temporary = run_folder / "summary.json.tmp"
    temporary.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(target)


def load_summary(run_folder: Path) -> dict | None:
    path = run_folder / "summary.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def list_runs(paths: Paths) -> list[dict]:
    """실행 기록 전부, 오래된 것부터. 실행 ID가 시각으로 시작하므로 이름순이 곧 시간순이다."""
    if not paths.run_history.is_dir():
        return []
    runs = []
    for folder in sorted(paths.run_history.iterdir()):
        if folder.is_dir():
            summary = load_summary(folder)
            if summary is not None:
                runs.append(summary)
    return runs
