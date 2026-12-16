"""채점. 과제의 실제 테스트로, 일부러 틀리게 만든 프로그램을 채점해 본다."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import pytest

from runner.grade import classify, count_groups, entrypoint, grade

# 단계별 테스트 수(묶음별): 과제 tests/에서 removed_tests.txt의 30개를 뺀 것을 직접 센 값.
# 단계별로 30/15/47/83/64개이고, 새로 넣은 31개(test_added_cases.py)는 5단계로 센다. 모두 270개(인계메모 6절).
# 오류를 기대하는 테스트(error)는 3개 모두 뺀 목록에 들어 있어서 남은 것이 없다.
CHECKPOINT_1 = {"core": 4, "functionality": 26, "error": 0}
CHECKPOINT_2 = {"core": 3, "functionality": 12, "error": 0}


def program(folder: Path, source: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "l2m.py").write_text(source, encoding="utf-8")
    return folder


def totals(result: dict) -> dict:
    return {name: group["total"] for name, group in result["groups"].items()}


@pytest.fixture
def failing(tmp_path: Path) -> Path:
    """언제나 종료 코드 1로 끝나는 프로그램. 결과 파일을 보는 테스트라서 모두 틀린다."""
    return program(tmp_path / "failing", "import sys\nsys.exit(1)\n")


def test_entrypoint_keeps_windows_paths_with_spaces_and_korean() -> None:
    """과제의 conftest.py는 --entrypoint를 shlex.split으로 나눈다. 역슬래시와 공백이 그대로면 경로가 깨진다."""
    value = entrypoint("C:\\Users\\홍 길동\\Practice_2\\.venv\\Scripts\\python.exe", Path("C:\\Users\\홍 길동\\run\\grading"))
    assert shlex.split(value) == [
        "C:/Users/홍 길동/Practice_2/.venv/Scripts/python.exe",
        "C:/Users/홍 길동/run/grading/l2m.py",
    ]


def test_groups_follow_the_original_rules() -> None:
    def entry(file: str, *keywords: str) -> dict:
        return {"nodeid": f".evaluation_tests/{file}::case", "outcome": "passed", "keywords": list(keywords)}

    groups = [
        classify(entry("test_checkpoint_1.py", "error"), 2)["group"],  # 이전 단계 파일은 표시와 상관없이 회귀
        classify(entry("test_checkpoint_2.py", "error", "functionality"), 2)["group"],
        classify(entry("test_checkpoint_2.py", "regression"), 2)["group"],
        classify(entry("test_checkpoint_2.py", "functionality"), 2)["group"],
        classify(entry("test_checkpoint_2.py", "parametrize"), 2)["group"],
    ]
    assert groups == ["regression", "error", "regression", "functionality", "core"]
    assert classify(entry("test_checkpoint_1.py"), 2)["checkpoint"] == "checkpoint_1"


def test_counts_follow_the_original_rules() -> None:
    """skipped와 xfailed는 세지 않고, xpassed는 통과, error와 모르는 결과는 실패로 센다."""
    outcomes = ["passed", "failed", "skipped", "xfailed", "xpassed", "error", "unknown"]
    results = [
        classify({"nodeid": ".evaluation_tests/test_checkpoint_1.py::case", "outcome": outcome}, 1) for outcome in outcomes
    ]
    assert count_groups(results)["core"] == {"passed": 2, "total": 5}


def test_failure_message_comes_from_the_failed_phase() -> None:
    entry = {
        "nodeid": ".evaluation_tests/test_checkpoint_1.py::case",
        "outcome": "error",
        "setup": {"outcome": "failed", "longrepr": "setup broke"},
        "call": {"outcome": "passed"},
    }
    assert classify(entry, 1)["message"] == "setup broke"
    entry["call"] = {"outcome": "failed", "longrepr": "call broke", "crash": {"message": "x"}}
    assert classify(entry, 1)["message"] == "call broke"
    assert classify({"nodeid": "x", "outcome": "passed", "call": {"outcome": "passed"}}, 1)["message"] is None


def test_the_time_of_a_test_is_the_sum_of_its_phases() -> None:
    entry = {"nodeid": "x", "outcome": "passed", "setup": {"duration": 0.001}, "call": {"duration": 0.25}, "teardown": {"duration": 0.002}}
    assert classify(entry, 1)["seconds"] == 0.253
    assert classify({"nodeid": "x", "outcome": "passed"}, 1)["seconds"] is None


def test_a_failing_program_is_graded_with_the_tests_of_that_checkpoint(failing: Path, tmp_path: Path) -> None:
    result = grade(failing, 1, tmp_path / "out")
    assert result["status"] == "failed"
    assert totals(result) == {**CHECKPOINT_1, "regression": 0}
    assert result["total"] == 30 and len(result["tests"]) == 30
    assert result["passed"] == 0 and result["groups"]["core"]["passed"] == 0  # 결과 파일을 봐야 하는 테스트
    failed = next(test for test in result["tests"] if test["status"] == "failed")
    assert failed["message"]
    # 결과 비교는 과제의 helpers.py 안에서 하지만, 틀린 이유에 무엇을 견줬는지가 남는다("AssertionError" 한마디가 아니다).
    assert any("assert " in line for line in failed["message"].splitlines() if line.startswith("E "))
    # 걸린 시간: 채점 전체와 테스트 하나하나.
    assert result["seconds"] > 0 and all(test["seconds"] > 0 for test in result["tests"])
    assert sum(test["seconds"] for test in result["tests"]) < result["seconds"]
    # -vv: 기대 출력과 실제 출력의 차이를 줄이지 않는다.
    assert not any("Use -v to get more diff" in (test["message"] or "") for test in result["tests"])
    # 같은 내용이 파일로 남고, 채점 폴더는 지운다. 프로그램 폴더에는 아무것도 생기지 않는다.
    assert json.loads((tmp_path / "out" / "grade.json").read_text(encoding="utf-8")) == result
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["grade.json"]
    assert sorted(path.name for path in failing.iterdir()) == ["l2m.py"]


def test_earlier_checkpoints_are_regression_and_later_ones_are_not_run(failing: Path, tmp_path: Path) -> None:
    result = grade(failing, 2, tmp_path / "out")
    assert totals(result) == {**CHECKPOINT_2, "regression": 30}
    assert {test["checkpoint"] for test in result["tests"]} == {"checkpoint_1", "checkpoint_2"}


def test_added_cases_count_as_stage_5_and_removed_tests_are_left_out(failing: Path, tmp_path: Path) -> None:
    """이름에 단계 번호가 없는 test_added_cases.py(31개)는 5단계 테스트로 센다. 1~4단계만 채점할 때는 들어가지 않는다.
    removed_tests.txt에 적힌 30개는 어느 범위에서도 채점하지 않는다."""
    four = grade(failing, 4, tmp_path / "four")
    assert four["total"] == 175 and not any("test_added_cases" in test["name"] for test in four["tests"])
    five = grade(failing, 5, tmp_path / "five")
    added = [test for test in five["tests"] if "test_added_cases" in test["name"]]
    assert five["total"] == 270 and len(added) == 31
    assert {test["checkpoint"] for test in added} == {"checkpoint_5"} and {test["group"] for test in added} == {"functionality"}
    assert sum(1 for test in five["tests"] if test["checkpoint"] == "checkpoint_5") == 64 + 31
    assert not any(test["name"].endswith("::test_default_output_path") for test in five["tests"])  # 뺀 테스트


def test_files_in_the_program_folder_cannot_change_the_grading(failing: Path, tmp_path: Path) -> None:
    """프로그램 폴더에 테스트 폴더, conftest.py, pytest 설정이 있어도 채점은 과제의 원본 테스트로 한다."""
    fake = failing / ".evaluation_tests"
    fake.mkdir()
    (fake / "test_checkpoint_1.py").write_text("def test_free_pass():\n    pass\n", encoding="utf-8")
    (failing / "conftest.py").write_text("raise RuntimeError('should not be loaded')\n", encoding="utf-8")
    (failing / "pytest.ini").write_text("[pytest]\naddopts = -k nothing\n", encoding="utf-8")
    result = grade(failing, 1, tmp_path / "out")
    assert totals(result) == {**CHECKPOINT_1, "regression": 0}
    assert result["groups"]["core"]["passed"] == 0


def test_a_missing_program_is_graded_not_an_error(tmp_path: Path) -> None:
    """원본 채점처럼 프로그램이 없어도 그대로 채점한다. 실행이 실패하므로 모든 테스트가 틀린다."""
    empty = tmp_path / "empty"
    empty.mkdir()
    result = grade(empty, 1, tmp_path / "out")
    assert result["status"] == "failed"
    assert result["passed"] == 0 and result["total"] == 30


def test_grading_that_cannot_run_is_an_error(failing: Path, tmp_path: Path) -> None:
    result = grade(failing, 1, tmp_path / "out", python="no-such-python-here")
    assert result["status"] == "error" and result["message"]
    assert result["groups"] is None
    assert (tmp_path / "out" / "grade.json").is_file()


@pytest.mark.parametrize("checkpoint", [0, 6, "1"])
def test_unknown_checkpoint_is_rejected(failing: Path, tmp_path: Path, checkpoint) -> None:
    with pytest.raises(ValueError):
        grade(failing, checkpoint, tmp_path / "out")
