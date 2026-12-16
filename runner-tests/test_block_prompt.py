"""블록에 보내는 글."""

from __future__ import annotations

import pytest

from runner.block_prompt import MAX_FAILED_NAMES, NotReady, compose, load_texts, range_text, results_text, short_test_name, stages_text
from runner.config import Paths

TEST = {
    "checkpoint": 2,
    "passed": 200,
    "total": 207,
    "groups": {
        "core": {"passed": 5, "total": 5},
        "functionality": {"passed": 60, "total": 64},
        "error": {"passed": 4, "total": 4},
        "regression": {"passed": 131, "total": 134},
    },
}


@pytest.fixture
def texts(paths: Paths) -> dict:
    return load_texts(paths)


def test_sections_come_in_order(texts: dict) -> None:
    prompt = compose(texts, "I", 2, [1, 2, 3], {"plan": True, "test": TEST}, "테스트는 빠르게 돌린다.")
    order = ["# 작업 환경", "# 과제", "# 역할 나누기", "# 맡은 역할: 구현", "# 작업 범위\n1~2단계", "# 받은 자료", "# 추가 요청", "# 명세 (1~3단계)"]
    positions = [prompt.index(part) for part in order]
    assert positions == sorted(positions)
    assert "100% 만족하도록" in prompt  # 벤치마크 문장은 구현 블록에만
    assert "테스트는 빠르게 돌린다." in prompt


def test_spec_is_given_up_to_its_range_with_placeholders_replaced(texts: dict) -> None:
    prompt = compose(texts, "P", 1, [1, 2], {})
    assert "## 1단계" in prompt and "## 2단계" in prompt and "## 3단계" not in prompt
    assert "# Basic LaTeX-to-Markdown Converter" in prompt and "# Enumerate and List Conversion" in prompt
    assert "# Macro Expansion and Command Processing" not in prompt
    assert "%%%" not in prompt and "You are building `l2m.py`" in prompt and "`python l2m.py INPUT_FILE [-o OUTPUT_FILE]`" in prompt


def test_only_the_chosen_stages_of_the_spec_are_given(texts: dict) -> None:
    prompt = compose(texts, "P", 3, [3], {})
    assert "# 명세 (3단계)" in prompt and "## 3단계" in prompt and "## 1단계" not in prompt and "## 2단계" not in prompt
    gap = compose(texts, "I", 4, [4, 1, 2], {})
    assert "# 명세 (1~2, 4단계)" in gap and gap.index("## 1단계") < gap.index("## 2단계") < gap.index("## 4단계") and "## 3단계" not in gap


def test_only_the_chosen_materials_are_mentioned(texts: dict) -> None:
    nothing = compose(texts, "R", 1, [1], {})
    assert "# 받은 자료" not in nothing and "# 추가 요청" not in nothing
    review = compose(texts, "I", 1, [1], {"review": True})
    assert "review.md: 이전 블록이 쓴 리뷰" in review and "plan.md:" not in review and "테스트 결과" not in review


def test_test_results_carry_counts() -> None:
    assert results_text(TEST) == "1~2단계 테스트에서 200/207개 통과 (core 5/5, functionality 60/64, error 4/4, regression 131/134)"
    first = {**TEST, "checkpoint": 1, "groups": {**TEST["groups"], "regression": {"passed": 0, "total": 0}}}
    assert "regression" not in results_text(first) and results_text(first).startswith("1단계 테스트")


def test_test_results_say_first_why_the_program_could_not_run() -> None:
    """프로그램을 실행조차 못 했으면(main(argv)가 없음 등) 그 이유가 맨 앞에 한 줄 들어간다. 없으면 들어가지 않는다."""
    text = results_text({**TEST, "problem": "l2m.py에 main(argv) 함수가 없습니다."})
    assert text.splitlines()[0] == "프로그램을 실행하지 못했습니다: l2m.py에 main(argv) 함수가 없습니다."
    assert text.splitlines()[1].startswith("1~2단계 테스트에서 200/207개 통과")
    assert "실행하지 못했습니다" not in results_text(TEST)


def test_test_results_name_the_failed_tests_by_stage_without_their_messages() -> None:
    assert short_test_name(".evaluation_tests/test_checkpoint_2.py::test_list_convert[enum_start]") == "enum_start"
    assert short_test_name(".evaluation_tests/test_checkpoint_1.py::test_explicit_output_path") == "explicit_output_path"
    assert short_test_name(".evaluation_tests/test_checkpoint_1.py::test_checkpoint_1_boolean_not_equal_true") == "boolean_not_equal_true"
    failed = [{"name": "boolean_not_equal_true", "stage": 1}, {"name": "24_avg_with_decimals", "stage": 2}, {"name": "09_numbers", "stage": 1}]
    text = results_text({**TEST, "failed": failed})
    assert text.split("\n")[1:] == [
        "  틀린 테스트 3개의 이름(무엇을 확인하는 테스트인지 나타낸다):",
        "  - 1단계: boolean_not_equal_true, 09_numbers",
        "  - 2단계: 24_avg_with_decimals",
    ]
    many = [{"name": f"case_{number}", "stage": 1} for number in range(MAX_FAILED_NAMES + 5)]
    assert results_text({**TEST, "failed": many}).endswith("  - 그 밖에 5개")


def test_range_text() -> None:
    assert [range_text(number) for number in (1, 3, 5)] == ["1단계", "1~3단계", "1~5단계"]
    assert [stages_text(stages) for stages in ([1], [1, 2, 3], [3], [1, 2, 4], [2, 4, 5])] == ["1단계", "1~3단계", "3단계", "1~2, 4단계", "2, 4~5단계"]


def test_missing_files_are_reported(tmp_path) -> None:
    with pytest.raises(NotReady):
        load_texts(Paths.for_root(tmp_path))
