"""token 숫자 넷: 새 입력, cache 재사용 입력, 출력, 호출 수.

입력 token 총량은 모델을 부를 때마다의 입력을 모두 더한 값이다. 호출마다 같은 앞부분(기본 안내,
지침, 지금까지의 대화)이 다시 들어가고 그 대부분은 cache로 처리된다. 그래서 총량 하나만 보면
"실제로 새로 읽힌 양"이 가려진다. 넷으로 나눠서 본다.

  새 입력            = 입력 총량 - cache 재사용 입력
  cache 재사용 입력  = 앞선 호출과 같아서 다시 계산하지 않은 입력
  출력               = 모델이 쓴 양
  호출 수            = 모델을 부른 횟수

앞의 셋은 실행 기록(events.jsonl)의 turn.completed에 있다. 호출 수는 거기에 없어서,
Codex가 남기는 세션 기록에서 이번 실행의 파일 하나만 찾아 읽는다.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path


def _count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))


def find_session_file(thread_id: str | None, home: Path | None = None) -> Path | None:
    """이번 실행의 세션 기록 파일. 다른 대화의 기록은 열지 않는다."""
    if not thread_id or not re.fullmatch(r"[0-9a-fA-F-]{8,64}", thread_id):
        return None
    sessions = (home or codex_home()) / "sessions"
    if not sessions.is_dir():
        return None
    found = list(sessions.glob(f"**/*{thread_id}*.jsonl"))
    return found[0] if len(found) == 1 else None


def read_session_calls(path: Path) -> list[dict] | None:
    """세션 기록에서 모델 호출마다의 token을 읽는다. 형식이 예상과 다르면 None."""
    calls: list[dict] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    previous_total = 0
    for line in lines:
        if '"token_count"' not in line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            return None
        payload = record.get("payload") if isinstance(record, dict) else None
        if not isinstance(payload, dict) or payload.get("type") != "token_count":
            continue
        info = payload.get("info")
        if not isinstance(info, dict):
            continue
        total = (info.get("total_token_usage") or {}).get("input_tokens")
        last = info.get("last_token_usage") or {}
        if _count(total) is None or total < previous_total:
            return None
        if total == previous_total:
            continue  # 같은 호출이 두 번 기록된 경우
        calls.append(
            {
                "input": _count(last.get("input_tokens")),
                "cached_input": _count(last.get("cached_input_tokens")),
                "cache_write": _count(last.get("cache_write_input_tokens")),
                "output": _count(last.get("output_tokens")),
                "input_so_far": total,
            }
        )
        previous_total = total
    return calls


def token_numbers(usage: dict | None, calls: list[dict] | None = None) -> dict:
    """실행 하나의 token 숫자. 알 수 없는 값은 추정하지 않고 None으로 둔다."""
    usage = usage if isinstance(usage, dict) else {}
    total_input = _count(usage.get("input_tokens"))
    cached = _count(usage.get("cached_input_tokens"))
    output = _count(usage.get("output_tokens"))
    numbers = {
        "new_input": total_input - cached if total_input is not None and cached is not None else None,
        "cached_input": cached,
        "output": output,
        "calls": None,
        "input_total": total_input,
        "reasoning_output": _count(usage.get("reasoning_output_tokens")),
        "per_call": [],
    }
    # 호출별 기록은 합계가 실행 기록과 맞을 때만 믿는다.
    if calls and total_input is not None and calls[-1]["input_so_far"] == total_input:
        numbers["calls"] = len(calls)
        numbers["per_call"] = [
            {
                "input": call["input"],
                "cached_input": call["cached_input"],
                "new_input": call["input"] - call["cached_input"]
                if call["input"] is not None and call["cached_input"] is not None
                else None,
                "cache_write": call.get("cache_write"),
                "output": call["output"],
            }
            for call in calls
        ]
    return numbers


def count_tokens(usage: dict | None, thread_id: str | None, home: Path | None = None) -> dict:
    session = find_session_file(thread_id, home)
    calls = read_session_calls(session) if session else None
    return token_numbers(usage, calls)


# ---------------------------------------------------------------------------
# 예상 비용
# ---------------------------------------------------------------------------

# 모델을 OpenAI API로 썼을 때의 표준(Standard) 요금. 1M token당 USD. 블록마다 그 블록의 모델 요금을 쓴다.
# 표에 없는 모델은 계산하지 않는다.
# 출처: https://developers.openai.com/api/docs/pricing , 모델 문서 (2026-12-07 확인)
# 한 호출의 입력이 272K token을 넘으면 그 호출 전체를 긴 context 요금으로 계산한다.
LONG_CONTEXT_INPUT = 272_000
PRICES = {
    "gpt-6.2-sol": {
        "short": {"input": 2.00, "cached_input": 0.10, "cache_write": 2.50, "output": 10.00},
        "long": {"input": 4.00, "cached_input": 0.20, "cache_write": 5.00, "output": 15.00},
    },
    "gpt-6.1-terra": {
        "short": {"input": 1.00, "cached_input": 0.05, "cache_write": 1.25, "output": 5.00},
        "long": {"input": 2.00, "cached_input": 0.10, "cache_write": 2.50, "output": 7.50},
    },
    "gpt-6-luna": {
        "short": {"input": 0.10, "cached_input": 0.01, "cache_write": 0.125, "output": 0.50},
        "long": {"input": 0.20, "cached_input": 0.02, "cache_write": 0.25, "output": 0.75},
    },
}


def estimated_cost(per_call: list[dict] | None, model: str | None) -> dict | None:
    """호출마다 입력 token을 새 입력, cache 읽기, cache 쓰기로 나눠 요금을 매기고, 출력 요금을 더한다.

    입력 token 하나는 세 요금 중 하나로만 계산된다(cache 쓰기는 덧붙는 요금이 아니다).
    출력 token에는 추론(reasoning) token이 들어 있다. 값이 빠진 호출이 있거나 요금을 모르는 모델이면
    어림하지 않고 None이다.
    """
    prices = PRICES.get(model or "")
    if not per_call or prices is None:
        return None
    total = 0.0
    long_calls = 0
    for call in per_call:
        given, cached, output = call.get("input"), call.get("cached_input"), call.get("output")
        if given is None or cached is None or output is None:
            return None
        written = call.get("cache_write") or 0  # 예전 기록에는 이 값이 없다
        is_long = given > LONG_CONTEXT_INPUT
        long_calls += is_long
        rates = prices["long" if is_long else "short"]
        total += (
            (given - cached - written) * rates["input"]
            + cached * rates["cached_input"]
            + written * rates["cache_write"]
            + output * rates["output"]
        ) / 1_000_000
    return {"usd": round(total, 4), "long_context_calls": long_calls}


# ---------------------------------------------------------------------------
# 누적 예상 크레딧
# ---------------------------------------------------------------------------

# Codex 크레딧 = 위의 달러 요금 × 25. 사용자가 준 값이다(2026-12-16: 입력과 출력 모두 1M token당 달러 단가 × 25).
CREDITS_PER_USD = 25


def spent(thread_id: str | None, model: str | None, home: Path | None = None) -> dict | None:
    """대화 하나가 지금까지 쓴 모델 호출 수와 환산 비용: {"usd", "calls"}. 모르면 None.

    Codex의 세션 기록에 남은 호출만으로 계산한다. 실행 기록의 합계(turn.completed)와 맞춰 보지 않으므로,
    끝내지 못한 대화(시간 초과, 중단, 실패)와 로그 분석 채팅처럼 합계가 없는 대화에도 쓸 수 있다.
    """
    session = find_session_file(thread_id, home)
    calls = read_session_calls(session) if session else None
    if not calls:
        return None
    cost = estimated_cost([{key: call[key] for key in ("input", "cached_input", "cache_write", "output")} for call in calls], model)
    return None if cost is None else {"usd": cost["usd"], "calls": len(calls)}
