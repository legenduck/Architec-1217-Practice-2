"""가짜 Codex. 모델을 부르지 않고 `codex exec --json`과 같은 형식의 이벤트를 내보낸다.

블록 종류는 -o로 받은 마지막 메시지 파일이 든 폴더 이름(…/blocks/03-I/last-message.txt)에서 알아낸다.
  P: plan.md, R: review.md, I: logql.py와 메시지.md를 작업 폴더에 쓴다.
  산출물에는 시작할 때 작업 폴더 맨 위에 있던 파일 목록을 적는다(무엇이 보였는지 확인하려고).
  P·R은 touched.txt도 써 본다. 러너가 복사본에서 돌리므로 작업 폴더에는 남지 않아야 한다.

환경 변수 FAKE_CODEX_MODE로 동작을 고른다. FAKE_CODEX_ONLY에 블록 종류(P, I, R)를 적으면 그 종류에서만 그렇게 하고,
나머지 종류는 ok로 동작한다.
  ok         정상 (기본)
  no-output  아무것도 쓰지 않고 정상 종료
  fail       실패 이벤트를 내고 종료 코드 3
  slow       오래 걸림 (제한 시간, 중단 시험용)
  garbage    JSON이 아닌 줄을 섞음
FAKE_CODEX_DELAY에 초를 적으면 사건 하나를 낼 때마다 그만큼 쉰다(사이트를 --fake-codex로 열어 화면으로 진행을 볼 때).
FAKE_CODEX_SESSIONS=1이면 진짜 Codex처럼 CODEX_HOME/sessions 아래에 세션 기록(모델 호출마다의 token)을 남긴다.
그러면 사이트가 모델 호출 수와 환산 비용을 보여 줄 수 있다. 이때는 실행마다 다른 thread id를 쓰고 token을 40배로 적는다.
"""

import json
import os
import secrets
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

THREAD_ID = "0199aaaa-bbbb-7ccc-8ddd-eeeeeeee0001"
SESSIONS = os.environ.get("FAKE_CODEX_SESSIONS") == "1"
SCALE = 40 if SESSIONS else 1
# 모델 호출 두 번(입력, cache 재사용, 출력). 합계가 turn.completed의 usage와 같다.
CALLS = [(400, 0, 20), (600, 600, 30)]
# I가 쓰는 프로그램: 언제나 종료 코드 1. 출력을 보는 테스트는 틀리고, 오류를 기대하는 테스트는 맞는다.
PROGRAM = "import sys\nsys.exit(1)\n"


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)
    time.sleep(float(os.environ.get("FAKE_CODEX_DELAY") or 0))


def record_call(session: Path | None, number: int) -> None:
    """세션 기록에 모델 호출 하나의 token을 덧붙인다(진짜 Codex의 token_count 모양)."""
    if session is None:
        return
    given, cached, output = (value * SCALE for value in CALLS[number])
    so_far = sum(call[0] for call in CALLS[: number + 1]) * SCALE
    info = {
        "total_token_usage": {"input_tokens": so_far},
        "last_token_usage": {"input_tokens": given, "cached_input_tokens": cached, "cache_write_input_tokens": 0, "output_tokens": output},
    }
    with session.open("a", encoding="utf-8") as file:
        file.write(json.dumps({"type": "event_msg", "payload": {"type": "token_count", "info": info}}) + "\n")


def main() -> int:
    args = sys.argv[1:]
    if "--version" in args:
        print("codex-cli 0.0.0-fake")
        return 0
    # start.py가 부르는 것: 로그인 확인과 샌드박스 확인(실습 1의 가짜 Codex와 같다).
    if args[:2] == ["login", "status"]:
        if os.environ.get("FAKE_CODEX_MODE") == "logged-out":
            print("Not logged in")
            return 1
        print("Logged in using ChatGPT")
        return 0
    if args[:1] == ["sandbox"]:
        if os.environ.get("FAKE_CODEX_MODE") == "sandbox-fail":
            print("가짜 샌드박스 오류: 샌드박스를 만들 수 없습니다.", file=sys.stderr)
            return 1
        command = args[args.index("--") + 1 :]
        return subprocess.run(command, cwd=args[args.index("-C") + 1]).returncode
    workspace = Path(args[args.index("-C") + 1])
    last_message = Path(args[args.index("-o") + 1])
    kind = last_message.parent.name.split("-")[-1]
    only = os.environ.get("FAKE_CODEX_ONLY")
    mode = os.environ.get("FAKE_CODEX_MODE", "ok") if not only or only == kind else "ok"
    prompt = sys.stdin.read()
    seen = sorted(path.name for path in workspace.iterdir())

    thread_id = f"0199aaaa-bbbb-7ccc-8ddd-{secrets.token_hex(6)}" if SESSIONS else THREAD_ID
    session = None
    if SESSIONS:
        now = datetime.now()
        folder = Path(os.environ["CODEX_HOME"]) / "sessions" / now.strftime("%Y/%m/%d")
        folder.mkdir(parents=True, exist_ok=True)
        session = folder / f"rollout-{now.strftime('%Y-%m-%dT%H-%M-%S')}-{thread_id}.jsonl"
    emit({"type": "thread.started", "thread_id": thread_id})
    record_call(session, 0)
    emit({"type": "turn.started"})
    emit({"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": "시작하겠습니다."}})
    if mode == "garbage":
        print("이 줄은 JSON이 아닙니다", flush=True)
    listing = {
        "id": "item_1",
        "type": "command_execution",
        "command": '"C:\\\\WINDOWS\\\\system32\\\\cmd.exe" /c \'dir /b\'',
        "aggregated_output": "\n".join(seen),
        "exit_code": 0,
        "status": "completed",
    }
    emit({"type": "item.completed", "item": listing})

    if mode == "slow":
        time.sleep(120)
    if mode == "fail":
        emit({"type": "turn.failed", "error": {"message": "가짜 실패"}})
        return 3
    if mode in ("ok", "garbage"):
        note = "보인 파일: " + ", ".join(seen) + "\n"
        written = []
        if kind == "P":
            written += [("plan.md", "# 계획\n" + note)]
        elif kind == "R":
            written += [("review.md", "# 리뷰\n" + note)]
        elif kind == "I":
            program = workspace / "logql.py"
            before = program.read_text(encoding="utf-8") if program.exists() else PROGRAM
            written += [("logql.py", before + "# 고침\n"), ("메시지.md", "# 한 일\n" + note)]
        if kind in ("P", "R"):
            written += [("touched.txt", "코드를 고쳐 보려 함\n")]
        for name, text in written:
            (workspace / name).write_text(text, encoding="utf-8")
        emit(
            {
                "type": "item.completed",
                "item": {
                    "id": "item_2",
                    "type": "file_change",
                    "changes": [{"path": str(workspace / name), "kind": "add"} for name, _ in written],
                    "status": "completed",
                },
            }
        )

    record_call(session, 1)
    message = f"요청({len(prompt)}자)을 처리했습니다."
    last_message.write_text(message, encoding="utf-8")
    emit({"type": "item.completed", "item": {"id": "item_3", "type": "agent_message", "text": message}})
    emit(
        {
            "type": "turn.completed",
            "usage": {
                "input_tokens": 1000 * SCALE,
                "cached_input_tokens": 600 * SCALE,
                "cache_write_input_tokens": 0,
                "output_tokens": 50 * SCALE,
                "reasoning_output_tokens": 0,
            },
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
