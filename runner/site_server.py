"""로컬 사이트 서버: 화면을 띄우고, 작업 설계(파이프라인)를 저장·확인하고, 실행을 돌리고 진행을 넘긴다.

이 PC 안에서만 접속된다(127.0.0.1). 화면은 외부의 글꼴이나 스크립트를 부르지 않는다.
바깥으로 나가는 연결은 하나뿐이다: 수강생이 리더보드에서 강사 PC의 주소를 넣었을 때 그 서버에 다녀온다(leaderboard.py).
뼈대와 실행 관리(시작·중단·진행)는 실습 1의 사이트 서버를 따른다.

실행:  python -m runner.site_server
       python -m runner.site_server --fake-codex   (모델을 부르지 않는 가짜 Codex로 화면을 확인할 때)
       python -m runner.site_server --demo <폴더>  (데모 모드: 그 폴더의 run-history 기록을 다시 보여 준다. 새 실행 없음)
"""

from __future__ import annotations

import argparse
import dataclasses
import io
import json
import math
import os
import re
import secrets
import socket
import sys
import threading
import time
import webbrowser
import zipfile
from dataclasses import dataclass, field
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .block_prompt import ROLE_FILES
from .block_prompt import NotReady, load_texts, role_texts
from .config import MAX_BLOCKS, MODELS, CodexNotFound, Paths, Settings, load_settings
from .count_tokens import CREDITS_PER_USD, PRICES, estimated_cost, find_session_file, read_session_calls, spent
from . import leaderboard
from .grade import CHECKPOINTS
from .log_analysis import EFFORT as ANALYSIS_EFFORT
from .log_analysis import MODEL as ANALYSIS_MODEL
from .log_analysis import SESSIONS_FOLDER as ANALYSIS_SESSIONS
from .log_analysis import AnalysisBusy, AnalysisError, AnalysisSession, import_text, open_window, saved_sessions, start_session
from .pipeline import BLOCK_MESSAGES, INPUTS, KIND_NAMES, OUTPUTS, PRODUCERS, RUN_MESSAGES, parse_pipeline, run_pipeline
from .read_codex_log import read_log
from .run_history import list_runs, load_summary

PRACTICE = {"title": "실습 2: 효율적인 AI 협업 개발 파이프라인 설계"}
# 화면에 보이는 모델 이름.
MODEL_NAMES = {"gpt-6.2-sol": "GPT-6.2-Sol", "gpt-6.1-terra": "GPT-6.1-Terra", "gpt-6-luna": "GPT-6-Luna"}
# 화면에서 고르지 않게 하는 추론 강도(사용자 지시, 2026-12-09: max 이상 제외). 러너는 Codex가 받는 값을 그대로 받는다.
HIDDEN_EFFORTS = ("max", "ultra")
# 작업 종류에 따라 화면에서 고르지 않게 하는 모델과 추론 강도의 조합(사용자 지시, 2026-12-16).
#   계획: Sol xhigh / 구현: 모든 모델의 xhigh와 Sol high / 리뷰: 모든 모델의 xhigh와 Sol high
# 윈도우 가상머신에서 잰 시간이 근거다: Sol high는 계획 3분 반~4분, 구현 8분~8분 반, 리뷰 5분 반~6분이었고,
# 구현의 xhigh는 Sol과 Luna가 그때의 제한 시간 15분을 넘겼다.
# HIDDEN_EFFORTS처럼 화면에서만 뺀다. 러너는 그대로 받는다.
HIDDEN_CHOICES: dict[str, dict[str, tuple[str, ...]]] = {
    "P": {"gpt-6.2-sol": ("xhigh",)},
    "I": {"gpt-6.2-sol": ("high", "xhigh"), "gpt-6.1-terra": ("xhigh",), "gpt-6-luna": ("xhigh",)},
    "R": {"gpt-6.2-sol": ("high", "xhigh"), "gpt-6.1-terra": ("xhigh",), "gpt-6-luna": ("xhigh",)},
}
# 새 블록의 모델과 effort. 모델은 가장 저렴한 Luna에서 시작한다(사용자 결정 2026-12-09: 기본이나 예시가 좋은 모델이면
# 다들 그것을 쓴다. 저렴한 모델에서 시작해 필요한 작업만 올리게 한다). medium은 실습 1과 사전 실험의 조건이다.
DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_EFFORT = "medium"
# 작업 설계의 처음 구성: 작업이 하나도 없는 빈 화면(사용자 결정 2026-12-09: 백지에서 시작한다. 튜토리얼도 빈 화면에서 쌓는다).
# 빈 구성은 실행할 수 없으므로 확인 결과는 "맞지 않음"이지만, 화면은 작업이 하나도 없을 때 그 문구를 보여 주지 않는다.
START_PIPELINE: list[dict] = []
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}
MAX_BODY = 2_000_000
RUN_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{4}\Z")
MAX_OUTPUT_CHARS = 4000  # 화면에 보내는 명령 출력의 길이. 전체는 블록 폴더의 events.jsonl에서 본다.
MAX_FAILURES = 50  # 결과 화면에 보내는 틀린 테스트 수. 전체는 실행 폴더의 final/grade.json에서 본다.
# 실행 폴더를 내려받을 때 빼는 것: 프로그램을 실행하며 생긴 찌꺼기.
ARCHIVE_SKIPPED = ("__pycache__", ".pytest_cache")
# --fake-codex: 모델을 부르지 않는 가짜 Codex(러너 테스트의 것). 사건 사이에 쉬어서 화면으로 진행을 볼 수 있게 한다.
FAKE_CODEX = Path(__file__).resolve().parents[1] / "runner-tests" / "fake_codex.py"
FAKE_CODEX_DELAY = "0.6"


# 로그 분석은 끝난 실행에만, 파이프라인이 돌지 않을 때만 쓴다(사용자 결정 2026-12-16).
# Codex 둘이 같이 돌 때 파이프라인이 얼마나 느려지는지 잰 적이 없고, 작업의 제한 시간은 하나만 돌 때의 값으로 정했다.
ANALYSIS_WHILE_RUNNING = "파이프라인이 실행 중일 때는 로그 분석을 사용할 수 없습니다. 실행이 완료된 후에 이용해 주세요."
# 시작할 때의 확인(start.py)에서 이 PC의 Codex로는 쓸 수 없다고 나온 경우. 실습은 그대로 진행한다.
ANALYSIS_NO_CHAT = "이 PC의 Codex에서는 로그 분석 대화를 사용할 수 없습니다."
ANALYSIS_NO_WINDOW = "이 PC의 Codex에서는 ‘cmd 창에서 Codex 열기’를 사용할 수 없습니다."
DEMO_NO_ANALYSIS = "데모 페이지에서는 로그 분석을 사용할 수 없습니다."


class Busy(RuntimeError):
    """이미 실행 중이다."""


@dataclass
class LiveRun:
    """지금 돌고 있는 실행(실습 1과 같은 모양). 진행은 실행 폴더의 기록 파일에서 읽는다."""

    stop: threading.Event = field(default_factory=threading.Event)
    prepared: threading.Event = field(default_factory=threading.Event)
    done: threading.Event = field(default_factory=threading.Event)
    folder: Path | None = None
    summary: dict | None = None
    error: str = ""
    started: float = field(default_factory=time.monotonic)


class Practice:
    """서버가 들고 있는 실습 상태."""

    allow_any_host = False  # 데모 모드만 True

    def __init__(self, paths: Paths, settings: Settings | None = None, analysis_problems: dict | None = None) -> None:
        self.paths = paths
        self.settings = settings  # None이면 실행할 때 settings.json을 읽는다
        # 시작할 때 확인한 결과: {"chat": 대화 칸을 못 쓰는 이유, "window": cmd 창을 못 쓰는 이유}. 빈 글이면 쓸 수 있다.
        # 확인하지 않고 띄운 경우(사이트만 직접 실행)에는 둘 다 쓸 수 있는 것으로 본다.
        self.analysis_problems = {"chat": "", "window": "", **(analysis_problems or {})}
        self.lock = threading.Lock()
        self.live: LiveRun | None = None
        self.analysis_session: AnalysisSession | None = None  # 로그 분석 대화. 한 번에 하나만 둔다

    @property
    def draft_file(self) -> Path:
        """수강생이 짜고 있는 파이프라인. 실행 기록과 같은 곳(work_root)에 둔다."""
        return self.paths.work_root / "my-pipeline" / "pipeline.json"

    def roles(self) -> dict:
        """작업 종류마다 늘 들어가는 역할 글(prompts/roles.md + role-*.md). 화면의 "기본 역할 지침 보기"가 보여 준다.

        Codex에 보내는 글과 같은 것을 보여 준다."""
        try:
            return role_texts(self.paths)
        except NotReady:
            return {kind: "" for kind in ROLE_FILES}

    def spec(self) -> dict:
        """소개 페이지에서 보여 주는 요구사항 전문(단계마다). 맨 앞의 벤치마크 표식 주석은 화면에 내지 않는다."""
        texts = load_texts(self.paths)["specs"]
        return {"stages": [{"stage": number, "text": re.sub(r"\A\s*<!--.*?-->\s*", "", texts[number], flags=re.S)} for number in sorted(texts)]}

    def state(self) -> dict:
        models = []
        for model, efforts in MODELS.items():
            short = PRICES[model]["short"]
            models.append(
                {
                    "id": model,
                    "name": MODEL_NAMES[model],
                    "efforts": [effort for effort in efforts if effort not in HIDDEN_EFFORTS],
                    # 1M token당 USD. 화면에서 모델을 고를 때 함께 보여 준다.
                    "price": {"input": short["input"], "cached_input": short["cached_input"], "output": short["output"]},
                }
            )
        return {
            "practice": PRACTICE,
            "checkpoints": CHECKPOINTS,
            "max_blocks": MAX_BLOCKS,
            "kinds": {kind: {"name": name, "output": OUTPUTS.get(kind)} for kind, name in KIND_NAMES.items()},
            "inputs": {kind: list(names) for kind, names in INPUTS.items()},
            "producers": PRODUCERS,
            "models": models,
            "hidden_choices": {kind: {model: list(efforts) for model, efforts in choices.items()} for kind, choices in HIDDEN_CHOICES.items()},
            "defaults": {"model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT},
            # 결과 화면의 로그 분석: 분석에 쓰는 모델과 추론 강도, 그리고 Codex 창 열기를 쓸 수 있는지(Windows에서만).
            # chat: 대화 칸을 쓸 수 있는지(못 쓰면 chat_problem에 이유). window: cmd 창 열기를 쓸 수 있는지.
            "analysis": {
                "model": MODEL_NAMES[ANALYSIS_MODEL],
                "effort": ANALYSIS_EFFORT,
                "chat": not self.analysis_problems["chat"],
                "chat_problem": self.analysis_problems["chat"],
                "window": os.name == "nt" and not self.analysis_problems["window"],
            },
            "start_pipeline": START_PIPELINE,
            "roles": self.roles(),
            "running": self.running_id(),
        }

    @staticmethod
    def check(blocks: object) -> dict:
        """러너가 실행 전에 하는 것과 같은 확인. 맞지 않으면 첫 문제를 돌려준다."""
        try:
            parse_pipeline(blocks)
        except ValueError as error:
            return {"ok": False, "error": str(error)}
        return {"ok": True, "error": ""}

    def pipeline(self) -> dict:
        try:
            blocks = json.loads(self.draft_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            blocks = None
        if not isinstance(blocks, list):
            return {"blocks": START_PIPELINE, "saved": False, **self.check(START_PIPELINE)}
        return {"blocks": blocks, "saved": True, **self.check(blocks)}

    def save_pipeline(self, blocks: list) -> dict:
        """맞지 않는 구성도 저장한다(고치는 중일 수 있다). 확인 결과를 함께 돌려준다."""
        with self.lock:
            target = self.draft_file
            target.parent.mkdir(parents=True, exist_ok=True)
            # 쓰다가 꺼져도 앞서 저장한 것이 깨지지 않게, 다 쓴 다음에 바꿔 놓는다.
            draft = target.with_suffix(".tmp")
            draft.write_text(json.dumps(blocks, ensure_ascii=False, indent=2), encoding="utf-8")
            draft.replace(target)
        return {"saved": True, **self.check(blocks)}

    def reset_pipeline(self) -> dict:
        with self.lock:
            self.draft_file.unlink(missing_ok=True)
        return self.pipeline()

    # -- 실행 (실습 1의 방식: 한 번에 하나, 뒤에서 돌고 화면은 1초마다 묻는다) --------------

    def running_id(self) -> str | None:
        live = self.live
        if live is not None and live.folder is not None and not live.done.is_set():
            return live.folder.name
        return None

    def start(self, blocks: object) -> str:
        """실행을 시작하고 실행 ID를 돌려준다. 파이프라인은 뒤에서 계속 돈다."""
        check = self.check(blocks)
        if not check["ok"]:
            raise ValueError(check["error"])
        settings = self.settings or load_settings(self.paths)
        with self.lock:
            if self.live is not None and not self.live.done.is_set():
                raise Busy("이미 실행 중입니다. 끝난 뒤에 다시 실행하세요.")
            live = LiveRun()
            self.live = live
        self.analysis_close()  # 새 실행을 시작하면 열려 있던 로그 분석 대화는 끝낸다

        def on_prepared(folder: Path) -> None:
            live.folder = folder
            live.prepared.set()

        def work() -> None:
            try:
                live.summary = run_pipeline(blocks, paths=self.paths, settings=settings, on_prepared=on_prepared, stop_event=live.stop)
            except Exception as error:  # 화면에 이유를 보여 준다.
                live.error = str(error) or error.__class__.__name__
            finally:
                live.prepared.set()
                live.done.set()

        threading.Thread(target=work, daemon=True, name="practice-run").start()
        live.prepared.wait(timeout=60)
        if live.folder is None:
            raise RuntimeError(live.error or "실행을 준비하지 못했습니다.")
        return live.folder.name

    def stop(self) -> bool:
        live = self.live
        if live is None or live.done.is_set():
            return False
        live.stop.set()
        return True

    def wait(self, timeout: float | None = None) -> None:
        """테스트용: 지금 실행이 끝날 때까지 기다린다."""
        live = self.live
        if live is not None:
            live.done.wait(timeout)

    def _patched(self, summary: dict) -> dict:
        """서버가 꺼져서 끝맺지 못한 실행을 '실행 중'으로 보이지 않게 한다."""
        if summary.get("status") == "running" and summary.get("id") != self.running_id():
            summary = {**summary, "status": "stopped", "status_message": "끝맺지 못하고 중단된 실행입니다."}
        return summary

    def runs(self) -> list[dict]:
        return [self._patched(summary) for summary in list_runs(self.paths)]

    # -- 리더보드(강사 PC의 서버). 주소와 이름은 화면이 기억했다가 요청마다 보낸다 --

    def board(self, host: object, port: object, name: object) -> dict:
        return leaderboard.fetch(host, port, name)

    def board_upload(self, host: object, port: object, name: object, run_id: object) -> dict:
        summary = load_summary(self._run_folder(str(run_id)))
        if summary is None:
            raise KeyError(run_id)
        return leaderboard.upload(host, port, name, self._patched(summary))

    def _run_folder(self, run_id: str) -> Path:
        if not RUN_ID.fullmatch(run_id):
            raise KeyError(run_id)
        folder = self.paths.run_history / run_id
        if not folder.is_dir():
            raise KeyError(run_id)
        return folder

    # -- 로그 분석: 끝난 실행의 기록을 Codex에게 읽히고 질문한다(runner/log_analysis.py) --

    def _pipeline_busy(self) -> bool:
        """파이프라인이 돌고 있는가(준비 중인 때도 포함한다)."""
        live = self.live
        return live is not None and not live.done.is_set()

    def analysis(self, run_id: str) -> dict:
        """화면이 주기적으로 묻는 것: 이 실행의 분석 대화가 지금 어떤 모습인지. 대화가 없으면 state가 "none"이다."""
        self._run_folder(run_id)
        session = self.analysis_session
        if session is None or session.run_id != run_id:
            return {"run": run_id, "state": "none", "error": "", "messages": []}
        return session.snapshot()

    def analysis_ask(self, run_id: str, text: object = None) -> dict:
        """이 실행의 분석 대화가 없으면 연다(분석용 폴더를 만들고 Codex를 띄운다). text가 있으면 질문으로 보낸다.

        답을 기다리지 않고 바로 돌아온다. 다른 실행의 대화가 열려 있었으면 그것은 끝낸다."""
        if text is not None and not isinstance(text, str):
            raise ValueError("질문은 글이어야 합니다.")
        session = self._analysis_for(run_id)
        if text is not None:
            session.ask(text)
        return session.snapshot()

    def _analysis_for(self, run_id: str) -> AnalysisSession:
        """이 실행의 분석 대화. 없으면 연다. 다른 실행의 대화가 열려 있었으면 그것은 끝낸다."""
        folder = self._run_folder(run_id)
        if self.analysis_problems["chat"]:
            raise AnalysisError(f"{ANALYSIS_NO_CHAT} ({self.analysis_problems['chat']})")
        if self._pipeline_busy():
            raise Busy(ANALYSIS_WHILE_RUNNING)
        settings = self.settings or load_settings(self.paths)
        old = None
        with self.lock:
            session = self.analysis_session
            if session is not None and session.run_id != run_id:
                old, session = session, None
            if session is None:
                session = self.analysis_session = start_session(self.paths, settings, run_id, folder)
        if old is not None:
            old.close()
        return session

    def _run_names(self) -> dict[str, str]:
        """실행 ID → 화면에서 부르는 이름("실행 1"). 화면의 누적 비교가 붙이는 번호와 같다: 실행 기록의 순서."""
        return {summary.get("id"): f"실행 {order}" for order, summary in enumerate(list_runs(self.paths), 1)}

    def _session_label(self, run_id: str, number: int, names: dict[str, str]) -> str:
        return f"{names.get(run_id, run_id)}의 {number}번째 대화"

    def analysis_sessions(self) -> dict:
        """저장해 둔 분석 대화의 목록(대화 칸의 "이전 대화 불러오기"). 지금 열려 있는 대화 자신은 뺀다."""
        names = self._run_names()
        live = self.analysis_session
        current = (live.run_id, live.number) if live is not None else None
        sessions = []
        for item in saved_sessions(self.paths):
            if item["run"] not in names or (item["run"], item["number"]) == current:
                continue
            sessions.append({**item, "run_name": names[item["run"]], "label": self._session_label(item["run"], item["number"], names)})
        return {"sessions": sessions}

    def _run_facts(self, run_id: str) -> list[str]:
        """불러오는 대화가 어느 실행의 것인지 알리는 줄들: 구성, 최종 채점, 시간, 비용."""
        summary = load_summary(self._run_folder(run_id)) or {}
        steps = []
        for block in summary.get("pipeline") or []:
            name = KIND_NAMES.get(block.get("kind"), str(block.get("kind")))
            steps.append(f"{name}(1~{block.get('scope')}단계)" if block.get("kind") == "T" else f"{name}({MODEL_NAMES.get(block.get('model'), block.get('model'))}, {block.get('effort')})")
        facts = [f"- 실행 ID: {run_id}", f"- 작업 구성: {' → '.join(steps) or '알 수 없음'}"]
        grade = summary.get("final_grade") or {}
        if grade.get("passed") is not None:
            facts.append(f"- 최종 채점: {grade['passed']} / {grade['total']}")
        if summary.get("elapsed_seconds") is not None:
            facts.append(f"- 경과 시간: {round(summary['elapsed_seconds'])}초")
        cost = (summary.get("totals") or {}).get("cost_usd")
        if cost is not None:
            facts.append(f"- 환산 비용: ${cost:.3f}")
        return facts

    def analysis_import(self, run_id: str, source_run: object, number: object) -> dict:
        """저장해 둔 대화 하나를 이 실행의 분석 대화에 넣는다. 그 대화의 질문과 답의 글을 메시지 하나로 Codex에 보낸다."""
        if not isinstance(source_run, str) or type(number) is not int:
            raise ValueError("불러올 대화가 올바르지 않습니다.")
        names = self._run_names()
        label = self._session_label(source_run, number, names)
        facts = self._run_facts(source_run)  # 실행 ID가 올바른지도 여기서 확인된다(없는 실행이면 찾을 수 없음)
        text, questions = import_text(self.paths, source_run, number, label, facts)
        session = self._analysis_for(run_id)
        session.ask(text, imported={"run": source_run, "number": number, "label": label, "questions": questions})
        return session.snapshot()

    def analysis_close(self) -> bool:
        """열려 있는 분석 대화를 끝낸다(Codex도 끝낸다)."""
        with self.lock:
            session, self.analysis_session = self.analysis_session, None
        if session is None:
            return False
        session.close()
        return True

    # -- 누적 예상 크레딧: 이 실습 폴더에서 모델을 부른 만큼(파이프라인의 작업들과 로그 분석 채팅). cmd 창의 Codex는 세지 않는다 --

    def usage(self) -> dict:
        """화면 오른쪽 위의 "누적 예상 크레딧". 기록에 남은 사용량을 모두 더해 달러로 내고, 크레딧(달러 × 25)으로 바꾼다.

        더하는 것: 실행 기록의 Codex 작업마다의 사용량(끝내지 못한 작업도 포함), 지금 돌고 있는 작업이 지금까지 쓴 것,
        저장된 로그 분석 대화마다의 사용량, 지금 열려 있는 대화가 지금까지 쓴 것. 사용량을 모르는 것은 더하지 않고 개수만 센다."""
        usd = 0.0
        unknown = 0
        for summary in list_runs(self.paths):
            for record in summary.get("blocks") or []:
                if record.get("kind") == "T" or record.get("status") == "running":
                    continue
                used = record.get("spent") or record.get("cost")  # 예전 기록에는 spent가 없다
                if used:
                    usd += used["usd"]
                else:
                    unknown += 1
        usd += self._running_block_usd() or 0.0
        # 로그 분석 채팅. 열려 있는 대화는 저장된 파일보다 지금 값이 새것이므로, 그 파일은 건너뛰고 지금 값을 더한다.
        live = self.analysis_session
        live_file = (self.paths.log_analysis / live.run_id / ANALYSIS_SESSIONS / f"{live.number}.json") if live is not None and live.number is not None else None
        files = sorted(self.paths.log_analysis.glob(f"*/{ANALYSIS_SESSIONS}/*.json")) if self.paths.log_analysis.is_dir() else []
        for path in files:
            if path == live_file:
                continue
            try:
                used = json.loads(path.read_text(encoding="utf-8")).get("spent")
            except (OSError, ValueError, AttributeError):
                continue
            if used:
                usd += used["usd"]
            else:
                unknown += 1
        if live is not None:
            used = live.spent()
            if used:
                usd += used["usd"]
        return {"usd": round(usd, 4), "credits": round(usd * CREDITS_PER_USD, 2), "unknown": unknown}

    def _running_block_usd(self) -> float | None:
        """지금 돌고 있는 Codex 작업이 지금까지 쓴 환산 비용. 돌고 있는 것이 없거나 모르면 None."""
        live = self.live
        # 실행을 막 시작해 실행 폴더가 아직 만들어지지 않은 동안에는 folder가 None이다. 그때는 쓴 것이 없다.
        folder = live.folder if live is not None else None
        if folder is None or live.done.is_set():
            return None
        current = next((record for record in (load_summary(folder) or {}).get("blocks") or [] if record.get("status") == "running"), None)
        if current is None or current.get("kind") == "T":
            return None
        events = folder / "blocks" / f"{current['index']:02d}-{current['kind']}" / "events.jsonl"
        used = spent(read_log(events).thread_id, current.get("model")) if events.is_file() else None
        return used["usd"] if used else None

    def analysis_window(self, run_id: str) -> dict:
        """대화 칸이 안 될 때: 눈에 보이는 창에서 대화형 Codex를 연다."""
        folder = self._run_folder(run_id)
        if self.analysis_problems["window"]:
            raise AnalysisError(f"{ANALYSIS_NO_WINDOW} ({self.analysis_problems['window']})")
        if self._pipeline_busy():
            raise Busy(ANALYSIS_WHILE_RUNNING)
        open_window(self.paths, self.settings or load_settings(self.paths), run_id, folder)
        return {"opened": True}

    def run_archive(self, run_id: str) -> tuple[str, bytes]:
        """결과 화면의 "이 실행의 로그 다운로드": 실행 폴더 전체를 ZIP 하나로 묶는다. (파일 이름, 내용)

        들어가는 것: 작업 설계, 요약, 작업마다의 요청문과 Codex 기록, 채점 결과, 만든 코드(작업 폴더).
        """
        folder = self._run_folder(run_id)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(folder.rglob("*")):
                inside = path.relative_to(folder)
                if path.is_symlink() or not path.is_file() or any(part in ARCHIVE_SKIPPED for part in inside.parts):
                    continue
                archive.write(path, f"{run_id}/{inside.as_posix()}")
        return f"practice2-run-{run_id}.zip", buffer.getvalue()

    def logs_archive(self) -> tuple[str, bytes]:
        """결과 화면 오른쪽 위의 "전체 로그 파일 다운로드": 이 PC의 실행 기록 전부를 ZIP 하나로 묶는다. (파일 이름, 내용)

        들어가는 것: 실행마다의 폴더(run-history/<실행 ID>/: 작업 설계, 요약, 작업마다의 요청문과 Codex 기록, 채점 결과, 만든 코드)와,
        그 실행의 로그 분석 대화를 저장한 것(log-analysis/<실행 ID>/sessions/). 분석용 폴더(실행 기록의 사본)는 넣지 않는다."""
        buffer = io.BytesIO()
        runs = sorted(folder for folder in self.paths.run_history.iterdir() if folder.is_dir() and RUN_ID.fullmatch(folder.name)) if self.paths.run_history.is_dir() else []
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for folder in runs:
                for path in sorted(folder.rglob("*")):
                    inside = path.relative_to(folder)
                    if path.is_symlink() or not path.is_file() or any(part in ARCHIVE_SKIPPED for part in inside.parts):
                        continue
                    archive.write(path, f"run-history/{folder.name}/{inside.as_posix()}")
                sessions = self.paths.log_analysis / folder.name / ANALYSIS_SESSIONS
                for path in sorted(sessions.glob("*.json")) if sessions.is_dir() else []:
                    archive.write(path, f"log-analysis/{folder.name}/{ANALYSIS_SESSIONS}/{path.name}")
        return f"practice2-logs-{time.strftime('%Y%m%d-%H%M%S')}.zip", buffer.getvalue()

    def run_detail(self, run_id: str, after: int = 0) -> dict:
        """실행 화면이 1초마다 묻는 것. 블록마다의 Codex 기록(blocks/NN-X/events.jsonl)을 이어 붙여
        실행 전체에서 몇 번째 일인지(index)와 어느 블록의 일인지(block)를 붙인다. after보다 뒤의 일만 보낸다."""
        folder = self._run_folder(run_id)
        live = self.live
        running = live is not None and live.folder == folder and not live.done.is_set()
        summary = load_summary(folder) or {"id": run_id, "status": "running", "status_message": "준비 중입니다."}
        steps: list[dict] = []
        count = 0
        live_thread = None
        live_index = None  # 기록이 있는 마지막 블록. 돌고 있는 블록과 같을 때만 그 세션을 따라 읽는다
        blocks_dir = folder / "blocks"
        for block_folder in sorted(blocks_dir.iterdir()) if blocks_dir.is_dir() else []:
            events = block_folder / "events.jsonl"
            if not events.is_file():
                continue
            where = block_folder / "workspace" if (block_folder / "workspace").is_dir() else folder / "workspace"
            log = read_log(events, where)
            live_thread = log.thread_id
            live_index = int(block_folder.name.split("-")[0])
            for step in log.steps:
                count += 1
                if count <= after:
                    continue
                data = step.to_dict()
                data.update(index=count, block=int(block_folder.name.split("-")[0]), output_chars=len(step.output), output=step.output[:MAX_OUTPUT_CHARS])
                steps.append(data)
        records = summary.get("blocks") or []
        current = next((record for record in records if record.get("status") == "running"), None) if running else None
        now = self._live_block(current, live_thread if current and current["index"] == live_index else None)
        return {
            "summary": self._patched(summary),
            "running": running,
            "pipeline": summary.get("pipeline") or [],
            "blocks": records,
            "steps": steps,
            "step_count": count,
            "elapsed": round(time.monotonic() - live.started, 1) if running else summary.get("elapsed_seconds"),
            "tokens": self._tokens_so_far(records, now),
            "cost_usd": self._cost_so_far(records, now),
            "live_block": {key: now[key] for key in ("index", "cost_usd")} if now else None,
            # 끝난 실행의 최종 채점에서 틀린 테스트(결과 화면의 "채점에서 틀린 것")
            **({} if running else self._final_failures(folder)),
        }

    @staticmethod
    def _final_failures(folder: Path) -> dict:
        try:
            tests = json.loads((folder / "final" / "grade.json").read_text(encoding="utf-8")).get("tests") or []
        except (OSError, ValueError, AttributeError):
            return {"final_failures": [], "final_failed_count": None}
        failed = [{key: test.get(key) for key in ("name", "checkpoint", "group", "message")} for test in tests if test.get("status") not in ("passed", "skipped")]
        return {"final_failures": failed[:MAX_FAILURES], "final_failed_count": len(failed)}

    @staticmethod
    def _live_block(record: dict | None, thread_id: str | None) -> dict | None:
        """돌고 있는 Codex 블록의 지금까지 token과 환산 비용. Codex의 세션 기록을 따라 읽는다. 모르면 None."""
        if record is None or record.get("kind") == "T":
            return None
        session = find_session_file(thread_id) if thread_id else None
        calls = read_session_calls(session) if session else None
        if not calls:
            return {"index": record["index"], "calls": None, "cost_usd": None}
        per_call = [{key: call[key] for key in ("input", "cached_input", "cache_write", "output")} for call in calls]
        cost = estimated_cost(per_call, record.get("model"))
        return {"index": record["index"], "calls": calls, "cost_usd": cost["usd"] if cost else None}

    @staticmethod
    def _tokens_so_far(records: list[dict], live: dict | None) -> dict | None:
        """끝난 Codex 블록의 token을 더하고, 돌고 있는 블록은 세션 기록에서 읽은 것을 더한다. 아무것도 모르면 None."""
        keys = ("calls", "input_total", "cached_input", "new_input", "output")
        totals = dict.fromkeys(keys, 0)
        known = False
        for record in records:
            tokens = record.get("tokens") or {}
            if record.get("kind") == "T" or record.get("status") == "running" or tokens.get("input_total") is None:
                continue
            known = True
            for key in keys:
                totals[key] += tokens.get(key) or 0
        calls = (live or {}).get("calls")
        if calls:
            known = True
            cached = sum(call["cached_input"] or 0 for call in calls)
            totals["calls"] += len(calls)
            totals["input_total"] += calls[-1]["input_so_far"]
            totals["cached_input"] += cached
            totals["new_input"] += calls[-1]["input_so_far"] - cached
            totals["output"] += sum(call["output"] or 0 for call in calls)
        return totals if known else None

    @staticmethod
    def _cost_so_far(records: list[dict], live: dict | None) -> float | None:
        """끝난 Codex 블록의 환산 비용에 돌고 있는 블록의 것을 더한다. 하나라도 모르면 어림하지 않고 None(러너의 _totals와 같은 규칙)."""
        total = 0.0
        for record in records:
            if record.get("kind") == "T" or record.get("status") == "running":
                continue
            cost = record.get("cost")
            if not cost:
                return None
            total += cost["usd"]
        if live is not None:
            if live["cost_usd"] is None:
                return None
            total += live["cost_usd"]
        return round(total, 4)


# ---------------------------------------------------------------------------
# 데모 모드 (실습 1의 데모 모드를 가져와, 구성을 자유롭게 짜는 실습 2에 맞췄다)
# ---------------------------------------------------------------------------

DEMO_COOKIE = "practice2_demo"
DEMO_SPEED = 10
DEMO_VISITOR_LIMIT = 5000
DEMO_MAX_DRAFT = 64_000  # 방문자 한 명이 서버 메모리에 둘 수 있는 구성의 크기(JSON 글자 수)
DEMO_NOTICE = "이 페이지는 데모입니다. 실제로 테스트한 결과를 리플레이해 보여 주는 사이트입니다."
DEMO_NO_RUN = "데모에서는 목록에 있는 구성만 실행할 수 있습니다."
DEMO_NO_BOARD = "데모 페이지에서는 리더보드를 쓸 수 없습니다."


class DemoPractice(Practice):
    """데모 모드: Codex를 새로 실행하지 않고, 미리 돌려 둔 실행 기록을 방문자마다 빨리 감아 다시 보여 준다.

    - 기록이 있는 구성만 실행된다. 화면은 그 구성들을 목록으로 보여 주고, 고르면 작업 설계 화면에 놓는다.
    - "실행"을 누르면 그 구성의 기록을 speed배 빠르게, 실행 중인 것처럼 보여 준다.
    - 실행 목록과 결과에는 그 방문자가 실행한 기록만 보인다.
    - 방문자가 짜는 구성은 그 방문자의 메모리에만 둔다. 파일로 남기지 않고, 실행 기록 폴더는 읽기만 한다.
    - 리더보드는 쓰지 않는다(데모 서버는 바깥으로 나가는 연결을 만들지 않는다).
    - 화면은 Cloudflare 같은 다른 주소로 들어와도 열린다(같은 주소에서 온 요청인지만 확인한다).

    요청 처리부는 Practice 대신 방문자마다의 DemoVisitor를 부른다(make_handler의 _session).
    """

    allow_any_host = True

    def __init__(self, paths: Paths, settings: Settings | None = None, speed: int = DEMO_SPEED, clock=time.monotonic) -> None:
        super().__init__(paths, settings)
        self.speed = speed
        self.clock = clock
        self._visitors: dict[str, DemoVisitor] = {}
        self._visitors_lock = threading.Lock()
        self._steps: dict[str, dict[int, list[dict]]] = {}
        # 보여 줄 기록: 끝까지 돌고 최종 채점까지 한 실행. 구성이 같은 기록이 여럿이면 마지막 것을 쓴다.
        by_pipeline: dict[str, dict] = {}
        for summary in list_runs(paths):
            if summary.get("status") == "completed" and (summary.get("final_grade") or {}).get("passed") is not None:
                by_pipeline[json.dumps(summary.get("pipeline"), sort_keys=True)] = summary
        # 목록은 작업 수가 적은 구성부터, 같으면 실행한 순서대로.
        self.records: list[dict] = sorted(by_pipeline.values(), key=lambda summary: (len(summary["pipeline"]), summary["id"]))
        self.by_id: dict[str, dict] = {summary["id"]: summary for summary in self.records}

    def visitor(self, key: str) -> "DemoVisitor":
        with self._visitors_lock:
            visitor = self._visitors.get(key)
            if visitor is None:
                if len(self._visitors) >= DEMO_VISITOR_LIMIT:
                    oldest = min(self._visitors, key=lambda name: self._visitors[name].seen)
                    del self._visitors[oldest]
                visitor = self._visitors[key] = DemoVisitor(self)
            visitor.seen = self.clock()
            return visitor

    def match(self, blocks: object) -> dict | None:
        """이 구성과 똑같은 구성으로 돌린 기록. 없으면 None."""
        try:
            wanted = [block.to_dict() for block in parse_pipeline(blocks)]
        except ValueError:
            return None
        return next((summary for summary in self.records if summary["pipeline"] == wanted), None)

    def steps(self, run_id: str) -> dict[int, list[dict]]:
        """기록의 작업마다 Codex가 한 일(화면에 보내는 모양). 한 번 읽어 두고 다시 쓴다."""
        cached = self._steps.get(run_id)
        if cached is None:
            folder = self._run_folder(run_id)
            cached = {}
            blocks_dir = folder / "blocks"
            for block_folder in sorted(blocks_dir.iterdir()) if blocks_dir.is_dir() else []:
                events = block_folder / "events.jsonl"
                if not events.is_file():
                    continue
                where = block_folder / "workspace" if (block_folder / "workspace").is_dir() else folder / "workspace"
                items = []
                for step in read_log(events, where).steps:
                    data = step.to_dict()
                    data.update(output_chars=len(step.output), output=step.output[:MAX_OUTPUT_CHARS])
                    items.append(data)
                cached[int(block_folder.name.split("-")[0])] = items
            self._steps[run_id] = cached
        return cached


class DemoVisitor:
    """데모 방문자 한 명. 화면이 부르는 Practice의 기능을 이 방문자의 것으로 답한다.

    상태(짜고 있는 구성, 실행해 본 기록, 지금 다시 보여 주는 기록)는 서버 메모리에만 있고 파일로 남기지 않는다.
    """

    def __init__(self, demo: DemoPractice) -> None:
        self.demo = demo
        self.draft: list | None = None  # 짜고 있는 구성. None이면 아직 저장한 적이 없다
        self.revealed: list[str] = []  # "실행"해서 볼 수 있게 된 기록(실행한 순서)
        self.replay_id: str | None = None  # 지금 다시 보여 주는 기록
        self.replay_started = 0.0
        self.seen = 0.0

    # -- 화면에 처음 보내는 것 --

    def spec(self) -> dict:
        return self.demo.spec()

    def state(self) -> dict:
        data = self.demo.state()
        data["running"] = self.running_id()
        data["analysis"] = None  # 데모에는 로그 분석이 없다(Codex를 실행하지 않는다)
        data["demo"] = {
            "speed": self.demo.speed,
            "notice": DEMO_NOTICE,
            # 실행할 수 있는 구성(기록이 있는 구성). 화면이 목록으로 보여 주고, 고르면 그대로 놓는다.
            "presets": [{"id": summary["id"], "blocks": summary["pipeline"]} for summary in self.demo.records],
        }
        return data

    # -- 구성: 방문자 메모리에만 --

    def check(self, blocks: object) -> dict:
        """러너의 확인에 더해, 기록이 있는 구성인지 본다. 기록이 없으면 화면이 그 이유를 보여 주고 실행을 막는다."""
        result = Practice.check(blocks)
        if result["ok"] and self.demo.match(blocks) is None:
            return {"ok": False, "error": DEMO_NO_RUN}
        return result

    def pipeline(self) -> dict:
        blocks = START_PIPELINE if self.draft is None else self.draft
        return {"blocks": blocks, "saved": self.draft is not None, **self.check(blocks)}

    def save_pipeline(self, blocks: list) -> dict:
        if len(blocks) > MAX_BLOCKS or len(json.dumps(blocks, ensure_ascii=False)) > DEMO_MAX_DRAFT:
            raise ValueError("구성이 너무 큽니다.")
        self.draft = blocks
        return {"saved": True, **self.check(blocks)}

    def reset_pipeline(self) -> dict:
        self.draft = None
        return self.pipeline()

    # -- 실행: 기록을 다시 보여 준다 --

    def _replay_time(self) -> float | None:
        """다시 보여 주는 기록에서 지금이 몇 초 지점인지. 끝까지 보여 줬으면 None."""
        summary = self.demo.by_id.get(self.replay_id) if self.replay_id else None
        if summary is None:
            return None
        at = (self.demo.clock() - self.replay_started) * self.demo.speed
        if at >= max(float(summary.get("elapsed_seconds") or 0), 1.0):
            self.replay_id = None
            return None
        return at

    def running_id(self) -> str | None:
        return self.replay_id if self._replay_time() is not None else None

    def start(self, blocks: object) -> str:
        check = Practice.check(blocks)
        if not check["ok"]:
            raise ValueError(check["error"])
        summary = self.demo.match(blocks)
        if summary is None:
            raise NotReady(DEMO_NO_RUN)
        if self._replay_time() is not None:
            raise Busy("이미 실행 중입니다. 끝난 뒤에 다시 실행하세요.")
        if summary["id"] not in self.revealed:
            self.revealed.append(summary["id"])
        self.replay_id = summary["id"]
        self.replay_started = self.demo.clock()
        return summary["id"]

    def stop(self) -> bool:
        if self._replay_time() is None:
            return False
        self.replay_id = None  # 기록이라서, 멈추면 끝까지 돈 모습이 된다
        return True

    @staticmethod
    def _running_summary(summary: dict, records: list[dict]) -> dict:
        """실행 중일 때의 요약: 실제 실행이 도는 동안 남기는 것과 같은 모양(러너의 run_pipeline)."""
        keep = ("id", "started_at", "conditions", "pipeline")
        return {
            **{key: summary[key] for key in keep if key in summary},
            "status": "running",
            "status_message": RUN_MESSAGES["running"],
            "elapsed_seconds": None,
            "blocks": records,
            "failed_block": None,
            "final_grade": None,
            "totals": None,
        }

    def runs(self) -> list[dict]:
        replaying = self.running_id()
        shown = []
        for run_id in self.revealed:  # 기록을 만든 시각이 아니라 이 방문자가 실행한 순서로 보여 준다
            summary = self.demo.by_id.get(run_id)
            if summary is not None:
                shown.append(self._running_summary(summary, []) if run_id == replaying else summary)
        return shown

    def run_detail(self, run_id: str, after: int = 0) -> dict:
        if run_id not in self.revealed or run_id not in self.demo.by_id:
            raise KeyError(run_id)
        at = self._replay_time() if self.replay_id == run_id else None
        if at is None:
            return Practice.run_detail(self.demo, run_id, after)
        summary = self.demo.by_id[run_id]
        logs = self.demo.steps(run_id)
        records: list[dict] = []  # 그 시점까지 시작한 작업. 돌고 있는 작업은 실제 실행처럼 결과 없이 "실행 중"
        steps: list[dict] = []
        count = 0
        live = None
        started = 0.0
        for record in summary.get("blocks") or []:
            length = float(record.get("elapsed_seconds") or 0)
            done = at >= started + length
            share = 1.0 if done else (at - started) / length
            mine = logs.get(record["index"], [])
            for step in mine[: math.ceil(share * len(mine))]:
                count += 1
                if count > after:
                    steps.append({**step, "index": count, "block": record["index"]})
            if done:
                records.append(record)
                started += length
                continue
            records.append({"index": record["index"], **summary["pipeline"][record["index"] - 1], "status": "running", "status_message": BLOCK_MESSAGES["running"]})
            if record.get("kind") != "T":
                live = self._live(record, share)
            break
        return {
            "summary": self._running_summary(summary, records),
            "running": True,
            "pipeline": summary.get("pipeline") or [],
            "blocks": records,
            "steps": steps,
            "step_count": count,
            "elapsed": round(at, 1),
            "tokens": Practice._tokens_so_far(records, live),
            "cost_usd": Practice._cost_so_far(records, live),
            "live_block": {key: live[key] for key in ("index", "cost_usd")} if live else None,
        }

    @staticmethod
    def _live(record: dict, share: float) -> dict:
        """돌고 있는 것으로 보여 주는 작업의 그때까지 token과 환산 비용: 기록된 모델 호출 중 그 비율만큼."""
        per_call = (record.get("tokens") or {}).get("per_call") or []
        calls = []
        so_far = 0
        for call in per_call[: math.ceil(share * len(per_call))]:
            so_far += call.get("input") or 0
            calls.append({**call, "input_so_far": so_far})
        if not calls:
            return {"index": record["index"], "calls": None, "cost_usd": None}
        cost = estimated_cost([{key: call.get(key) for key in ("input", "cached_input", "cache_write", "output")} for call in calls], record.get("model"))
        return {"index": record["index"], "calls": calls, "cost_usd": cost["usd"] if cost else None}

    def run_archive(self, run_id: str) -> tuple[str, bytes]:
        raise KeyError(run_id)  # 데모에서는 기록을 내려받지 않는다

    def logs_archive(self) -> tuple[str, bytes]:
        raise KeyError("logs")  # 데모에서는 기록을 내려받지 않는다

    # -- 로그 분석: 쓰지 않는다(Codex를 실행하지 않는다) --

    def analysis(self, run_id: str) -> dict:
        raise NotReady(DEMO_NO_ANALYSIS)

    def analysis_ask(self, run_id: str, text: object = None) -> dict:
        raise NotReady(DEMO_NO_ANALYSIS)

    def analysis_close(self) -> bool:
        return False

    def analysis_sessions(self) -> dict:
        raise NotReady(DEMO_NO_ANALYSIS)

    def analysis_import(self, run_id: str, source_run: object, number: object) -> dict:
        raise NotReady(DEMO_NO_ANALYSIS)

    def analysis_window(self, run_id: str) -> dict:
        raise NotReady(DEMO_NO_ANALYSIS)

    @staticmethod
    def usage() -> dict:
        """데모는 기록을 다시 보여 줄 뿐 모델을 부르지 않는다. 누적 예상 크레딧을 보여 주지 않는다."""
        return {"usd": None, "credits": None, "unknown": 0}

    # -- 리더보드: 쓰지 않는다 --

    def board(self, host: object, port: object, name: object) -> dict:
        raise leaderboard.BoardError(DEMO_NO_BOARD)

    def board_upload(self, host: object, port: object, name: object, run_id: object) -> dict:
        raise leaderboard.BoardError(DEMO_NO_BOARD)


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


def make_handler(practice: Practice, site_dir: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "PracticeSite"
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args) -> None:  # 요청마다 터미널에 찍지 않는다.
            return

        def _send(self, status: int, body: bytes, content_type: str, headers: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if self._new_cookie:
                self.send_header("Set-Cookie", f"{DEMO_COOKIE}={self._new_cookie}; Path=/; HttpOnly; SameSite=Lax; Max-Age=604800")
                self._new_cookie = None
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: object, status: int = 200) -> None:
            self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _error(self, status: int, message: str) -> None:
            self._json({"error": message}, status)

        # -- 누구의 요청인가 --

        _new_cookie: str | None = None

        def _session(self):
            """이 요청이 다룰 실습 상태. 데모 모드에서는 쿠키로 가린 방문자 한 명의 것이고(처음 온 방문자에게는
            쿠키를 새로 준다), 평소에는 Practice 그대로다."""
            self._new_cookie = None
            if not isinstance(practice, DemoPractice):
                return practice
            key = ""
            try:
                morsel = SimpleCookie(self.headers.get("Cookie") or "").get(DEMO_COOKIE)
                key = morsel.value if morsel else ""
            except CookieError:
                key = ""
            if not re.fullmatch(r"[0-9a-f]{32}", key):
                key = secrets.token_hex(16)
                self._new_cookie = key
            return practice.visitor(key)

        # -- 이 PC의 이 화면에서 온 요청만 받는다(데모 모드는 어느 주소로 들어와도 되고, 같은 주소에서 온 요청인지만 본다) --

        def _allowed(self) -> bool:
            if practice.allow_any_host:
                origin = self.headers.get("Origin")
                if origin and urlparse(origin).netloc != self.headers.get("Host"):
                    self._error(403, "다른 사이트에서 보낸 요청은 받지 않습니다.")
                    return False
                return True
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            if host not in ("127.0.0.1", "localhost"):
                self._error(403, "이 PC에서만 접속할 수 있습니다.")
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urlparse(origin)
                if parsed.hostname not in ("127.0.0.1", "localhost") or parsed.netloc != self.headers.get("Host"):
                    self._error(403, "다른 사이트에서 보낸 요청은 받지 않습니다.")
                    return False
            return True

        def _body(self) -> dict | None:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                self._error(413, "요청이 너무 큽니다.")
                return None
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError):
                self._error(400, "요청을 읽을 수 없습니다.")
                return None
            if not isinstance(data, dict):
                self._error(400, "요청 형식이 올바르지 않습니다.")
                return None
            return data

        def do_GET(self) -> None:
            if not self._allowed():
                return
            url = urlparse(self.path)
            parts = [part for part in url.path.split("/") if part]
            try:
                if parts[:1] != ["api"]:
                    self._static(url.path)
                    return
                session = self._session()
                if parts == ["api", "state"]:
                    self._json(session.state())
                elif parts == ["api", "pipeline"]:
                    self._json(session.pipeline())
                elif parts == ["api", "spec"]:
                    self._json(session.spec())
                elif parts == ["api", "runs"]:
                    self._json({"runs": session.runs(), "running": session.running_id()})
                elif parts == ["api", "analysis", "sessions"]:
                    self._json(session.analysis_sessions())
                elif parts == ["api", "usage"]:
                    self._json(session.usage())
                elif parts == ["api", "logs", "download"]:
                    name, body = session.logs_archive()
                    self._send(200, body, "application/zip", {"Content-Disposition": f'attachment; filename="{name}"'})
                elif parts == ["api", "board"]:
                    query = {key: values[0] for key, values in parse_qs(url.query).items()}
                    self._json(session.board(query.get("host"), query.get("port"), query.get("name")))
                elif len(parts) == 3 and parts[:2] == ["api", "runs"]:
                    after = int(parse_qs(url.query).get("after", ["0"])[0])
                    self._json(session.run_detail(parts[2], after))
                elif len(parts) == 4 and parts[:2] == ["api", "runs"] and parts[3] == "download":
                    name, body = session.run_archive(parts[2])
                    self._send(200, body, "application/zip", {"Content-Disposition": f'attachment; filename="{name}"'})
                elif len(parts) == 4 and parts[:2] == ["api", "runs"] and parts[3] == "analysis":
                    self._json(session.analysis(parts[2]))
                else:
                    self._error(404, "없는 주소입니다.")
            except KeyError:
                self._error(404, "찾을 수 없습니다.")
            except leaderboard.BoardError as error:
                self._error(502, str(error))
            except (ValueError, NotReady) as error:
                self._error(400, str(error))

        def _static(self, url_path: str) -> None:
            relative = "index.html" if url_path in ("", "/") else url_path.lstrip("/")
            target = (site_dir / relative).resolve()
            if not target.is_relative_to(site_dir.resolve()) or not target.is_file():
                self._error(404, "없는 주소입니다.")
                return
            content_type = CONTENT_TYPES.get(target.suffix.lower())
            if content_type is None:
                self._error(404, "없는 주소입니다.")
                return
            self._send(200, target.read_bytes(), content_type)

        def do_PUT(self) -> None:
            if not self._allowed():
                return
            parts = [part for part in urlparse(self.path).path.split("/") if part]
            data = self._body()
            if data is None:
                return
            if parts != ["api", "pipeline"]:
                self._error(404, "없는 주소입니다.")
                return
            blocks = data.get("blocks")
            if not isinstance(blocks, list):
                self._error(400, "블록 목록이 없습니다.")
                return
            try:
                self._json(self._session().save_pipeline(blocks))
            except (OSError, ValueError) as error:
                self._error(400, str(error))

        def do_POST(self) -> None:
            if not self._allowed():
                return
            parts = [part for part in urlparse(self.path).path.split("/") if part]
            data = self._body()
            if data is None:
                return
            session = self._session()
            try:
                if parts == ["api", "pipeline", "reset"]:
                    self._json(session.reset_pipeline())
                elif parts == ["api", "runs"]:
                    self._json({"id": session.start(data.get("blocks"))}, 201)
                elif parts == ["api", "stop"]:
                    self._json({"stopping": session.stop()})
                elif parts == ["api", "board"]:
                    self._json(session.board_upload(data.get("host"), data.get("port"), data.get("name"), data.get("run_id")))
                elif len(parts) == 4 and parts[:2] == ["api", "runs"] and parts[3] == "analysis":
                    self._json(session.analysis_ask(parts[2], data.get("text")))
                elif len(parts) == 5 and parts[:2] == ["api", "runs"] and parts[3:] == ["analysis", "import"]:
                    self._json(session.analysis_import(parts[2], data.get("run"), data.get("number")))
                elif len(parts) == 5 and parts[:2] == ["api", "runs"] and parts[3:] == ["analysis", "close"]:
                    self._json({"closed": session.analysis_close()})
                elif len(parts) == 5 and parts[:2] == ["api", "runs"] and parts[3:] == ["analysis", "window"]:
                    self._json(session.analysis_window(parts[2]))
                else:
                    self._error(404, "없는 주소입니다.")
            except KeyError:
                self._error(404, "찾을 수 없습니다.")
            except leaderboard.BoardError as error:
                self._error(502, str(error))
            except (Busy, AnalysisBusy) as error:
                self._error(409, str(error))
            except (ValueError, NotReady, CodexNotFound, RuntimeError, OSError) as error:  # AnalysisError는 RuntimeError다
                self._error(400, str(error))

    return Handler


class PracticeServer(ThreadingHTTPServer):
    """포트를 혼자만 쓰는 서버(실습 1과 같다).

    윈도우에서는 HTTPServer의 기본 설정(allow_reuse_address)이 이미 쓰고 있는 포트를 다른 프로그램도
    열 수 있게 해 준다. 윈도우에서는 그 설정을 끄고 배타적으로 열어서, 두 번째 서버가 포트를 열지 못하게 한다.
    """

    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(practice: Practice, port: int = 0) -> ThreadingHTTPServer:
    """127.0.0.1에만 여는 서버. port가 0이면 빈 포트를 고른다."""
    return PracticeServer(("127.0.0.1", port), make_handler(practice, practice.paths.root / "site"))


def serve(
    port: int = 8765,
    open_browser: bool = True,
    paths: Paths | None = None,
    settings: Settings | None = None,
    demo_speed: int | None = None,
    analysis_problems: dict | None = None,
) -> int:
    """demo_speed를 주면 데모 모드로 연다: Codex를 실행하지 않고 paths.run_history의 기록을 그 배속으로 다시 보여 준다.
    analysis_problems: 시작할 때 확인한 로그 분석의 문제(Practice 참고). 없으면 쓸 수 있는 것으로 본다."""
    paths = paths or Paths.for_root()
    practice = DemoPractice(paths, settings, speed=demo_speed) if demo_speed else Practice(paths, settings, analysis_problems)
    if demo_speed:
        print(f"데모 모드: 새 실행 없이 기록 {len(practice.records)}건을 {demo_speed}배속으로 다시 보여 줍니다.")
    server = None
    for candidate in range(port, port + 20):
        try:
            server = make_server(practice, candidate)
            break
        except OSError:
            continue
    if server is None:
        print(f"사이트를 열 포트를 찾지 못했습니다({port}~{port + 19}).", file=sys.stderr)
        return 2
    address = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"실습 사이트: {address}")
    if open_browser:
        print("브라우저가 열리지 않으면 위 주소를 브라우저 주소창에 붙여 넣으세요.")
    print("이 창을 닫으면 사이트도 꺼집니다. 끝내려면 이 창에서 Ctrl+C를 누르세요.", flush=True)
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(address,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        if practice.stop():
            print("실행 중인 Codex를 멈추는 중...", flush=True)
            practice.wait(15)
        practice.analysis_close()  # 로그 분석에 띄워 둔 Codex도 끝낸다
        server.server_close()
        print("사이트를 닫았습니다.", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="실습 사이트를 이 PC에서 연다.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않는다")
    parser.add_argument("--fake-codex", action="store_true", help="모델을 부르지 않는 가짜 Codex로 실행한다(화면 확인용)")
    parser.add_argument("--demo", metavar="폴더", help="데모 모드: 이 폴더 안 run-history의 기록을 다시 보여 준다(새 실행 없음)")
    parser.add_argument("--speed", type=int, default=DEMO_SPEED, help=f"데모 모드의 재생 배속(기본 {DEMO_SPEED})")
    args = parser.parse_args(argv)
    if args.demo:
        paths = Paths.for_root(work_root=Path(args.demo))
        if not paths.run_history.is_dir():
            print(f"기록 폴더가 없습니다: {paths.run_history}", file=sys.stderr)
            return 2
        return serve(args.port, not args.no_browser, paths=paths, demo_speed=max(1, args.speed))
    settings = None
    if args.fake_codex:
        paths = Paths.for_root()
        try:
            settings = dataclasses.replace(load_settings(paths), codex_command=(sys.executable, str(FAKE_CODEX)))
        except ValueError as error:
            print(f"설정을 읽지 못했습니다: {error}", file=sys.stderr)
            return 2
        os.environ.setdefault("FAKE_CODEX_DELAY", FAKE_CODEX_DELAY)
        # 가짜 Codex가 세션 기록(호출마다의 token)을 남기게 해 비용이 보이게 한다. 이 PC의 실제 Codex 기록(~/.codex)과
        # 섞이지 않게 실습 폴더 안의 따로 된 곳을 CODEX_HOME으로 쓴다.
        os.environ["FAKE_CODEX_SESSIONS"] = "1"
        os.environ["CODEX_HOME"] = str(paths.work_root / ".fake-codex-home")
        print("가짜 Codex로 실행합니다. 모델을 부르지 않고, 정해진 기록을 천천히 내보냅니다.")
    return serve(args.port, not args.no_browser, settings=settings)


if __name__ == "__main__":
    raise SystemExit(main())
