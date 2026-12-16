"""token 숫자 넷과 예상 비용."""

from __future__ import annotations

import shutil
from pathlib import Path

from conftest import REAL_LOG

from runner.count_tokens import (
    LONG_CONTEXT_INPUT,
    count_tokens,
    estimated_cost,
    find_session_file,
    read_session_calls,
    spent,
    token_numbers,
)
from runner.read_codex_log import read_log

THREAD = "01a238ec-ec91-7920-a85e-c2cbb6057010"


def _home_with_session(tmp_path: Path) -> Path:
    folder = tmp_path / "home" / "sessions" / "2026" / "12" / "03"
    folder.mkdir(parents=True)
    shutil.copyfile(REAL_LOG / "session-token-counts.jsonl", folder / f"rollout-2026-12-03T07-43-00-{THREAD}.jsonl")
    return tmp_path / "home"


def test_real_run_splits_into_four_numbers(tmp_path: Path) -> None:
    log = read_log(REAL_LOG / "events.jsonl")
    numbers = count_tokens(log.usage, log.thread_id, _home_with_session(tmp_path))
    assert numbers["input_total"] == 315360
    assert numbers["new_input"] == 11232
    assert numbers["cached_input"] == 304128
    assert numbers["output"] == 871
    assert numbers["calls"] == 14
    assert len(numbers["per_call"]) == 14
    assert numbers["per_call"][0] == {"input": 21143, "cached_input": 13952, "new_input": 7191, "cache_write": 0, "output": 84}
    assert sum(call["input"] for call in numbers["per_call"]) == 315360


def test_without_a_session_file_the_call_count_is_unknown_not_guessed(tmp_path: Path) -> None:
    log = read_log(REAL_LOG / "events.jsonl")
    numbers = count_tokens(log.usage, log.thread_id, tmp_path / "empty-home")
    assert numbers["calls"] is None and numbers["per_call"] == []
    assert numbers["new_input"] == 11232


def test_per_call_records_are_ignored_when_they_do_not_add_up() -> None:
    calls = [{"input": 10, "cached_input": 0, "output": 1, "input_so_far": 10}]
    numbers = token_numbers({"input_tokens": 999, "cached_input_tokens": 0, "output_tokens": 1}, calls)
    assert numbers["calls"] is None


def test_missing_usage_stays_unknown() -> None:
    numbers = token_numbers(None)
    assert numbers["new_input"] is None and numbers["cached_input"] is None and numbers["output"] is None


def test_only_this_runs_session_file_is_opened(tmp_path: Path) -> None:
    home = _home_with_session(tmp_path)
    assert find_session_file(THREAD, home) is not None
    assert find_session_file("ffffffff-0000-0000-0000-000000000000", home) is None
    assert find_session_file("../../etc", home) is None
    assert find_session_file(None, home) is None


def test_unexpected_session_format_gives_up(tmp_path: Path) -> None:
    path = tmp_path / "rollout.jsonl"
    path.write_text('{"payload": {"type": "token_count", "info": {"total_token_usage": {"input_tokens": "many"}}}}\n')
    assert read_session_calls(path) is None


# ---------------------------------------------------------------------------
# 예상 비용 (API 표준 요금, 블록의 모델 기준)
# ---------------------------------------------------------------------------


def test_cost_of_a_real_run_for_each_model(tmp_path: Path) -> None:
    log = read_log(REAL_LOG / "events.jsonl")
    numbers = count_tokens(log.usage, log.thread_id, _home_with_session(tmp_path))
    # 새 입력 11,232 / cache 읽기 304,128 / 출력 871 (1M token당 요금)
    # gpt-6.2-sol: x $2 + x $0.10 + x $10
    assert estimated_cost(numbers["per_call"], "gpt-6.2-sol") == {"usd": 0.0616, "long_context_calls": 0}
    # gpt-6.1-terra: x $1 + x $0.05 + x $5
    assert estimated_cost(numbers["per_call"], "gpt-6.1-terra") == {"usd": 0.0308, "long_context_calls": 0}
    # gpt-6-luna: x $0.1 + x $0.01 + x $0.5
    assert estimated_cost(numbers["per_call"], "gpt-6-luna") == {"usd": 0.0046, "long_context_calls": 0}


def test_cache_write_is_priced_instead_of_new_input_not_on_top() -> None:
    # 입력 200K 중 100K는 cache 쓰기($1.25), 나머지 100K는 새 입력($1). 1M token당 요금.
    call = {"input": 200_000, "cached_input": 0, "cache_write": 100_000, "output": 0}
    assert estimated_cost([call], "gpt-6.1-terra")["usd"] == 0.225


def test_a_call_over_272k_is_priced_as_long_context_for_the_whole_call() -> None:
    short = {"input": LONG_CONTEXT_INPUT, "cached_input": 0, "output": 1_000_000}
    long = {"input": LONG_CONTEXT_INPUT + 1, "cached_input": 0, "output": 1_000_000}
    assert estimated_cost([short], "gpt-6.1-terra") == {"usd": round(0.272 * 1 + 5, 4), "long_context_calls": 0}
    assert estimated_cost([long], "gpt-6.1-terra") == {"usd": round(0.272001 * 2 + 7.5, 4), "long_context_calls": 1}


def test_cost_is_unknown_when_a_call_is_missing_numbers() -> None:
    assert estimated_cost([], "gpt-6-luna") is None
    assert estimated_cost(None, "gpt-6-luna") is None
    assert estimated_cost([{"input": 10, "cached_input": None, "output": 1}], "gpt-6-luna") is None
    # 요금표에 없는 모델은 계산하지 않는다
    assert estimated_cost([{"input": 10, "cached_input": 0, "output": 1}], "gpt-unknown") is None
    assert estimated_cost([{"input": 10, "cached_input": 0, "output": 1}], None) is None


def test_what_a_conversation_spent_is_read_from_its_session_record_alone(tmp_path: Path) -> None:
    """누적 예상 크레딧에 쓰는 값: 실행 기록의 합계 없이, 세션 기록에 남은 호출만으로 호출 수와 환산 비용을 낸다."""
    home = _home_with_session(tmp_path)
    used = spent(THREAD, "gpt-6.1-terra", home)
    numbers = count_tokens(read_log(REAL_LOG / "events.jsonl").usage, THREAD, home)
    assert used == {"usd": estimated_cost(numbers["per_call"], "gpt-6.1-terra")["usd"], "calls": 14}
    assert spent(THREAD, "gpt-6.1-terra", tmp_path / "empty-home") is None  # 세션 기록이 없으면 모른다
    assert spent(THREAD, "모르는 모델", home) is None  # 요금을 모르는 모델은 계산하지 않는다
    assert spent(None, "gpt-6.1-terra", home) is None
