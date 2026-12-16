"""로그 분석: 끝난 실행 하나의 기록을 Codex에게 읽히고, 수강생의 질문에 답하게 한다.

분석용 폴더
  실행 폴더에서 허용한 파일만 복사해 만든다. 계획·리뷰 작업이 작업 폴더의 복사본에서 도는 것과 같은 원리다.
  채점 기록(grade.json)은 넣지 않는다: 틀린 테스트의 입력과 기대 출력이 들어 있다(사용자 결정 2026-12-16).
  테스트에 대해서는 파이프라인의 다음 작업에 넘기는 것과 같은 수준만 넣는다: 통과 개수와 틀린 테스트의 이름(테스트 결과.md).
  폴더 밖은 지침(prompts/log-analysis.md)으로만 막는다. Codex의 권한 설정으로 읽기를 막지는 않는다
  (사용자 결정 2026-12-16: 회사의 Codex라 권한 설정은 건드리지 않는다). 그래서 Codex가 지침을 어기면 폴더 밖이 읽힌다.

Codex와 말하는 방법
  `codex app-server`를 한 번 띄워 두고 표준 입출력으로 JSON을 한 줄씩 주고받는다. 같은 대화에 질문을 이어 보낸다.
  사이트와는 다른 프로세스다. Codex의 출력은 전담 스레드가 읽고, 질문을 보내는 쪽은 답을 기다리지 않는다
  (화면이 주기적으로 물어 간다). 응답이 없으면 제한 시간 뒤에 Codex를 끝내고 실패로 남긴다.
  그래서 Codex가 멈추거나 죽어도 사이트는 멈추지 않는다.

주고받는 형식은 Codex 0.173.0(윈도우 가상머신)과 0.177.4(로컬)에서 확인한 것만 쓴다:
  → initialize {clientInfo}            ← 결과
  → initialized (알림)
  → thread/start {cwd, model, sandbox, approvalPolicy, developerInstructions}   ← {thread: {id}}
  → turn/start {threadId, input: [{type: "text", text}], effort}                ← 결과
  ← item/started, item/agentMessage/delta, item/completed, turn/completed (알림)
지침은 대화 글이 아니라 developerInstructions로 넣는다. 화면에는 수강생의 질문과 Codex의 답만 보인다.

대화의 저장과 불러오기 (사용자 결정 2026-12-16)
  대화는 실행마다 순번을 붙여 저장한다: log-analysis/<실행 ID>/sessions/<순번>.json. "새 대화"를 누르면 다음 순번이 된다.
  질문을 한 번도 하지 않은 대화는 저장하지 않는다(순번도 쓰지 않는다).
  저장해 둔 대화는 나중에 다른 대화에 불러올 수 있다. 불러오면 그 대화의 질문과 답의 글을, 어느 실행의 것인지 알리는
  머리말과 함께 메시지 하나로 Codex에 보낸다. 지침(새 대화에 이미 있다), Codex가 실행한 명령과 그 출력(답에 반영되어 있고
  길다), 실패로 끝난 답은 넣지 않는다. 그 실행의 파일은 지금의 분석용 폴더에 없으므로, Codex는 불러온 글에 적힌 것만 안다.
"""

from __future__ import annotations

import json
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from .block_prompt import NotReady, results_text
from .config import Paths, Settings, find_codex
from .count_tokens import spent as spent_by_thread
from .grade import CHECKPOINTS
from .pipeline import IGNORED, test_record
from .run_codex import _stop_process_tree, child_environment, process_group_options
from .run_history import load_summary

INSTRUCTIONS_FILE = "log-analysis.md"
# 분석에 쓰는 모델과 추론 강도(사용자 결정 2026-12-16: Terra medium). 화면에서 고르지 않는다.
MODEL = "gpt-6.1-terra"
EFFORT = "medium"
# 파일을 읽기만 한다. 승인 창은 띄울 곳이 없으므로 묻지 않게 한다.
SANDBOX = "read-only"
APPROVAL = "never"
# Codex를 띄우고 대화를 여는 데 주는 시간(초), 질문 하나에 주는 시간(초).
# 잠정값이다: Terra medium으로 질문 하나에 걸리는 시간을 아직 재지 않았다(가상머신에서 잰 것은 Luna low, 2~8초).
START_TIMEOUT = 120
TURN_TIMEOUT = 600
MAX_QUESTION_CHARS = 4000
# 시작할 때 하는 확인(check_chat)에서 Codex를 띄우고 대화를 여는 데 주는 시간(초).
# 윈도우 가상머신에서는 1.7초 걸렸다(2026-12-16). 프록시를 거치는 PC를 생각해 넉넉히 둔다.
CHECK_TIMEOUT = 45
# cmd 창을 열 때 쓰는 대화형 Codex의 옵션(window_command). 도움말에 없으면 그 Codex로는 창을 열 수 없다.
WINDOW_OPTIONS = ("--no-alt-screen", "--ask-for-approval", "--sandbox", "--cd", "--model")

# 작업 폴더(blocks/NN-X)에서 가져오는 파일. grade.json은 없다.
# 저장한 대화를 두는 폴더(log-analysis/<실행 ID>/ 아래). 분석용 폴더(files)와 나란히 있어 Codex의 작업 폴더에는 들지 않는다.
SESSIONS_FOLDER = "sessions"

BLOCK_FILES = ("prompt.txt", "events.jsonl", "event-times.txt", "codex-stderr.txt", "last-message.txt", "plan.md", "review.md", "메시지.md")
TEST_RESULTS_FILE = "테스트 결과.md"


class AnalysisError(RuntimeError):
    """로그 분석을 할 수 없다. 화면에 이유를 보여 준다."""


class AnalysisBusy(RuntimeError):
    """앞선 질문에 답하는 중이다."""


# ---------------------------------------------------------------------------
# 분석용 폴더
# ---------------------------------------------------------------------------


def _first_line(text: object) -> str:
    """채점을 못 했을 때의 이유에서 첫 줄만 남긴다. 뒤에는 테스트 도구의 출력이 붙어 있을 수 있다."""
    return str(text or "").strip().splitlines()[0] if str(text or "").strip() else ""


def _shown_summary(summary: dict) -> dict:
    """요약에서 테스트 도구의 출력이 붙을 수 있는 곳(채점하지 못한 이유)을 첫 줄만 남긴 사본."""
    shown = json.loads(json.dumps(summary))
    for record in shown.get("blocks") or []:
        if record.get("kind") == "T" and record.get("error"):
            record["error"] = _first_line(record["error"])
    final = shown.get("final_grade")
    if isinstance(final, dict) and final.get("message"):
        final["message"] = _first_line(final["message"])
    return shown


def test_results_text(run_folder: Path, summary: dict) -> str:
    """테스트 작업과 최종 채점의 결과: 통과 개수와 틀린 테스트의 이름. 테스트 작업이 다음 작업에 넘기는 글과 같은 모양이다."""
    lines = [
        "# 테스트 결과",
        "",
        "테스트 작업과 최종 채점의 통과 개수와 틀린 테스트의 이름이다. 히든 테스트의 입력과 기대 출력은 제공되지 않는다.",
    ]
    for record in summary.get("blocks") or []:
        if record.get("kind") != "T":
            continue
        lines += ["", f"## {int(record.get('index') or 0):02d} 테스트 작업"]
        lines.append(results_text(record["test"]) if record.get("test") else "채점하지 못했습니다.")
    lines += ["", "## 최종 채점"]
    try:
        final = json.loads((run_folder / "final" / "grade.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        final = None
    if not isinstance(final, dict):
        lines.append("최종 채점을 하지 않았습니다.")
    elif final.get("status") == "error" or final.get("passed") is None:
        lines.append("채점하지 못했습니다.")
    else:
        lines.append(results_text(test_record(final, int(final.get("checkpoint") or CHECKPOINTS))))
    return "\n".join(lines) + "\n"


def build_folder(run_folder: Path, target: Path) -> Path:
    """분석용 폴더를 새로 만든다. 들어가는 것: 작업 설계, 요약, 작업마다의 요청문과 Codex 기록과 산출물, 테스트 결과.md, 만든 코드."""
    summary = load_summary(run_folder)
    if summary is None:
        raise NotReady("실행 기록을 읽을 수 없습니다.")
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    if target.exists():
        # 앞서 띄운 Codex가 아직 파일을 잡고 있어 지우지 못한 경우(윈도우): 옆에 새로 만든다.
        target = target.with_name(f"{target.name}-{secrets.token_hex(2)}")
    target.mkdir(parents=True)
    if (run_folder / "pipeline.json").is_file():
        shutil.copyfile(run_folder / "pipeline.json", target / "pipeline.json")
    (target / "summary.json").write_text(json.dumps(_shown_summary(summary), ensure_ascii=False, indent=2), encoding="utf-8")
    blocks = run_folder / "blocks"
    for block_folder in sorted(blocks.iterdir()) if blocks.is_dir() else []:
        if not block_folder.is_dir():
            continue
        out = target / "blocks" / block_folder.name
        out.mkdir(parents=True)
        for name in BLOCK_FILES:
            if (block_folder / name).is_file():
                shutil.copyfile(block_folder / name, out / name)
    if (run_folder / "workspace").is_dir():
        shutil.copytree(run_folder / "workspace", target / "workspace", ignore=IGNORED)
    (target / TEST_RESULTS_FILE).write_text(test_results_text(run_folder, summary), encoding="utf-8")
    return target


def load_instructions(paths: Paths) -> str:
    try:
        return (paths.prompts / INSTRUCTIONS_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        raise NotReady(f"실습 파일이 없습니다: {paths.prompts / INSTRUCTIONS_FILE}") from None


def sandbox_mode(settings: Settings) -> str:
    """분석은 파일을 읽기만 하므로 읽기 전용 권한으로 연다.

    샌드박스가 동작하지 않아 settings.json에서 꺼 둔 PC(danger-full-access)에서는 읽는 명령조차 실행되지 않는다
    (개발에 쓰는 리눅스 컨테이너가 그렇다). 그런 PC에서만 파이프라인의 작업과 같이 샌드박스 없이 연다."""
    return settings.sandbox if settings.sandbox == "danger-full-access" else SANDBOX


def windows_options(settings: Settings, *, os_name: str = os.name) -> list[str]:
    """파이프라인의 작업과 같은 윈도우 샌드박스 방식을 쓴다(runner/run_codex.py의 build_command와 같다)."""
    if os_name == "nt" and settings.windows_sandbox:
        return ["-c", f"windows.sandbox={settings.windows_sandbox}"]
    return []


# ---------------------------------------------------------------------------
# Codex와의 대화 하나
# ---------------------------------------------------------------------------


class AnalysisSession:
    """`codex app-server` 프로세스 하나와 그 안의 대화 하나.

    상태: starting(Codex를 준비하는 중) → ready(질문을 받을 수 있음) ↔ answering(답하는 중), failed(더 쓸 수 없음), closed(닫음).
    만들자마자 뒤에서 준비를 시작한다. 준비 중에 받은 질문은 준비가 끝나면 보낸다.
    """

    def __init__(
        self,
        run_id: str,
        folder: Path,
        command: list[str],
        instructions: str,
        *,
        model: str = MODEL,
        effort: str = EFFORT,
        sandbox: str = SANDBOX,
        start_timeout: float = START_TIMEOUT,
        turn_timeout: float = TURN_TIMEOUT,
        stderr_path: Path | None = None,
        record_folder: Path | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        self.run_id = run_id
        self.record_folder = record_folder  # 대화를 저장하는 곳. None이면 저장하지 않는다
        self.number: int | None = None  # 이 실행의 몇 번째 대화인지. 처음 저장할 때 정한다
        self.started_at = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._save_lock = threading.Lock()
        self.folder = folder
        self.command = command
        self.instructions = instructions
        self.model = model
        self.effort = effort
        self.sandbox = sandbox
        self.start_timeout = start_timeout
        self.turn_timeout = turn_timeout
        self.stderr_path = stderr_path
        self.env = env
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._process_lock = threading.Lock()  # Codex를 띄우는 일과 끝내는 일이 겹치지 않게 한다
        self._ready = threading.Event()  # 준비가 끝났다(성공이든 실패든)
        self._turn_done = threading.Event()
        self._state = "starting"
        self._error = ""
        self._messages: list[dict] = []
        self._answer: dict | None = None  # 지금 쓰고 있는 답
        self._pending: dict[int, queue.Queue] = {}
        self._next_id = 0
        self._thread_id: str | None = None
        self._process: subprocess.Popen | None = None
        self._stderr_file = None
        threading.Thread(target=self._start, daemon=True, name="log-analysis-start").start()

    # -- 밖에서 부르는 것 --

    def snapshot(self) -> dict:
        """화면에 보내는 지금 모습."""
        with self._lock:
            messages = []
            for message in self._messages:
                if message["role"] == "user":
                    messages.append({"role": "user", "text": message["text"], "imported": message["imported"]})
                    continue
                messages.append(
                    {
                        "role": "assistant",
                        "text": "\n\n".join(part["text"] for part in message["parts"] if part["text"].strip()),
                        "commands": list(message["commands"]),
                        "running": message["running"],
                        "done": message["done"],
                        "error": message["error"],
                        "seconds": message["seconds"] if message["done"] else round(time.monotonic() - message["started"], 1),
                    }
                )
            return {"run": self.run_id, "number": self.number, "state": self._state, "error": self._error, "messages": messages}

    def spent(self) -> dict | None:
        """이 대화가 지금까지 쓴 모델 호출 수와 환산 비용({"usd", "calls"}). Codex의 세션 기록에서 읽는다. 모르면 None."""
        return spent_by_thread(self._thread_id, self.model)

    @property
    def usable(self) -> bool:
        with self._lock:
            return self._state not in ("failed", "closed")

    def ask(self, text: str, imported: dict | None = None) -> None:
        """질문을 보낸다. 답을 기다리지 않고 바로 돌아온다.

        imported: 저장해 둔 대화를 불러와 보내는 글일 때, 그것이 어느 대화인지({"run", "number", "label", "questions"}).
        화면은 이 글을 질문처럼 그리지 않고 "불러왔습니다" 한 줄로 접어 보여 준다. 길이 제한은 수강생이 적는 질문에만 둔다."""
        text = (text or "").strip()
        if not text:
            raise ValueError("질문을 입력해 주세요.")
        if imported is None and len(text) > MAX_QUESTION_CHARS:
            raise ValueError(f"질문은 {MAX_QUESTION_CHARS:,}자까지 입력할 수 있습니다.")
        with self._lock:
            if self._state in ("failed", "closed"):
                raise AnalysisError(self._error or "분석 대화가 종료되었습니다.")
            if self._answer is not None:
                raise AnalysisBusy("이전 질문에 대한 답변이 완료된 후에 질문할 수 있습니다.")
            self._messages.append({"role": "user", "text": text, "imported": imported})
            self._answer = {"role": "assistant", "parts": [], "commands": [], "running": "", "done": False, "error": "", "started": time.monotonic(), "seconds": None}
            self._messages.append(self._answer)
            self._turn_done.clear()
        threading.Thread(target=self._turn, args=(text,), daemon=True, name="log-analysis-turn").start()

    def close(self) -> None:
        """대화를 닫고 Codex를 끝낸다."""
        with self._lock:
            if self._state == "closed":
                return
            self._state = "closed"
            self._finish_answer("")
        self._save()
        self._stop()

    # -- 준비와 질문 --

    def _start(self) -> None:
        with self._process_lock:
            with self._lock:
                closed = self._state == "closed"
            if closed:  # 띄우기도 전에 닫혔다
                self._ready.set()
                return
            try:
                if self.stderr_path is not None:
                    self.stderr_path.parent.mkdir(parents=True, exist_ok=True)
                    self._stderr_file = self.stderr_path.open("wb")
                process = subprocess.Popen(
                    self.command,
                    cwd=self.folder,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=self._stderr_file if self._stderr_file is not None else subprocess.DEVNULL,
                    env=self.env if self.env is not None else child_environment(),
                    **process_group_options(),
                )
            except (OSError, ValueError) as error:
                process, problem = None, f"Codex를 실행하지 못했습니다: {error}"
            else:
                self._process = process
        if process is None:
            self._fail(problem)
            return
        threading.Thread(target=self._read, args=(process,), daemon=True, name="log-analysis-read").start()
        try:
            self._request("initialize", {"clientInfo": {"name": "practice2-log-analysis", "version": "1"}}, self.start_timeout)
            self._send({"method": "initialized"})
            result = self._request(
                "thread/start",
                {"cwd": str(self.folder), "model": self.model, "sandbox": self.sandbox, "approvalPolicy": APPROVAL, "developerInstructions": self.instructions},
                self.start_timeout,
            )
            thread_id = result["thread"]["id"]
        except (AnalysisError, KeyError, TypeError) as error:
            self._fail(f"Codex와 대화를 시작하지 못했습니다: {error}" if isinstance(error, AnalysisError) else "Codex와 대화를 시작하지 못했습니다.")
            return
        with self._lock:
            self._thread_id = thread_id
            if self._state == "starting":
                self._state = "answering" if self._answer is not None else "ready"
        self._ready.set()

    def _turn(self, text: str) -> None:
        self._ready.wait()
        with self._lock:
            if self._state in ("failed", "closed"):
                return
            self._state = "answering"
        try:
            self._request("turn/start", {"threadId": self._thread_id, "input": [{"type": "text", "text": text}], "effort": self.effort}, self.start_timeout)
        except AnalysisError as error:
            self._fail(f"질문을 보내지 못했습니다: {error}")
            return
        if not self._turn_done.wait(self.turn_timeout):
            self._fail(f"답변이 {duration_text(self.turn_timeout)} 안에 완료되지 않아 중단하였습니다.")

    # -- Codex에 보내기 --

    def _send(self, message: dict) -> None:
        process = self._process
        if process is None or process.stdin is None:
            raise AnalysisError("Codex가 실행되고 있지 않습니다.")
        # ASCII로만 보낸다(한글은 \\uXXXX). 받는 쪽의 글자 처리 방식에 기대지 않는다.
        data = (json.dumps(message) + "\n").encode("ascii")
        try:
            with self._write_lock:
                process.stdin.write(data)
                process.stdin.flush()
        except (OSError, ValueError):
            raise AnalysisError("Codex가 종료되었습니다.") from None

    def _request(self, method: str, params: dict, timeout: float) -> dict:
        box: queue.Queue = queue.Queue(maxsize=1)
        with self._lock:
            self._next_id += 1
            request_id = self._next_id
            self._pending[request_id] = box
        try:
            self._send({"id": request_id, "method": method, "params": params})
            try:
                message = box.get(timeout=timeout)
            except queue.Empty:
                raise AnalysisError(f"Codex가 {duration_text(timeout)} 안에 응답하지 않았습니다.") from None
        finally:
            with self._lock:
                self._pending.pop(request_id, None)
        if message is None:
            raise AnalysisError("Codex가 종료되었습니다." + self._stderr_tail())
        if "error" in message:
            error = message["error"]
            raise AnalysisError(str(error.get("message") if isinstance(error, dict) else error))
        result = message.get("result")
        return result if isinstance(result, dict) else {}

    # -- Codex에서 받기 (전담 스레드) --

    def _read(self, process: subprocess.Popen) -> None:
        assert process.stdout is not None
        try:
            for raw in process.stdout:
                try:
                    message = json.loads(raw.decode("utf-8", errors="replace"))
                except ValueError:
                    continue
                if not isinstance(message, dict):
                    continue
                try:
                    self._receive(message)
                except Exception:  # 모르는 모양의 알림 하나가 읽기를 멈추게 두지 않는다.
                    continue
        except (OSError, ValueError):
            pass
        # Codex가 끝났다. 기다리던 요청을 깨우고, 닫은 것이 아니면 실패로 남긴다.
        with self._lock:
            waiting = list(self._pending.values())
        for box in waiting:
            try:
                box.put_nowait(None)
            except queue.Full:
                pass
        self._fail("Codex가 종료되었습니다." + self._stderr_tail())

    def _receive(self, message: dict) -> None:
        method = message.get("method")
        if method is None:  # 우리가 보낸 요청의 응답
            with self._lock:
                box = self._pending.get(message.get("id"))
            if box is not None:
                try:
                    box.put_nowait(message)
                except queue.Full:
                    pass
            return
        if "id" in message:  # Codex가 물어 온 것(승인 요청 등). 묻지 않게 해 두었지만, 오면 모두 거절한다.
            if method in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval"):
                reply = {"id": message["id"], "result": {"decision": "decline"}}
            else:
                reply = {"id": message["id"], "error": {"code": -32601, "message": "not supported by this client"}}
            try:
                self._send(reply)
            except AnalysisError:
                pass
            return
        params = message.get("params")
        if isinstance(params, dict):
            self._notified(method, params)

    def _notified(self, method: str, params: dict) -> None:
        item = params.get("item") if isinstance(params.get("item"), dict) else {}
        finished = False
        with self._lock:
            answer = self._answer
            if answer is None:
                return
            if method == "item/agentMessage/delta":
                self._part(answer, params.get("itemId"))["text"] += str(params.get("delta") or "")
            elif method == "item/started":
                if item.get("type") == "agentMessage":
                    self._part(answer, item.get("id"))
                elif item.get("type") == "commandExecution":
                    answer["running"] = str(item.get("command") or "")
            elif method == "item/completed":
                if item.get("type") == "agentMessage":
                    self._part(answer, item.get("id"))["text"] = str(item.get("text") or "")
                elif item.get("type") == "commandExecution":
                    answer["running"] = ""
                    answer["commands"].append({"command": str(item.get("command") or ""), "exit_code": item.get("exitCode")})
            elif method == "error":
                error = params.get("error") if isinstance(params.get("error"), dict) else {}
                if not params.get("willRetry"):
                    answer["error"] = str(error.get("message") or "")
            elif method == "turn/completed":
                turn = params.get("turn") if isinstance(params.get("turn"), dict) else {}
                status = turn.get("status")
                error = turn.get("error") if isinstance(turn.get("error"), dict) else {}
                if status == "failed":
                    problem = str(error.get("message") or answer["error"] or "Codex가 답변을 완료하지 못했습니다.")
                elif status == "interrupted":
                    problem = "답변이 중단되었습니다."
                else:
                    problem = ""
                self._finish_answer(problem)
                if self._state == "answering":
                    self._state = "ready"
                self._turn_done.set()
                finished = True
        if finished:
            self._save()

    @staticmethod
    def _part(answer: dict, item_id: object) -> dict:
        """답을 이루는 글 조각. Codex는 한 번의 답에서 글을 여러 번 나눠 보낼 수 있다(명령을 실행하기 전의 말, 마지막 답)."""
        for part in answer["parts"]:
            if part["id"] == item_id:
                return part
        part = {"id": item_id, "text": ""}
        answer["parts"].append(part)
        return part

    def _finish_answer(self, problem: str) -> None:
        """쓰고 있던 답을 맺는다. _lock을 잡고 부른다."""
        answer = self._answer
        if answer is None:
            return
        answer.update(done=True, running="", error=problem, seconds=round(time.monotonic() - answer["started"], 1))
        self._answer = None

    # -- 저장 --

    def _save(self) -> None:
        """대화를 파일로 남긴다(답이 하나 끝날 때마다, 그리고 대화가 끝날 때). 질문이 하나도 없으면 남기지 않는다."""
        if self.record_folder is None:
            return
        with self._save_lock:
            with self._lock:
                messages = []
                for message in self._messages:
                    if message["role"] == "user":
                        messages.append({"role": "user", "text": message["text"], "imported": message["imported"]})
                    else:
                        text = "\n\n".join(part["text"] for part in message["parts"] if part["text"].strip())
                        messages.append({"role": "assistant", "text": text, "commands": list(message["commands"]), "done": message["done"], "error": message["error"], "seconds": message["seconds"]})
                if not messages:
                    return
                if self.number is None:
                    self.number = next_number(self.record_folder)
                record = {"run": self.run_id, "number": self.number, "started_at": self.started_at, "model": self.model, "effort": self.effort, "messages": messages}
            # 누적 예상 크레딧에 쓰는 값. 저장할 때마다 세션 기록에서 다시 읽는다(답이 끝난 직후에는 마지막 호출이 아직 안 적혔을 수 있다).
            record["spent"] = self.spent()
            try:
                self.record_folder.mkdir(parents=True, exist_ok=True)
                target = self.record_folder / f"{self.number}.json"
                draft = target.with_suffix(".tmp")
                draft.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
                draft.replace(target)
            except OSError:
                pass  # 저장하지 못해도 대화는 이어 간다

    # -- 끝내기 --

    def _fail(self, reason: str) -> None:
        with self._lock:
            if self._state in ("failed", "closed"):
                self._ready.set()
                return
            self._state = "failed"
            self._error = reason
            self._finish_answer(reason)
        self._ready.set()
        self._turn_done.set()
        self._save()
        self._stop()

    def _stop(self) -> None:
        with self._process_lock:
            process = self._process
            if process is not None:
                try:
                    if process.stdin is not None:
                        process.stdin.close()  # 입력을 닫으면 app-server가 스스로 끝난다
                except OSError:
                    pass
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    _stop_process_tree(process)
            stderr_file, self._stderr_file = self._stderr_file, None
            if stderr_file is not None:
                try:
                    stderr_file.close()
                except OSError:
                    pass

    def _stderr_tail(self) -> str:
        """Codex가 남긴 오류 출력의 끝부분(화면에 이유로 붙인다)."""
        if self.stderr_path is None:
            return ""
        try:
            if self._stderr_file is not None:
                self._stderr_file.flush()
            text = self.stderr_path.read_bytes()[-400:].decode("utf-8", errors="replace").strip()
        except (OSError, ValueError):
            return ""
        return f" ({text.splitlines()[-1]})" if text else ""


def duration_text(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60}분" if seconds >= 60 and seconds % 60 == 0 else f"{seconds}초"


def start_session(paths: Paths, settings: Settings, run_id: str, run_folder: Path, **options) -> AnalysisSession:
    """분석용 폴더를 만들고 그 폴더에서 Codex를 띄운다. 준비는 뒤에서 이어지고, 바로 돌아온다."""
    codex = find_codex(settings.codex_command)
    instructions = load_instructions(paths)
    folder = build_folder(run_folder, paths.log_analysis / run_id / "files")
    command = codex + windows_options(settings) + ["app-server"]
    return AnalysisSession(
        run_id, folder, command, instructions,
        sandbox=sandbox_mode(settings), stderr_path=folder.parent / "codex-stderr.txt", record_folder=sessions_folder(paths, run_id), **options,
    )  # fmt: skip


# ---------------------------------------------------------------------------
# 저장해 둔 대화
# ---------------------------------------------------------------------------


def sessions_folder(paths: Paths, run_id: str) -> Path:
    return paths.log_analysis / run_id / SESSIONS_FOLDER


def next_number(folder: Path) -> int:
    """이 실행의 다음 대화 순번: 저장된 것 중 가장 큰 순번의 다음."""
    numbers = [int(path.stem) for path in folder.glob("*.json") if path.stem.isdigit()] if folder.is_dir() else []
    return max(numbers, default=0) + 1


def _exchanges(record: dict) -> list[tuple[str, str]]:
    """저장된 대화에서 질문과 그 답의 글. 불러온 글(다른 대화를 넣은 것)과 실패로 끝났거나 끝나지 않은 답은 뺀다."""
    pairs = []
    messages = record.get("messages") or []
    for question, answer in zip(messages, messages[1:]):
        if question.get("role") != "user" or answer.get("role") != "assistant" or question.get("imported"):
            continue
        if answer.get("error") or not answer.get("done") or not str(answer.get("text") or "").strip():
            continue
        pairs.append((str(question.get("text") or "").strip(), str(answer["text"]).strip()))
    return pairs


def saved_sessions(paths: Paths) -> list[dict]:
    """저장해 둔 대화의 목록(실행 순, 그 안에서 순번 순). 불러올 것이 없는 대화(끝난 답이 하나도 없는 것)는 내지 않는다."""
    found = []
    base = paths.log_analysis
    for run_folder in sorted(base.iterdir()) if base.is_dir() else []:
        folder = run_folder / SESSIONS_FOLDER
        files = sorted((path for path in folder.glob("*.json") if path.stem.isdigit()), key=lambda path: int(path.stem)) if folder.is_dir() else []
        for path in files:
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            pairs = _exchanges(record) if isinstance(record, dict) else []
            if pairs:
                found.append({"run": run_folder.name, "number": int(path.stem), "started_at": record.get("started_at"), "questions": len(pairs), "first": pairs[0][0][:120]})
    return found


def import_text(paths: Paths, run_id: str, number: int, label: str, facts: list[str]) -> tuple[str, int]:
    """저장해 둔 대화 하나를 다른 대화에 넣을 글로 만든다. (글, 질문 수)

    label: 그 대화의 이름(예: "실행 1의 1번째 대화"). facts: 그 실행이 어떤 실행이었는지 알리는 줄들(구성, 최종 채점, 시간, 비용)."""
    try:
        record = json.loads((sessions_folder(paths, run_id) / f"{int(number)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        raise AnalysisError("저장된 대화를 찾을 수 없습니다.") from None
    pairs = _exchanges(record)
    if not pairs:
        raise AnalysisError("불러올 내용이 없는 대화입니다.")
    lines = [
        f"[이전 분석 기록] {label}",
        "",
        "아래는 이전에 나눈 분석 대화의 기록입니다. 지금 분석하는 실행과 다른 실행에 대한 기록일 수 있으며, 그 실행의 파일은 작업 폴더에 없습니다.",
        *facts,
    ]
    for index, (question, answer) in enumerate(pairs, 1):
        lines += ["", f"## 질문 {index}", question, "", f"## 답변 {index}", answer]
    lines += ["", "이 기록을 이후의 질문에 참고해 주세요. 지금은 기록을 확인했다는 것만 한 문장으로 답해 주세요."]
    return "\n".join(lines), len(pairs)


# ---------------------------------------------------------------------------
# 사이트의 대화 칸이 안 될 때를 위한 길: 눈에 보이는 창에서 대화형 Codex를 연다
# ---------------------------------------------------------------------------

WINDOW_MODULE = "runner.log_analysis_window"


def window_command(codex: list[str], settings: Settings, folder: Path, instructions: str, *, os_name: str = os.name) -> list[str]:
    """대화형 Codex를 여는 명령. 모델, 추론 강도, 권한, 지침은 사이트의 대화 칸과 같다.

    지침은 설정 값(developer_instructions)으로 넘긴다. 값은 TOML 글로 읽히므로 JSON 글 모양(따옴표로 감싸고 줄바꿈은 \\n,
    한글은 \\uXXXX)으로 적는다. 그러면 명령줄에는 ASCII만 실려, 명령줄의 글자 처리 방식에 기대지 않는다.

    업데이트 확인은 끈다(check_for_update_on_startup=false). 끄지 않으면 대화형 Codex는 새 버전이 있을 때 시작 화면에
    "Update available … 1. Update now"를 먼저 띄우고, 거기서 Enter를 누르면 그 PC의 Codex를 업데이트한다
    (2026-12-16 윈도우 가상머신에서 실제로 0.173.0이 0.177.4로 바뀌었다). 실습이 수강생 PC의 Codex를 바꾸게 두지 않는다.

    --no-alt-screen: Codex가 화면을 새로 차지하지 않고, 창에 먼저 찍어 둔 글 아래에 이어서 뜨게 한다. 이 옵션이 없으면
    창을 연 실행기(runner/log_analysis_window.py)가 찍은 안내가 Codex 화면에 가려져, 이 창이 무엇을 하는 곳인지 알 수 없다.
    Codex 0.100.0부터 0.177.4까지 받아 본 모든 버전에 있는 옵션이다(2026-12-16 확인)."""
    return codex + windows_options(settings, os_name=os_name) + [
        "--no-alt-screen",
        "-c", "check_for_update_on_startup=false",
        "-C", str(folder),
        "--sandbox", sandbox_mode(settings),
        "-a", APPROVAL,
        "-m", MODEL,
        "-c", f"model_reasoning_effort={EFFORT}",
        "-c", "developer_instructions=" + json.dumps(instructions),
    ]  # fmt: skip


def open_window(paths: Paths, settings: Settings, run_id: str, run_folder: Path) -> None:
    """새 콘솔 창을 띄우고 그 안에서 대화형 Codex를 연다(Windows 전용).

    창 안에서는 작은 실행기(runner/log_analysis_window.py)가 Codex를 띄운다. cmd를 거치지 않으므로 명령줄의 특수 문자가
    해석되지 않고, Codex가 바로 끝나도 창이 닫히지 않아 이유를 볼 수 있다."""
    if os.name != "nt":
        raise AnalysisError("Codex 창 열기는 Windows에서만 사용할 수 있습니다.")
    codex = find_codex(settings.codex_command)
    instructions = load_instructions(paths)
    folder = build_folder(run_folder, paths.log_analysis / run_id / "window")
    spec = folder.parent / f"{folder.name}.json"
    spec.write_text(
        json.dumps({"run": run_id, "folder": str(folder), "command": window_command(codex, settings, folder, instructions)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    try:
        subprocess.Popen(
            [sys.executable, "-m", WINDOW_MODULE, str(spec)],
            cwd=paths.root,
            env=child_environment(),
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010),
        )
    except OSError as error:
        raise AnalysisError(f"Codex 창을 열지 못했습니다: {error}") from None


# ---------------------------------------------------------------------------
# 시작할 때 하는 확인: 이 PC의 Codex로 로그 분석을 쓸 수 있는가 (모델은 부르지 않는다)
# ---------------------------------------------------------------------------
# 사용자 결정(2026-12-16): 버전 번호로 가리지 않고 실제로 해 본다. 못 쓰더라도 실습은 진행한다. 화면과 시작 창이
# 무엇을 못 쓰는지와 대신 할 수 있는 것(Codex 업데이트, cmd 창)을 안내한다.
# Codex 0.120.0부터 0.177.4까지 받아 본 버전은 모두 아래 두 확인을 통과하는 형식이었다(2026-12-16 확인).


def check_chat(paths: Paths, settings: Settings, codex: list[str] | None = None, *, timeout: float = CHECK_TIMEOUT) -> str:
    """대화 칸이 쓰는 방법이 되는지 본다: 실제와 같은 설정으로 Codex를 띄워 대화를 열어 보고 닫는다. 질문은 보내지 않는다.

    되면 빈 글, 안 되면 그 이유를 돌려준다."""
    try:
        codex = codex or find_codex(settings.codex_command)
        instructions = load_instructions(paths)
    except (RuntimeError, OSError) as error:  # CodexNotFound, NotReady
        return str(error)
    folder = paths.log_analysis / f".check-{secrets.token_hex(4)}"
    try:
        folder.mkdir(parents=True)
    except OSError as error:
        return f"점검용 폴더를 만들지 못했습니다: {error}"
    stderr_path = folder.with_name(folder.name + "-stderr.txt")
    session = AnalysisSession(
        "check", folder, codex + windows_options(settings) + ["app-server"], instructions,
        sandbox=sandbox_mode(settings), start_timeout=timeout, stderr_path=stderr_path,
    )  # fmt: skip
    try:
        session._ready.wait(timeout + 15)
        shot = session.snapshot()
    finally:
        session.close()
        shutil.rmtree(folder, ignore_errors=True)
        try:
            stderr_path.unlink()
        except OSError:
            pass
    if shot["state"] == "ready":
        return ""
    return shot["error"] or f"Codex가 {duration_text(timeout)} 안에 응답하지 않았습니다."


def check_window(settings: Settings, codex: list[str] | None = None) -> str:
    """cmd 창을 열 때 쓰는 옵션이 이 PC의 Codex에 있는지 도움말에서 본다. 다 있으면 빈 글, 아니면 그 이유."""
    try:
        codex = codex or find_codex(settings.codex_command)
        done = subprocess.run(codex + ["--help"], capture_output=True, timeout=60, env=child_environment())
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        return str(error) or error.__class__.__name__
    text = (done.stdout + done.stderr).decode("utf-8", errors="replace")
    missing = [option for option in WINDOW_OPTIONS if option not in text]
    return f"이 Codex에 없는 옵션: {', '.join(missing)}" if missing else ""
