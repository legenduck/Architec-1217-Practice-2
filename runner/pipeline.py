"""파이프라인 하나를 처음부터 끝까지 실행한다: 블록을 차례로 → 최종 채점(1~5단계) → 저장.

블록
  P 계획    plan.md를 쓴다. 작업 폴더의 복사본에서 돌리고 plan.md만 가져온다. 그래서 코드는 바뀌지 않는다.
  I 구현    작업 폴더에서 코드를 고친다. 끝에 메시지.md를 쓴다.
  R 리뷰    review.md를 쓴다. P처럼 복사본에서 돌린다.
  T 테스트  Codex 없이 러너가 1~N단계 테스트로 채점한다. 다음 블록에는 통과 개수와 틀린 테스트의 이름을 넘긴다(실패 메시지는 넘기지 않는다).
            프로그램을 실행조차 못 했으면(main(argv)가 없음 등) 그 이유도 한 줄 넘긴다.
P·I·R은 블록마다 새 Codex 세션이다. 이전 대화는 넘기지 않는다.
작업 폴더는 과제의 시작 파일(tasks/<과제>/starter: main(argv)의 빈 껍데기가 든 l2m.py)을 복사해 만든다.

선택 자료(이전 plan.md, review.md, 테스트 결과)는 그 블록이 고른 것만 준다.
plan.md와 review.md는 블록을 돌리는 동안만 작업 폴더에 두고 끝나면 뺀다. 고르지 않은 블록에는 보이지 않는다.
테스트 결과와 추가 요청은 프롬프트 안에 글로 넣는다.

블록이 실패하면(Codex 실행 실패, 시간 초과, P·R의 산출물 없음, 채점 오류) 남은 블록은 돌리지 않고
지금까지의 코드로 최종 채점을 한다. 사용자가 멈추면 남은 블록도 최종 채점도 하지 않는다.
I가 코드를 고치지 않은 것은 실패가 아니다.

명령줄에서 바로 쓸 수 있다:  python -m runner.pipeline <파이프라인.json>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator

from .block_prompt import NotReady, compose, load_texts, short_test_name
from .config import MAX_BLOCKS, MODELS, Paths, Settings, find_codex, load_settings
from .count_tokens import count_tokens, estimated_cost, spent
from .grade import CHECKPOINTS, grade
from .read_codex_log import read_log
from .run_codex import build_command, codex_version, run_codex
from .run_history import save_summary

KINDS = ("P", "I", "R", "T")
KIND_NAMES = {"P": "계획", "I": "구현", "R": "리뷰", "T": "테스트"}
# 블록마다 고를 수 있는 선택 자료와, 그 자료를 만드는 블록.
INPUTS = {"P": ("plan", "review", "test"), "I": ("plan", "review", "test"), "R": ("plan", "test"), "T": ()}
PRODUCERS = {"plan": "P", "review": "R", "test": "T"}
INPUT_FILES = {"plan": "plan.md", "review": "review.md"}
# 블록이 남기는 파일.
OUTPUTS = {"P": "plan.md", "I": "메시지.md", "R": "review.md"}
# 자료와 산출물 파일. 블록이 끝나면 작업 폴더에서 뺀다. 코드가 바뀌었는지 볼 때도 세지 않는다.
EXCHANGE_FILES = ("plan.md", "review.md", "메시지.md")
# 복사하거나 바뀜을 볼 때 빼는 것(실행하면서 생긴 찌꺼기). 실습 1과 같다.
# 과제 폴더 안의 시작 파일 폴더. 실행을 시작할 때 이 폴더를 복사해 작업 폴더를 만든다.
STARTER = "starter"
IGNORED_NAMES = ("__pycache__", ".pytest_cache", ".venv", ".mypy_cache", ".ruff_cache")
IGNORED = shutil.ignore_patterns(*IGNORED_NAMES, "*.pyc")
CODEX_KEYS = {"kind", "scope", "spec", "model", "effort", "inputs", "prompt"}
TEST_KEYS = {"kind", "scope"}
# 블록이 실패했다고 보는 상태. 이때는 남은 블록을 돌리지 않는다.
FAILED = ("error", "timeout", "codex-failed", "no-output")

BLOCK_MESSAGES = {
    "running": "실행 중입니다.",
    "completed": "끝났습니다.",
    "no-change": "Codex가 끝났지만 코드를 고치지 않았습니다.",
    "no-output": "Codex가 끝났지만 {file}을 남기지 않았습니다.",
    "codex-failed": "Codex가 작업을 끝내지 못했습니다.",
    "timeout": "제한 시간 안에 끝나지 않아 중단했습니다.",
    "stopped": "사용자가 중단했습니다.",
    "error": "Codex를 실행하지 못했습니다.",
}
RUN_MESSAGES = {
    "running": "실행 중입니다.",
    "completed": "모든 블록을 끝내고 최종 채점을 했습니다.",
    "block-failed": "{index}번째 블록에서 실패해 중단하고, 지금까지의 코드로 최종 채점을 했습니다.",
    "stopped": "사용자가 중단했습니다.",
}


@dataclass(frozen=True)
class Block:
    """블록 하나의 설정. T는 kind와 scope(테스트 범위)만 쓴다."""

    kind: str
    scope: int  # 작업 범위(P·I·R) 또는 테스트 범위(T): 1단계부터 몇 단계까지
    # 명세 공개 범위: 보여 줄 단계 번호들(예: (1, 2, 3), (3,)). 자유롭게 고르고, 작업 범위는 그중 가장 높은 단계를
    # 넘지 못한다(사용자 결정 2026-12-09). 예전 설정의 정수 N은 1~N단계로 읽는다.
    spec: tuple[int, ...] | None = None
    model: str | None = None
    effort: str | None = None
    inputs: tuple[str, ...] = ()
    prompt: str = ""  # 추가 요청

    def to_dict(self) -> dict:
        if self.kind == "T":
            return {"kind": "T", "scope": self.scope}
        return {
            "kind": self.kind,
            "scope": self.scope,
            "spec": list(self.spec),
            "model": self.model,
            "effort": self.effort,
            "inputs": list(self.inputs),
            "prompt": self.prompt,
        }


def _whole(value: object) -> bool:
    return type(value) is int


def parse_pipeline(data: object) -> list[Block]:
    """파이프라인 설정을 확인하고 블록 목록으로 바꾼다. 맞지 않으면 무엇이 틀렸는지 담아 ValueError."""
    if not isinstance(data, list) or not data:
        raise ValueError("파이프라인은 블록이 하나 이상 든 목록이어야 합니다.")
    if len(data) > MAX_BLOCKS:
        raise ValueError(f"블록은 {MAX_BLOCKS}개까지 넣을 수 있습니다: {len(data)}개")
    blocks: list[Block] = []
    for index, item in enumerate(data, 1):
        where = f"{index}번째 블록"
        if not isinstance(item, dict):
            raise ValueError(f"{where}의 형식이 올바르지 않습니다.")
        kind = item.get("kind")
        if kind not in KINDS:
            raise ValueError(f"{where}: 종류는 {', '.join(KINDS)} 중 하나여야 합니다: {kind!r}")
        unknown = sorted(set(item) - (TEST_KEYS if kind == "T" else CODEX_KEYS))
        if unknown:
            raise ValueError(f"{where}: 모르는 항목이 있습니다: {', '.join(unknown)}")
        scope = item.get("scope")
        if not _whole(scope) or not 1 <= scope <= CHECKPOINTS:
            raise ValueError(f"{where}: 범위는 1~{CHECKPOINTS} 사이의 정수여야 합니다: {scope!r}")
        if kind == "T":
            blocks.append(Block("T", scope))
            continue
        model, effort, spec = item.get("model"), item.get("effort"), item.get("spec")
        if model not in MODELS:
            raise ValueError(f"{where}: 모델은 {', '.join(MODELS)} 중 하나여야 합니다: {model!r}")
        if effort not in MODELS[model]:
            raise ValueError(f"{where}: {model}의 effort는 {', '.join(MODELS[model])} 중 하나여야 합니다: {effort!r}")
        if _whole(spec) and scope <= spec <= CHECKPOINTS:
            spec = list(range(1, spec + 1))
        if (
            not isinstance(spec, list)
            or not spec
            or not all(_whole(number) and 1 <= number <= CHECKPOINTS for number in spec)
            or len(set(spec)) != len(spec)
        ):
            raise ValueError(f"{where}: 명세 공개 범위는 1~{CHECKPOINTS} 단계 번호를 겹치지 않게 하나 이상 고른 목록이어야 합니다: {spec!r}")
        if scope > max(spec):
            raise ValueError(f"{where}: 작업 범위({scope}단계)는 보여 주는 명세의 가장 높은 단계({max(spec)}단계)를 넘을 수 없습니다.")
        spec = tuple(sorted(spec))
        inputs = item.get("inputs", [])
        if not isinstance(inputs, list) or not all(isinstance(name, str) for name in inputs) or len(set(inputs)) != len(inputs):
            raise ValueError(f"{where}: 받을 자료는 겹치지 않는 이름의 목록이어야 합니다: {inputs!r}")
        for name in inputs:
            if name not in INPUTS[kind]:
                raise ValueError(f"{where}: {KIND_NAMES[kind]} 블록은 {name}을(를) 받을 수 없습니다.")
            if not any(block.kind == PRODUCERS[name] for block in blocks):
                raise ValueError(f"{where}: {name}을(를) 만드는 {KIND_NAMES[PRODUCERS[name]]} 블록이 앞에 없습니다.")
        prompt = item.get("prompt", "")
        if not isinstance(prompt, str):
            raise ValueError(f"{where}: 추가 요청은 글이어야 합니다.")
        blocks.append(Block(kind, scope, spec, model, effort, tuple(inputs), prompt))
    return blocks


def new_run_id(now: datetime | None = None) -> str:
    """시간순으로 정렬되는 실행 ID."""
    moment = now or datetime.now()
    return moment.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def _code_files(folder: Path) -> Iterator[Path]:
    """코드로 보는 파일: 찌꺼기와 맨 위의 자료·산출물 파일을 뺀 전부."""
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(name for name in dirs if name not in IGNORED_NAMES)
        for name in sorted(files):
            path = Path(root) / name
            if name.endswith(".pyc") or (path.parent == folder and name in EXCHANGE_FILES):
                continue
            yield path


def code_digest(folder: Path) -> str:
    """코드가 바뀌었는지 알아보려고 내용 전체의 지문을 만든다."""
    digest = hashlib.sha256()
    for path in _code_files(folder):
        digest.update(path.relative_to(folder).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def _clear_exchange(folder: Path) -> None:
    for name in EXCHANGE_FILES:
        (folder / name).unlink(missing_ok=True)


def _codex_block(
    block: Block,
    block_folder: Path,
    workspace: Path,
    latest: dict,
    texts: dict,
    codex: list[str],
    settings: Settings,
    on_line: Callable[[str], None] | None,
    stop_event: threading.Event | None,
) -> dict:
    """P·I·R 블록 하나: 자료를 넣고 → Codex를 돌리고 → 산출물을 가져오고 → 자료를 뺀다."""
    output = OUTPUTS[block.kind]
    _clear_exchange(workspace)
    if block.kind == "I":
        where = workspace
    else:
        where = block_folder / "workspace"
        shutil.copytree(workspace, where, ignore=IGNORED)
    given: dict = {}
    for name in block.inputs:
        if name not in latest:
            raise RuntimeError(f"{name}이(가) 아직 없습니다.")  # 만드는 블록이 실패하면 여기까지 오지 않는다.
        if name in INPUT_FILES:
            shutil.copyfile(latest[name], where / INPUT_FILES[name])
            given[name] = True
        else:
            given[name] = latest[name]
    prompt = compose(texts, block.kind, block.scope, block.spec, given, block.prompt)
    (block_folder / "prompt.txt").write_text(prompt, encoding="utf-8")
    before = code_digest(workspace)

    events = block_folder / "events.jsonl"
    result = run_codex(
        build_command(codex, settings, where, block_folder / "last-message.txt", block.model, block.effort),
        prompt,
        where,
        events,
        block_folder / "codex-stderr.txt",
        settings.timeout_seconds,
        on_line=on_line,
        stop_event=stop_event,
    )
    log = read_log(events, where)
    if (where / output).is_file():
        shutil.copyfile(where / output, block_folder / output)
    if block.kind == "I":
        _clear_exchange(workspace)
    else:
        shutil.rmtree(where, ignore_errors=True)
    changed = code_digest(workspace) != before
    produced = (block_folder / output).is_file()

    if result.status == "start-failed":
        status = "error"
    elif result.status in ("timeout", "stopped"):
        status = result.status
    elif result.exit_code != 0 or not log.completed:
        status = "codex-failed"
    elif block.kind in ("P", "R") and not produced:
        status = "no-output"
    elif block.kind == "I" and not changed:
        status = "no-change"
    else:
        status = "completed"
    tokens = count_tokens(log.usage, log.thread_id)
    cost = estimated_cost(tokens["per_call"], block.model)
    # 누적 예상 크레딧에 쓰는 값. 끝난 작업은 위의 비용 그대로이고, 끝내지 못한 작업(시간 초과, 중단, 실패)은
    # 합계 기록이 없어 비용이 None이므로 세션 기록에 남은 호출만으로 계산한다. 모델을 부른 만큼은 크레딧이 나갔기 때문이다.
    used = {"usd": cost["usd"], "calls": tokens["calls"]} if cost else spent(log.thread_id, block.model)
    commands = log.commands
    file_changes = [step for step in log.steps if step.kind == "file_change"]
    return {
        "status": status,
        "status_message": BLOCK_MESSAGES[status].format(file=output),
        "elapsed_seconds": result.elapsed_seconds,
        "exit_code": result.exit_code,
        "error": result.error or log.error,
        "tokens": tokens,
        "cost": cost,
        "spent": used,
        "activity": {
            "steps": len(log.steps),
            "commands": len(commands),
            "failed_commands": sum(1 for step in commands if step.status == "failed"),
            "file_changes": len(file_changes),
            "failed_file_changes": sum(1 for step in file_changes if step.status == "failed"),
        },
        "output": output if produced else None,
        "code_changed": changed,
        "final_message": log.final_message,
    }


def program_problem(program: dict | None) -> str:
    """채점기가 프로그램의 main(argv)를 부를 수 없었던 이유 한 줄. 부를 수 있었으면 빈 글.

    불러오다 오류가 난 경우에는 Python이 낸 오류의 마지막 줄을 괄호에 붙인다(예: SyntaxError: invalid syntax)."""
    if not program or program.get("main"):
        return ""
    lines = [line.strip() for line in str(program.get("problem") or "").splitlines() if line.strip()]
    if not lines:
        return "main(argv)를 부를 수 없었습니다."
    return lines[0] if len(lines) == 1 else f"{lines[0]} ({lines[-1]})"


def test_record(result: dict, checkpoint: int) -> dict:
    """채점 결과에서 Codex에게 보여도 되는 것만 남긴다: 통과 개수(묶음별), 틀린 테스트의 짧은 이름과 그 단계,
    프로그램을 실행하지 못했다면 그 이유 한 줄. 실패 메시지에는 히든 테스트의 입력과 기대 출력이 찍혀 있어 넣지 않는다.

    테스트 작업이 다음 작업에 넘기는 것과, 로그 분석(runner/log_analysis.py)이 분석용 폴더에 넣는 것이 이 기준을 같이 쓴다."""
    failed = [
        {"name": short_test_name(item["name"]), "stage": int(re.sub(r"\D", "", str(item["checkpoint"])) or 0)}
        for item in result.get("tests") or []
        if item.get("status") not in ("passed", "skipped")
    ]
    test = {"checkpoint": checkpoint, **{key: result[key] for key in ("passed", "total", "groups")}, "failed": failed}
    problem = program_problem(result.get("program"))
    if problem:
        test["problem"] = problem
    return test


def _test_block(block: Block, block_folder: Path, workspace: Path, paths: Paths) -> dict:
    """T 블록: 1~N단계 테스트로 채점한다. 전체 결과는 block_folder/grade.json에 남는다."""
    started = time.monotonic()
    result = grade(workspace, block.scope, block_folder, task_dir=paths.task)
    elapsed = round(time.monotonic() - started, 1)
    if result["status"] == "error":
        return {"status": "error", "status_message": "채점하지 못했습니다.", "elapsed_seconds": elapsed, "error": result["message"], "test": None}
    return {"status": "completed", "status_message": BLOCK_MESSAGES["completed"], "elapsed_seconds": elapsed, "error": "", "test": test_record(result, block.scope)}


def _totals(records: list[dict]) -> dict:
    """Codex 블록의 token과 예상 비용을 더한다. 하나라도 모르는 값이 있으면 어림하지 않고 None이다."""
    codex = [record for record in records if record["kind"] != "T" and record["status"] != "running"]
    totals: dict = {}
    for key in ("input_total", "cached_input", "new_input", "output", "calls"):
        values = [(record.get("tokens") or {}).get(key) for record in codex]
        totals[key] = None if any(value is None for value in values) else sum(values)
    costs = [record.get("cost") for record in codex]
    totals["cost_usd"] = None if any(cost is None for cost in costs) else round(sum(cost["usd"] for cost in costs), 4)
    return totals


def run_pipeline(
    data: object,
    *,
    paths: Paths | None = None,
    settings: Settings | None = None,
    on_line: Callable[[str], None] | None = None,
    on_prepared: Callable[[Path], None] | None = None,
    stop_event: threading.Event | None = None,
) -> dict:
    """실행 결과 요약을 돌려준다. 같은 내용이 실행 폴더의 summary.json에 남는다.

    실행 폴더(run-history/<실행 ID>/):
      pipeline.json      이 실행의 블록 설정
      workspace/         작업 폴더(프로그램 코드). 과제의 시작 파일을 복사한 것에서 시작한다.
      blocks/NN-X/       블록마다: prompt.txt, events.jsonl, event-times.txt(이벤트가 도착한 때), codex-stderr.txt,
                         last-message.txt, 산출물(plan.md 등), T 블록이면 grade.json
      final/grade.json   최종 채점(1~5단계)
      summary.json       요약
    """
    paths = paths or Paths.for_root()
    settings = settings or load_settings(paths)
    blocks = parse_pipeline(data)
    # 실행 폴더를 만들기 전에 필요한 것부터 확인한다. 준비가 안 됐으면 흔적을 남기지 않는다.
    codex = find_codex(settings.codex_command) if any(block.kind != "T" for block in blocks) else None
    texts = load_texts(paths)

    run_id = new_run_id()
    folder = paths.run_history / run_id
    folder.mkdir(parents=True, exist_ok=False)
    workspace = folder / "workspace"
    # 작업 폴더는 과제의 시작 파일(tasks/<과제>/starter)을 복사해 만든다. 실행마다 새 복사본이라, 앞 실행에서 Codex가
    # 고친 코드가 다음 실행에 섞이지 않는다(실습 1이 주차 레포를 복사하는 것과 같다). 시작 파일에는 채점기가 부르는
    # 함수 main(argv)의 빈 껍데기가 있다.
    starter = paths.task / STARTER
    if starter.is_dir():
        shutil.copytree(starter, workspace, ignore=IGNORED)
    else:
        workspace.mkdir()
    setup = [block.to_dict() for block in blocks]
    (folder / "pipeline.json").write_text(json.dumps(setup, ensure_ascii=False, indent=2), encoding="utf-8")
    summary: dict = {
        "id": run_id,
        "status": "running",
        "status_message": RUN_MESSAGES["running"],
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "elapsed_seconds": None,
        "conditions": {**settings.for_record(), "codex_version": codex_version(codex) if codex else None},
        "pipeline": setup,
        "blocks": [],
        "failed_block": None,
        "final_grade": None,
        "totals": None,
    }
    save_summary(folder, summary)
    if on_prepared is not None:
        on_prepared(folder)

    started = time.monotonic()
    latest: dict = {}  # 지금까지 나온 자료: plan, review(파일 경로), test(통과 개수)
    status = "completed"
    for index, block in enumerate(blocks, 1):
        if stop_event is not None and stop_event.is_set():
            status = "stopped"
            break
        block_folder = folder / "blocks" / f"{index:02d}-{block.kind}"
        block_folder.mkdir(parents=True)
        record = {"index": index, **block.to_dict(), "status": "running", "status_message": BLOCK_MESSAGES["running"]}
        summary["blocks"].append(record)
        save_summary(folder, summary)
        if block.kind == "T":
            record.update(_test_block(block, block_folder, workspace, paths))
            if record["status"] == "completed":
                latest["test"] = record["test"]
        else:
            record.update(_codex_block(block, block_folder, workspace, latest, texts, codex, settings, on_line, stop_event))
            if block.kind in ("P", "R") and record["status"] == "completed":
                latest["plan" if block.kind == "P" else "review"] = block_folder / OUTPUTS[block.kind]
        save_summary(folder, summary)
        if record["status"] == "stopped":
            status = "stopped"
            break
        if record["status"] in FAILED:
            status = "block-failed"
            summary["failed_block"] = index
            break

    if status != "stopped":
        result = grade(workspace, CHECKPOINTS, folder / "final", task_dir=paths.task)
        summary["final_grade"] = {key: result[key] for key in ("status", "message", "passed", "total", "groups")}
    summary.update(
        status=status,
        status_message=RUN_MESSAGES[status].format(index=summary["failed_block"]),
        elapsed_seconds=round(time.monotonic() - started, 1),
        totals=_totals(summary["blocks"]),
    )
    save_summary(folder, summary)
    return summary


def _print_progress(line: str) -> None:
    """명령줄에서 실행할 때 진행 상황을 한 줄씩 보여 준다."""
    try:
        event = json.loads(line)
    except ValueError:
        return
    if event.get("type") != "item.completed":
        return
    item = event.get("item") or {}
    kind = item.get("type")
    mark = "x" if item.get("status") == "failed" else " "
    if kind == "command_execution":
        print(f"    [{mark}] 명령  {str(item.get('command'))[:110]}", flush=True)
    elif kind == "file_change":
        names = ", ".join(Path(str(change.get("path", ""))).name for change in item.get("changes") or [])
        print(f"    [{mark}] 파일  {names[:110]}", flush=True)
    elif kind == "agent_message":
        print(f"    [ ] 말    {str(item.get('text'))[:110]}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="파이프라인 하나를 실행한다.")
    parser.add_argument("pipeline", type=Path, help="블록 설정이 든 JSON 파일")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.pipeline.read_text(encoding="utf-8"))
        summary = run_pipeline(data, on_line=_print_progress)
    except (RuntimeError, ValueError, OSError, NotReady) as error:
        print(f"실행하지 못했습니다: {error}", file=sys.stderr)
        return 2
    print()
    print(f"실행 {summary['id']}: {summary['status_message']} ({summary['elapsed_seconds']}초)")
    for record in summary["blocks"]:
        extra = ""
        if record.get("test"):
            extra = f" 테스트 {record['test']['passed']}/{record['test']['total']}"
        elif record.get("cost"):
            extra = f" ${record['cost']['usd']:.4f}"
        print(f"  {record['index']:2d}. {record['kind']} {record['status_message']} ({record.get('elapsed_seconds')}초){extra}")
    final = summary.get("final_grade")
    if final:
        print(f"최종 채점: {final['passed']}/{final['total']} {final['groups']}")
    totals = summary.get("totals") or {}
    print(f"token: 입력 {totals.get('input_total')} / 출력 {totals.get('output')} / 예상 비용 ${totals.get('cost_usd')}")
    return 0 if summary["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
