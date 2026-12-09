"""로컬 사이트 서버: 화면을 띄우고, 작업 설계(파이프라인)를 저장·확인하고, 실행을 돌리고 진행을 넘긴다.

이 PC 안에서만 접속된다(127.0.0.1). 바깥으로 나가는 연결은 만들지 않고,
화면도 외부의 글꼴이나 스크립트를 부르지 않는다. 뼈대와 실행 관리(시작·중단·진행)는 실습 1의 사이트 서버를 따른다.
결과 비교는 아직 없다.

실행:  python -m runner.site_server
       python -m runner.site_server --fake-codex   (모델을 부르지 않는 가짜 Codex로 화면을 확인할 때)
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import socket
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .block_prompt import ROLE_FILES
from .block_prompt import NotReady, load_texts
from .config import MAX_BLOCKS, MODELS, CodexNotFound, Paths, Settings, load_settings
from .count_tokens import PRICES, estimated_cost, find_session_file, read_session_calls
from .grade import CHECKPOINTS
from .pipeline import INPUTS, KIND_NAMES, OUTPUTS, PRODUCERS, parse_pipeline, run_pipeline
from .read_codex_log import read_log
from .run_history import list_runs, load_summary

PRACTICE = {"title": "실습 2: 효율적인 AI 협업 개발 파이프라인 설계"}
# 화면에 보이는 모델 이름.
MODEL_NAMES = {"gpt-6.2-sol": "GPT-6.2-Sol", "gpt-6.1-terra": "GPT-6.1-Terra", "gpt-6-luna": "GPT-6-Luna"}
# 화면에서 고르지 않게 하는 추론 강도(사용자 지시, 2026-12-09: max 이상 제외). 러너는 Codex가 받는 값을 그대로 받는다.
HIDDEN_EFFORTS = ("max", "ultra")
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
EXAMPLE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,40}\Z")  # 사전 실행 기록의 폴더 이름
MAX_OUTPUT_CHARS = 4000  # 화면에 보내는 명령 출력의 길이. 전체는 블록 폴더의 events.jsonl에서 본다.
MAX_FAILURES = 50  # 결과 화면에 보내는 틀린 테스트 수. 전체는 실행 폴더의 final/grade.json에서 본다.
# --fake-codex: 모델을 부르지 않는 가짜 Codex(러너 테스트의 것). 사건 사이에 쉬어서 화면으로 진행을 볼 수 있게 한다.
FAKE_CODEX = Path(__file__).resolve().parents[1] / "runner-tests" / "fake_codex.py"
FAKE_CODEX_DELAY = "0.6"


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

    def __init__(self, paths: Paths, settings: Settings | None = None) -> None:
        self.paths = paths
        self.settings = settings  # None이면 실행할 때 settings.json을 읽는다
        self.lock = threading.Lock()
        self.live: LiveRun | None = None

    @property
    def draft_file(self) -> Path:
        """수강생이 짜고 있는 파이프라인. 실행 기록과 같은 곳(work_root)에 둔다."""
        return self.paths.work_root / "my-pipeline" / "pipeline.json"

    def roles(self) -> dict:
        """작업 종류마다 늘 들어가는 역할 지침(prompts/role-*.md). 화면의 "기본 역할 지침 보기"가 보여 준다."""
        texts = {}
        for kind, name in ROLE_FILES.items():
            try:
                texts[kind] = (self.paths.prompts / name).read_text(encoding="utf-8").strip()
            except OSError:
                texts[kind] = ""
        return texts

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
            "defaults": {"model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT},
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

    def _run_folder(self, run_id: str) -> Path:
        if not RUN_ID.fullmatch(run_id):
            raise KeyError(run_id)
        folder = self.paths.run_history / run_id
        if not folder.is_dir():
            raise KeyError(run_id)
        return folder

    # -- 사전 실행 기록 (튜토리얼이 결과 화면에 보여 준다. examples/ 아래 폴더 하나가 기록 하나) ------------

    def examples(self) -> list[dict]:
        """사전 실행 기록 전부, 폴더 이름순. id는 폴더 이름이다."""
        root = self.paths.examples
        found = []
        for folder in sorted(root.iterdir()) if root.is_dir() else []:
            summary = load_summary(folder) if folder.is_dir() and EXAMPLE_ID.fullmatch(folder.name) else None
            if summary is not None:
                found.append({**summary, "id": folder.name})
        return found

    def example_detail(self, example_id: str) -> dict:
        """사전 실행 기록 하나. 실행 기록과 같은 모양으로 돌려준다(결과 화면이 그대로 그린다)."""
        if not EXAMPLE_ID.fullmatch(example_id):
            raise KeyError(example_id)
        folder = self.paths.examples / example_id
        if load_summary(folder) is None:
            raise KeyError(example_id)
        detail = self._detail(folder, example_id, 0)
        detail["summary"] = {**detail["summary"], "id": example_id}
        return detail

    def run_detail(self, run_id: str, after: int = 0) -> dict:
        """실행 화면이 1초마다 묻는 것. 블록마다의 Codex 기록(blocks/NN-X/events.jsonl)을 이어 붙여
        실행 전체에서 몇 번째 일인지(index)와 어느 블록의 일인지(block)를 붙인다. after보다 뒤의 일만 보낸다."""
        return self._detail(self._run_folder(run_id), run_id, after)

    def _detail(self, folder: Path, run_id: str, after: int) -> dict:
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
# HTTP
# ---------------------------------------------------------------------------


def make_handler(practice: Practice, site_dir: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "PracticeSite"
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args) -> None:  # 요청마다 터미널에 찍지 않는다.
            return

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: object, status: int = 200) -> None:
            self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _error(self, status: int, message: str) -> None:
            self._json({"error": message}, status)

        # -- 이 PC의 이 화면에서 온 요청만 받는다 --

        def _allowed(self) -> bool:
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
                elif parts == ["api", "state"]:
                    self._json(practice.state())
                elif parts == ["api", "pipeline"]:
                    self._json(practice.pipeline())
                elif parts == ["api", "spec"]:
                    self._json(practice.spec())
                elif parts == ["api", "runs"]:
                    self._json({"runs": practice.runs(), "running": practice.running_id()})
                elif len(parts) == 3 and parts[:2] == ["api", "runs"]:
                    after = int(parse_qs(url.query).get("after", ["0"])[0])
                    self._json(practice.run_detail(parts[2], after))
                elif parts == ["api", "examples"]:
                    self._json({"examples": practice.examples()})
                elif len(parts) == 3 and parts[:2] == ["api", "examples"]:
                    self._json(practice.example_detail(parts[2]))
                else:
                    self._error(404, "없는 주소입니다.")
            except KeyError:
                self._error(404, "찾을 수 없습니다.")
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
                self._json(practice.save_pipeline(blocks))
            except OSError as error:
                self._error(400, str(error))

        def do_POST(self) -> None:
            if not self._allowed():
                return
            parts = [part for part in urlparse(self.path).path.split("/") if part]
            data = self._body()
            if data is None:
                return
            try:
                if parts == ["api", "pipeline", "reset"]:
                    self._json(practice.reset_pipeline())
                elif parts == ["api", "runs"]:
                    self._json({"id": practice.start(data.get("blocks"))}, 201)
                elif parts == ["api", "stop"]:
                    self._json({"stopping": practice.stop()})
                else:
                    self._error(404, "없는 주소입니다.")
            except Busy as error:
                self._error(409, str(error))
            except (ValueError, NotReady, CodexNotFound, RuntimeError) as error:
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


def serve(port: int = 8765, open_browser: bool = True, paths: Paths | None = None, settings: Settings | None = None) -> int:
    practice = Practice(paths or Paths.for_root(), settings)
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
        server.server_close()
        print("사이트를 닫았습니다.", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="실습 사이트를 이 PC에서 연다.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않는다")
    parser.add_argument("--fake-codex", action="store_true", help="모델을 부르지 않는 가짜 Codex로 실행한다(화면 확인용)")
    args = parser.parse_args(argv)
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
