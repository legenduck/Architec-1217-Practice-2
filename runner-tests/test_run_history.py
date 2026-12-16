"""실행 기록."""

from __future__ import annotations

from runner.config import Paths
from runner.run_history import list_runs, load_summary, save_summary


def test_summaries_are_saved_and_listed_in_time_order(paths: Paths) -> None:
    for run_id in ("20261203-100000-aaaa", "20261203-090000-bbbb"):
        folder = paths.run_history / run_id
        folder.mkdir(parents=True)
        save_summary(folder, {"id": run_id, "status": "completed"})
    assert load_summary(paths.run_history / "20261203-100000-aaaa") == {"id": "20261203-100000-aaaa", "status": "completed"}
    assert [run["id"] for run in list_runs(paths)] == ["20261203-090000-bbbb", "20261203-100000-aaaa"]
    assert not list((paths.run_history / "20261203-100000-aaaa").glob("*.tmp"))


def test_unreadable_summary_is_skipped(paths: Paths) -> None:
    folder = paths.run_history / "20261203-110000-cccc"
    folder.mkdir(parents=True)
    (folder / "summary.json").write_text("{ broken", encoding="utf-8")
    assert load_summary(folder) is None and list_runs(paths) == []
