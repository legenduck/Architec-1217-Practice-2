"""채점. 과제의 실제 테스트로, 일부러 틀리게 만든 프로그램을 채점해 본다."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import pytest

from runner.grade import classify, count_groups, entrypoint, grade

# 단계별 테스트 수(묶음별): 과제 tests/를 직접 센 값. 인계메모 5절의 134/73/55/37/37과 같다.
CHECKPOINT_1 = {"core": 10, "functionality": 119, "error": 5}
CHECKPOINT_2 = {"core": 5, "functionality": 64, "error": 4}


def program(folder: Path, source: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "logql.py").write_text(source, encoding="utf-8")
    return folder


def totals(result: dict) -> dict:
    return {name: group["total"] for name, group in result["groups"].items()}


@pytest.fixture
def failing(tmp_path: Path) -> Path:
    """언제나 종료 코드 1로 끝나는 프로그램. 출력을 보는 테스트는 모두 틀리고, 오류를 기대하는 테스트는 맞는다."""
    return program(tmp_path / "failing", "import sys\nsys.exit(1)\n")


def test_entrypoint_keeps_windows_paths_with_spaces_and_korean() -> None:
    """과제의 conftest.py는 --entrypoint를 shlex.split으로 나눈다. 역슬래시와 공백이 그대로면 경로가 깨진다."""
    value = entrypoint("C:\\Users\\홍 길동\\Practice_2\\.venv\\Scripts\\python.exe", Path("C:\\Users\\홍 길동\\run\\grading"))
    assert shlex.split(value) == [
        "C:/Users/홍 길동/Practice_2/.venv/Scripts/python.exe",
        "C:/Users/홍 길동/run/grading/logql.py",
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


def test_a_failing_program_is_graded_with_the_tests_of_that_checkpoint(failing: Path, tmp_path: Path) -> None:
    result = grade(failing, 1, tmp_path / "out")
    assert result["status"] == "failed"
    assert totals(result) == {**CHECKPOINT_1, "regression": 0}
    assert result["total"] == 134 and len(result["tests"]) == 134
    assert result["groups"]["core"]["passed"] == 0  # 출력을 봐야 하는 테스트
    assert result["groups"]["error"]["passed"] == 5  # 종료 코드만 보는 테스트
    failed = next(test for test in result["tests"] if test["status"] == "failed")
    assert failed["message"]
    # -vv: 기대 출력과 실제 출력의 차이를 줄이지 않는다.
    assert not any("Use -v to get more diff" in (test["message"] or "") for test in result["tests"])
    # 같은 내용이 파일로 남고, 채점 폴더는 지운다. 프로그램 폴더에는 아무것도 생기지 않는다.
    assert json.loads((tmp_path / "out" / "grade.json").read_text(encoding="utf-8")) == result
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["grade.json"]
    assert sorted(path.name for path in failing.iterdir()) == ["logql.py"]


def test_earlier_checkpoints_are_regression_and_later_ones_are_not_run(failing: Path, tmp_path: Path) -> None:
    result = grade(failing, 2, tmp_path / "out")
    assert totals(result) == {**CHECKPOINT_2, "regression": 134}
    assert {test["checkpoint"] for test in result["tests"]} == {"checkpoint_1", "checkpoint_2"}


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
    """원본 채점처럼 프로그램이 없어도 그대로 채점한다. 실행이 실패하므로 오류를 기대하는 테스트만 맞는다."""
    empty = tmp_path / "empty"
    empty.mkdir()
    result = grade(empty, 1, tmp_path / "out")
    assert result["status"] == "failed"
    assert result["groups"]["error"] == {"passed": 5, "total": 5}


def test_grading_that_cannot_run_is_an_error(failing: Path, tmp_path: Path) -> None:
    result = grade(failing, 1, tmp_path / "out", python="no-such-python-here")
    assert result["status"] == "error" and result["message"]
    assert result["groups"] is None
    assert (tmp_path / "out" / "grade.json").is_file()


@pytest.mark.parametrize("checkpoint", [0, 6, "1"])
def test_unknown_checkpoint_is_rejected(failing: Path, tmp_path: Path, checkpoint) -> None:
    with pytest.raises(ValueError):
        grade(failing, checkpoint, tmp_path / "out")
