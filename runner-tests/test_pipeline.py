"""파이프라인 하나를 끝까지 실행. 가짜 Codex와 과제의 실제 테스트로 실제 실행 경로를 탄다."""

from __future__ import annotations

import dataclasses
import json
import threading

import pytest

from runner.config import CodexNotFound, Paths, Settings
from runner.pipeline import Block, _test_block, parse_pipeline, program_problem, run_pipeline
from runner.run_history import load_summary


def codex(kind: str, scope: int = 1, spec: list[int] | None = None, inputs: list[str] | None = None, prompt: str = "") -> dict:
    return {"kind": kind, "scope": scope, "spec": spec if spec is not None else list(range(1, scope + 1)), "model": "gpt-6.1-terra", "effort": "medium", "inputs": inputs or [], "prompt": prompt}


def test(scope: int = 1) -> dict:
    return {"kind": "T", "scope": scope}


test.__test__ = False  # pytest가 시험 함수로 모으지 않게


# ---------------------------------------------------------------------------
# 설정 확인
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "하나 이상"),
        ([test()] * 21, "20개까지"),
        ([{"kind": "E", "scope": 1}], "종류"),
        ([{**codex("I"), "model": "gpt-5"}], "모델"),
        ([{**codex("I"), "model": "gpt-6-luna", "effort": "ultra"}], "effort"),
        ([codex("I", scope=3, spec=[1, 2])], "넘을 수 없습니다"),
        ([codex("I", scope=1, spec=[])], "명세 공개 범위"),
        ([codex("I", scope=1, spec=[1, 1])], "명세 공개 범위"),
        ([codex("I", scope=1, spec=[1, 6])], "명세 공개 범위"),
        ([codex("I", scope=3, spec=2)], "명세 공개 범위"),
        ([codex("I", scope=0)], "범위"),
        ([{**test(), "model": "gpt-6-luna"}], "모르는 항목"),
        ([codex("P"), codex("R", inputs=["review"])], "받을 수 없습니다"),
        ([codex("I", inputs=["plan"])], "앞에 없습니다"),
        ([codex("P"), codex("I", inputs=["plan", "plan"])], "겹치지 않는"),
        ([{**codex("I"), "prompt": 3}], "추가 요청"),
    ],
)
def test_bad_pipelines_are_rejected(data: list, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_pipeline(data)


def test_a_good_pipeline_is_accepted() -> None:
    blocks = parse_pipeline([codex("P"), codex("I", 2, [1, 2, 3], ["plan"]), test(2), codex("R", 2, [2], ["plan", "test"])] + [test()] * 16)
    assert len(blocks) == 20 and blocks[1].inputs == ("plan",) and blocks[2].scope == 2
    assert blocks[1].spec == (1, 2, 3) and blocks[3].spec == (2,)
    # 명세는 자유롭게: 작업 범위가 보여 준 가장 높은 단계 이하이기만 하면 된다.
    assert parse_pipeline([codex("I", 3, [3]), codex("P", 3, [1, 4]), codex("R", 1, [5])])[1].spec == (1, 4)


def test_spec_stages_are_sorted_and_an_old_whole_number_means_from_stage_1() -> None:
    old, picked = parse_pipeline([codex("I", 3, 4), codex("P", 3, [4, 3, 1])])
    assert old.spec == (1, 2, 3, 4) and picked.spec == (1, 3, 4)
    assert picked.to_dict()["spec"] == [1, 3, 4]


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------


def test_a_full_pipeline_runs_block_by_block_and_is_graded(paths: Paths, settings: Settings) -> None:
    pipeline = [
        codex("P", 1, [1, 2]),
        codex("I", 1, [1], ["plan"], prompt="빠르게"),
        test(1),
        codex("R", 1, [1], ["test"]),
        codex("I", 1, [1], ["review", "test"]),
    ]
    prepared = []
    summary = run_pipeline(pipeline, paths=paths, settings=settings, on_prepared=prepared.append)
    folder = paths.run_history / summary["id"]
    assert prepared == [folder]
    assert summary["status"] == "completed" and summary["failed_block"] is None
    assert [block["status"] for block in summary["blocks"]] == ["completed"] * 5
    assert [block["output"] for block in summary["blocks"] if block["kind"] != "T"] == ["plan.md", "메시지.md", "review.md", "메시지.md"]
    # T는 통과 개수와 틀린 테스트의 이름을 남기고, 최종 채점은 1~5단계 전체다.
    tested = summary["blocks"][2]["test"]
    assert tested["total"] == 30 and len(tested["failed"]) == tested["total"] - tested["passed"]
    assert all(set(item) == {"name", "stage"} and item["stage"] == 1 for item in tested["failed"])
    assert summary["final_grade"]["total"] == 270 and summary["final_grade"]["status"] == "failed"
    assert (folder / "final" / "grade.json").is_file() and (folder / "blocks" / "03-T" / "grade.json").is_file()
    # 작업 폴더에는 코드만 남는다. P·R이 써 본 파일은 복사본에 있었으므로 남지 않는다.
    assert sorted(path.name for path in (folder / "workspace").iterdir()) == ["l2m.py"]
    # 산출물은 블록마다 따로 남는다.
    blocks = folder / "blocks"
    assert (blocks / "01-P" / "plan.md").is_file() and not (blocks / "01-P" / "workspace").exists()
    assert (blocks / "04-R" / "review.md").is_file()
    # 고른 자료만 보였다: 첫 I는 plan.md만, 둘째 I는 review.md만(테스트 결과는 글로 받는다).
    # l2m.py는 처음부터 있다: 작업 폴더는 과제의 시작 파일을 복사해 만든다.
    assert "보인 파일: l2m.py, plan.md" in (blocks / "02-I" / "메시지.md").read_text(encoding="utf-8")
    assert "보인 파일: l2m.py, review.md" in (blocks / "05-I" / "메시지.md").read_text(encoding="utf-8")
    assert "plan.md" not in (blocks / "04-R" / "review.md").read_text(encoding="utf-8")
    # 프롬프트: 명세는 공개 범위만큼, 테스트 결과는 개수만, 추가 요청은 그 블록에만.
    first = (blocks / "01-P" / "prompt.txt").read_text(encoding="utf-8")
    assert "## 2단계" in first and "## 3단계" not in first and "# 받은 자료" not in first
    review = (blocks / "04-R" / "prompt.txt").read_text(encoding="utf-8")
    assert "- 테스트 결과: 1단계 테스트에서" in review and "test_checkpoint" not in review
    assert "빠르게" in (blocks / "02-I" / "prompt.txt").read_text(encoding="utf-8") and "빠르게" not in review
    # token은 블록마다 재고 더한다. 가짜 Codex는 세션 기록이 없어 호출 수와 비용은 모른다(어림하지 않는다).
    assert summary["totals"]["input_total"] == 4000 and summary["totals"]["output"] == 200
    assert summary["totals"]["calls"] is None and summary["totals"]["cost_usd"] is None
    # 같은 내용이 파일로 남는다.
    assert load_summary(folder) == summary
    assert json.loads((folder / "pipeline.json").read_text(encoding="utf-8")) == summary["pipeline"]


def test_plan_and_review_cannot_change_the_code(paths: Paths, settings: Settings) -> None:
    summary = run_pipeline([codex("I"), codex("P"), codex("R")], paths=paths, settings=settings)
    assert [block["code_changed"] for block in summary["blocks"]] == [True, False, False]
    workspace = paths.run_history / summary["id"] / "workspace"
    assert sorted(path.name for path in workspace.iterdir()) == ["l2m.py"]


def test_a_failed_block_stops_the_rest_but_the_code_is_still_graded(paths, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "fail")
    monkeypatch.setenv("FAKE_CODEX_ONLY", "R")
    summary = run_pipeline([codex("I"), codex("R"), codex("I")], paths=paths, settings=settings)
    assert summary["status"] == "block-failed" and summary["failed_block"] == 2
    assert "2번째 블록에서 실패" in summary["status_message"]
    assert [block["status"] for block in summary["blocks"]] == ["completed", "codex-failed"]
    assert summary["blocks"][1]["error"] == "가짜 실패"
    assert summary["final_grade"]["total"] == 270


def test_plan_without_its_file_is_a_failure(paths, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "no-output")
    summary = run_pipeline([codex("P"), codex("I")], paths=paths, settings=settings)
    assert summary["status"] == "block-failed"
    assert summary["blocks"][0]["status"] == "no-output" and "plan.md" in summary["blocks"][0]["status_message"]
    assert len(summary["blocks"]) == 1


def test_an_implementation_that_changes_nothing_is_not_a_failure(paths, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "no-output")
    monkeypatch.setenv("FAKE_CODEX_ONLY", "I")
    summary = run_pipeline([codex("I"), test()], paths=paths, settings=settings)
    assert summary["status"] == "completed"
    assert [block["status"] for block in summary["blocks"]] == ["no-change", "completed"]
    assert summary["blocks"][0]["output"] is None


def test_unreadable_output_is_a_failure(paths, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "garbage")
    summary = run_pipeline([codex("I")], paths=paths, settings=settings)
    assert summary["blocks"][0]["status"] == "codex-failed"


def test_time_limit_is_per_block(paths, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "slow")
    summary = run_pipeline([codex("I"), test()], paths=paths, settings=dataclasses.replace(settings, timeout_seconds=2))
    assert summary["status"] == "block-failed"
    assert summary["blocks"][0]["status"] == "timeout" and summary["blocks"][0]["elapsed_seconds"] < 30
    assert summary["blocks"][0]["activity"]["commands"] == 1  # 멈추기 전까지 한 일은 남는다
    assert summary["final_grade"] is not None


def test_the_learner_can_stop_a_run(paths, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "slow")
    stop = threading.Event()
    threading.Timer(1.0, stop.set).start()
    summary = run_pipeline([codex("I"), test()], paths=paths, settings=settings, stop_event=stop)
    assert summary["status"] == "stopped"
    assert [block["status"] for block in summary["blocks"]] == ["stopped"]
    assert summary["final_grade"] is None
    assert not (paths.run_history / summary["id"] / "final").exists()


def test_a_test_block_that_cannot_grade_is_a_failure(paths, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*args, **kwargs):
        return {"status": "error", "message": "채점 도구가 없습니다.", "passed": None, "total": None, "groups": None, "tests": []}

    monkeypatch.setattr("runner.pipeline.grade", broken)
    summary = run_pipeline([test(), codex("I")], paths=paths, settings=settings)
    assert summary["status"] == "block-failed" and summary["blocks"][0]["status"] == "error"
    assert summary["blocks"][0]["error"] == "채점 도구가 없습니다."
    assert len(summary["blocks"]) == 1


def test_missing_codex_is_reported_before_anything_is_created(paths: Paths, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")
    with pytest.raises(CodexNotFound):
        run_pipeline([codex("I")], paths=paths, settings=Settings())
    assert not paths.run_history.exists()


def test_a_codex_that_cannot_start_is_a_failure(paths: Paths) -> None:
    summary = run_pipeline([codex("I")], paths=paths, settings=Settings(codex_command=("no-such-program-here",)))
    assert summary["blocks"][0]["status"] == "error"
    assert "실행하지 못했습니다" in summary["blocks"][0]["error"]


def test_every_run_starts_from_a_fresh_copy_of_the_starter_file(paths: Paths, settings: Settings) -> None:
    """작업 폴더는 과제의 시작 파일을 복사해 만든다. Codex가 고치는 것은 복사본이고, 원본은 그대로다."""
    starter = paths.task / "starter" / "l2m.py"
    original = starter.read_text(encoding="utf-8")
    assert "def main(argv: list[str]) -> int:" in original and "sys.exit(main(sys.argv[1:]))" in original
    block = [{"kind": "I", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": [], "prompt": ""}]
    for _ in range(2):
        summary = run_pipeline(block, paths=paths, settings=settings)
        assert summary["status"] == "completed"
        # 가짜 Codex가 l2m.py를 고쳤다(시작 파일과 달라졌다).
        written = (paths.run_history / summary["id"] / "workspace" / "l2m.py").read_text(encoding="utf-8")
        assert written != original
    assert starter.read_text(encoding="utf-8") == original


def test_a_test_block_tells_the_next_block_why_the_program_could_not_run(paths: Paths, tmp_path) -> None:
    """프로그램에 main(argv)가 없으면 테스트 작업은 그대로 끝나고, 다음 작업에 넘길 결과에 그 이유가 담긴다."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "l2m.py").write_text("print('[]')\n", encoding="utf-8")
    record = _test_block(Block("T", 1), tmp_path / "block", workspace, paths)
    assert record["status"] == "completed"
    assert record["test"]["problem"] == "l2m.py에 main(argv) 함수가 없습니다."
    assert record["test"]["total"] == 30 and record["test"]["passed"] == 0
    # main이 있으면 이유는 없다(시작 파일: 부를 수는 있지만 아직 구현이 없다).
    starter = _test_block(Block("T", 1), tmp_path / "block-2", paths.task / "starter", paths)
    assert "problem" not in starter["test"]


def test_the_reason_is_one_line() -> None:
    assert program_problem(None) == "" and program_problem({"main": True, "problem": ""}) == ""
    assert program_problem({"main": False, "problem": "l2m.py에 main(argv) 함수가 없습니다."}) == "l2m.py에 main(argv) 함수가 없습니다."
    loading = "l2m.py를 불러오지 못했습니다.\nTraceback (most recent call last):\n  File \"l2m.py\", line 3\nSyntaxError: invalid syntax\n"
    assert program_problem({"main": False, "problem": loading}) == "l2m.py를 불러오지 못했습니다. (SyntaxError: invalid syntax)"


def test_reconnect_notices_do_not_stop_the_pipeline(paths: Paths, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """Codex가 다시 붙는다는 알림을 남기고도 일을 정상적으로 끝냈으면, 그 작업은 완료이고 다음 작업으로 간다.
    프록시를 거치는 교육장 PC에서는 Codex를 부를 때마다 이 알림이 왔고, 예전에는 첫 작업에서 실패로 멈췄다."""
    monkeypatch.setenv("FAKE_CODEX_MODE", "notice")
    blocks = [
        {"kind": "P", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": [], "prompt": ""},
        {"kind": "I", "scope": 1, "spec": [1], "model": "gpt-6-luna", "effort": "low", "inputs": ["plan"], "prompt": ""},
    ]
    summary = run_pipeline(blocks, paths=paths, settings=settings)
    assert summary["status"] == "completed" and summary["failed_block"] is None
    assert [block["status"] for block in summary["blocks"]] == ["completed", "completed"]
    assert [block["error"] for block in summary["blocks"]] == ["", ""]
    assert summary["final_grade"]["total"] == 270


def test_what_each_block_spent_is_recorded_even_when_it_did_not_finish(paths, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """누적 예상 크레딧에 쓰는 값(spent): 끝난 작업은 비용과 같고, 시간 초과로 끝난 작업은 비용은 모르지만 부른 만큼은 남는다."""
    monkeypatch.setenv("FAKE_CODEX_SESSIONS", "1")
    done = run_pipeline([codex("I"), test()], paths=paths, settings=settings)["blocks"][0]
    assert done["status"] == "completed" and done["cost"] is not None
    assert done["spent"] == {"usd": done["cost"]["usd"], "calls": 2}
    monkeypatch.setenv("FAKE_CODEX_MODE", "slow")
    cut = run_pipeline([codex("I"), test()], paths=paths, settings=dataclasses.replace(settings, timeout_seconds=2))["blocks"][0]
    assert cut["status"] == "timeout" and cut["cost"] is None
    assert cut["spent"]["calls"] == 1 and 0 < cut["spent"]["usd"] < done["spent"]["usd"]


def test_without_a_session_record_what_was_spent_is_unknown(paths, settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CODEX_MODE", "slow")
    cut = run_pipeline([codex("I"), test()], paths=paths, settings=dataclasses.replace(settings, timeout_seconds=2))["blocks"][0]
    assert cut["status"] == "timeout" and cut["spent"] is None
