"""채점이 프로그램을 띄우지 않고 l2m.py의 main(argv)를 부른다.

과제의 프로그램은 main(argv) 함수다(시작 파일 tasks/l2m/starter/l2m.py와 공통 지침이 정한다).
규칙대로 만든 프로그램은 함수를 부른 결과가, `python l2m.py 인자…`로 띄운 결과와 같다.
main이 없거나 프로그램을 불러오지 못하면 모든 실행이 실패다.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from runner.grade import MAIN_CALLER_DIR, _environment, grade

sys.path.insert(0, str(MAIN_CALLER_DIR))
from practice_main_caller import MainCaller  # noqa: E402

TAIL = '\n\nif __name__ == "__main__":\n    sys.exit(main(sys.argv[1:]))\n'
# main(argv)의 본문: 입력 파일을 줄마다 앞뒤 공백만 떼어, 지금 폴더의 <이름>.md(또는 -o로 받은 경로)에 쓴다.
COPY = """
from pathlib import Path
source = Path(argv[0])
lines = [line.strip() for line in source.read_text(encoding="utf-8").splitlines()]
target = Path(argv[argv.index("-o") + 1]) if "-o" in argv else Path.cwd() / (source.stem + ".md")
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text("\\n".join(lines) + "\\n", encoding="utf-8")
return 0
"""


def program(folder: Path, body: str, extra: dict | None = None) -> Path:
    """main(argv)의 본문만 받아 l2m.py를 만든다."""
    folder.mkdir(parents=True, exist_ok=True)
    lines = "\n".join("    " + line for line in body.strip().splitlines())
    (folder / "l2m.py").write_text(f"import sys\n\n\ndef main(argv):\n{lines}{TAIL}", encoding="utf-8")
    for name, text in (extra or {}).items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder / "l2m.py"


def both(script: Path, *arguments: str) -> tuple:
    """(함수를 부른 결과, 진짜로 띄운 결과). 각각 (종료 코드, 표준 출력, 표준 오류).
    진짜로 띄우는 쪽은 채점할 때의 환경(출력을 UTF-8로 쓰게 하는 설정)으로 띄운다. 윈도우에서는 그 설정이 없으면
    프로그램이 한글을 그 PC의 인코딩으로 써서, 같은 글이 다른 바이트가 된다."""
    command = [sys.executable, str(script), *arguments]
    called = MainCaller(str(script)).call(command)
    launched = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=30, env=_environment())
    return (called.returncode, called.stdout, called.stderr), (launched.returncode, launched.stdout, launched.stderr)


SAME = {
    "결과를 출력하고 0을 돌려준다": 'print("인자", argv)\nreturn 0',
    "오류를 알리고 1을 돌려준다": 'print("Error: cannot read \'없는 파일.tex\'", file=sys.stderr)\nreturn 1',
    "아무것도 돌려주지 않는다": 'print("ok")',
    "큰 종료 코드": "return 3",
    "main 안에서 sys.exit을 부른다": 'print("before")\nsys.exit(2)',
    "인자를 sys.argv에서 읽는다": 'print(sys.argv[1:])\nreturn 0',
    "표준 출력의 인코딩을 바꾼다": 'sys.stdout.reconfigure(encoding="utf-8")\nprint("가나다")\nreturn 0',
    "버퍼에 직접 쓴다": 'sys.stdout.buffer.write("가나다\\n".encode("utf-8"))\nreturn 0',
    "자기 폴더의 모듈을 쓴다": 'import helper\nprint(helper.VALUE)\nreturn 0',
    "출력 파일에 쓴다": 'open(argv[1], "w", encoding="utf-8").write("[]")\nreturn 0',
}


@pytest.mark.parametrize("name", sorted(SAME))
def test_calling_main_gives_what_launching_the_program_gives(tmp_path: Path, name: str) -> None:
    script = program(tmp_path / "p", SAME[name], {"helper.py": "VALUE = 'from helper'\n"})
    called, launched = both(script, "--output", str(tmp_path / "out.json"), "값 하나")
    assert called == launched


def test_an_exception_in_main_is_a_failed_run(tmp_path: Path) -> None:
    script = program(tmp_path / "p", 'raise ValueError("틀린 값")')
    called, launched = both(script)
    assert called[0] == launched[0] == 1 and called[1] == launched[1] == ""
    assert "ValueError: 틀린 값" in called[2] and "ValueError: 틀린 값" in launched[2]


def test_one_failing_call_does_not_stop_the_next(tmp_path: Path) -> None:
    script = program(tmp_path / "p", 'if argv == ["boom"]:\n    raise RuntimeError("boom")\nprint("ok")\nreturn 0')
    caller = MainCaller(str(script))
    command = [sys.executable, str(script)]
    assert caller.call(command + ["boom"]).returncode == 1
    after = caller.call(command + ["fine"])
    assert (after.returncode, after.stdout) == (0, "ok\n")
    assert caller.report() == {"calls": 2, "main": True, "problem": ""}


def test_the_program_is_loaded_once_and_keeps_its_module_state(tmp_path: Path) -> None:
    """프로그램은 한 번만 불러온다. 전역 값은 호출 사이에 남는다(남기지 않는 것은 프로그램의 몫이다)."""
    folder = tmp_path / "p"
    folder.mkdir()
    (folder / "l2m.py").write_text("CALLS = []\n\ndef main(argv):\n    CALLS.append(1)\n    print(len(CALLS))\n    return 0\n", encoding="utf-8")
    caller = MainCaller(str(folder / "l2m.py"))
    command = [sys.executable, str(folder / "l2m.py")]
    assert [caller.call(command).stdout for _ in range(3)] == ["1\n", "2\n", "3\n"]


@pytest.mark.parametrize(
    "source, problem",
    [
        (None, "l2m.py 파일이 없습니다."),
        ("print('no function here')\n", "l2m.py에 main(argv) 함수가 없습니다."),
        ("def main():\n    return 0\n", "l2m.py의 main이 인자 목록(argv) 하나를 받는 모양이 아닙니다."),
        ("def main(:\n    pass\n", "l2m.py를 불러오지 못했습니다."),
        ("import sys\nsys.exit(1)\n", "l2m.py를 불러오지 못했습니다."),
        ("import no_such_module_here\n\ndef main(argv):\n    return 0\n", "l2m.py를 불러오지 못했습니다."),
    ],
)
def test_a_program_without_a_callable_main_fails_every_run(tmp_path: Path, source: str | None, problem: str) -> None:
    folder = tmp_path / "p"
    folder.mkdir()
    if source is not None:
        (folder / "l2m.py").write_text(source, encoding="utf-8")
    caller = MainCaller(str(folder / "l2m.py"))
    done = caller.call([sys.executable, str(folder / "l2m.py"), "--query", "x"])
    assert done.returncode == 1 and done.stdout == "" and done.stderr.startswith(problem)
    assert caller.report()["main"] is False and caller.report()["problem"].startswith(problem)


def test_a_program_may_keep_its_code_in_a_package_named_like_the_script(tmp_path: Path) -> None:
    """l2m.py 옆에 l2m/ 폴더(패키지)를 두고 거기서 가져와도 된다. 진짜로 띄웠을 때와 같다."""
    folder = tmp_path / "p"
    (folder / "l2m").mkdir(parents=True)
    (folder / "l2m" / "__init__.py").write_text("", encoding="utf-8")
    (folder / "l2m" / "cli.py").write_text("def run(argv):\n    print('from package', argv)\n    return 0\n", encoding="utf-8")
    (folder / "l2m.py").write_text(f"import sys\nfrom l2m.cli import run\n\n\ndef main(argv):\n    return run(argv){TAIL}", encoding="utf-8")
    called, launched = both(folder / "l2m.py", "a")
    assert called == launched == (0, "from package ['a']\n", "")


def test_the_starter_file_is_a_program_that_is_not_implemented_yet(paths, tmp_path: Path) -> None:
    """시작 파일 그대로면 모든 실행이 실패다(main은 있지만 구현이 없다)."""
    starter = paths.task / "starter" / "l2m.py"
    called, launched = both(starter, "notes.tex")
    assert called[0] == launched[0] == 1
    assert "NotImplementedError" in called[2] and "NotImplementedError" in launched[2]


# ---- 채점 전체 ----


def test_grading_calls_main_for_every_test(tmp_path: Path) -> None:
    """1단계 테스트 30개를 채점하면 main을 30번 부르고, 프로그램을 띄우지 않는다."""
    # 입력 파일을 줄마다 앞뒤 공백만 떼어 그대로 결과 파일에 쓰는 프로그램: 맞는 테스트와 틀리는 테스트가 섞인다.
    program(tmp_path / "p", COPY)
    result = grade(tmp_path / "p", 1, tmp_path / "out")
    assert result["status"] == "failed" and result["total"] == 30
    assert 0 < result["passed"] < 30
    assert result["program"] == {"calls": 30, "main": True, "problem": ""}


def test_main_runs_in_the_folder_the_test_names(tmp_path: Path) -> None:
    """테스트가 실행할 폴더(cwd)를 정해 주면 그 폴더에서 부른다. 결과 파일이 그 폴더에 생기고, 부른 뒤에는 원래 폴더로 돌아온다."""
    script = program(tmp_path / "p", COPY)
    work = tmp_path / "work"
    work.mkdir()
    (work / "notes.tex").write_text("  Simple line.  \n", encoding="utf-8")
    here = Path.cwd()
    done = MainCaller(str(script)).call([sys.executable, str(script), str(work / "notes.tex")], str(work))
    assert done.returncode == 0 and (work / "notes.md").read_text(encoding="utf-8") == "Simple line.\n"
    assert Path.cwd() == here and not (here / "notes.md").exists()


def test_grading_a_program_without_main_says_why(tmp_path: Path) -> None:
    """main이 없으면 모든 테스트가 틀리고, 왜 실행하지 못했는지가 결과에 남는다."""
    folder = tmp_path / "p"
    folder.mkdir()
    (folder / "l2m.py").write_text("import sys\nprint('[]')\n", encoding="utf-8")
    result = grade(folder, 1, tmp_path / "out")
    assert result["status"] == "failed" and result["passed"] == 0 and result["total"] == 30
    assert result["program"]["main"] is False and result["program"]["problem"] == "l2m.py에 main(argv) 함수가 없습니다."
    failed = next(test for test in result["tests"] if test["status"] == "failed")
    assert "main(argv) 함수가 없습니다" in failed["message"]
