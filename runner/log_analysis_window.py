"""새 콘솔 창 안에서 대화형 Codex를 띄운다. 사이트의 대화 칸이 안 될 때 쓰는 길이다(runner/log_analysis.py의 open_window).

실행:  python -m runner.log_analysis_window <명령이 적힌 JSON 파일>

창 맨 위에 이 창이 무엇을 하는 곳인지 안내를 찍고, 그 아래에 Codex를 띄운다. Codex는 앞서 찍힌 글을 가리지 않는
옵션(--no-alt-screen)으로 뜨므로 안내가 계속 보인다.
Codex가 끝난 뒤에도 창을 닫지 않고 기다린다. Codex가 바로 끝났다면 그 이유를 읽을 수 있어야 하기 때문이다.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .run_codex import child_environment

# 창 맨 위에 찍는 안내. 사이트의 대화 칸이 처음에 보여 주는 안내(site/analysis.js의 INTRO)와 같은 내용이다.
INTRO = (
    "[Codex 로그 분석] 실행 {run}",
    "",
    "이 실행의 기록을 Codex가 읽고 질문에 답변합니다.",
    "작업 설계, 작업별 요청문과 Codex의 수행 기록, 산출물, 테스트 결과, 최종 코드를 참고합니다.",
    "히든 테스트의 입력과 기대 출력은 제공되지 않습니다.",
    "",
    "아래에 Codex 입력란이 나타나면 질문을 입력하고 Enter 키를 눌러 주세요.",
    "종료하려면 이 창을 닫으면 됩니다.",
)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("사용법: python -m runner.log_analysis_window <명령이 적힌 JSON 파일>", file=sys.stderr)
        return 2
    try:
        spec = json.loads(Path(args[0]).read_text(encoding="utf-8"))
        command, folder, run_id = list(spec["command"]), str(spec["folder"]), str(spec["run"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"명령 파일을 읽을 수 없습니다: {error}", file=sys.stderr)
        code = 2
    else:
        if os.name == "nt":
            os.system(f"title Codex 로그 분석 {run_id}")
        print("\n".join(INTRO).format(run=run_id))
        print(flush=True)
        try:
            code = subprocess.call(command, cwd=folder, env=child_environment())
        except OSError as error:
            print(f"Codex를 실행하지 못했습니다: {error}", file=sys.stderr)
            code = 2
        except KeyboardInterrupt:
            code = 130
        print()
        print(f"Codex가 종료되었습니다(종료 코드 {code}).")
    try:
        input("Enter 키를 누르면 이 창이 닫힙니다.")
    except (EOFError, KeyboardInterrupt):
        pass
    return code


if __name__ == "__main__":
    raise SystemExit(main())
