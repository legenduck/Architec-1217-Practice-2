"""채점용 pytest 플러그인: 테스트가 프로그램을 실행하려 할 때, 프로그램을 새로 띄우지 않고 main(argv)를 부른다.

과제의 프로그램은 l2m.py의 main(argv) 함수다(시작 파일 tasks/l2m/starter/l2m.py와 공통 지침이 정한다).
  - argv: 프로그램 이름을 뺀 명령줄 인자
  - 반환값: 종료 코드(성공 0, 오류는 0이 아닌 값)
  - 결과는 표준 출력에, 오류는 표준 오류에 쓴다
  - 한 프로세스에서 여러 번 불릴 수 있다

과제의 테스트는 테스트마다 `subprocess.run([python, l2m.py, 인자…], capture_output=True, text=True, cwd=폴더, timeout=10)`으로
프로그램을 실행한다(tests/helpers.py의 run_l2m_raw). 이 플러그인은 그 호출을 받아서, 프로그램을 한 번만 불러온 뒤
테스트마다 main(인자)를 부르고, 종료 코드·표준 출력·표준 오류를 같은 모양(CompletedProcess)으로 돌려준다.
테스트가 실행할 폴더(cwd)를 정해 주면 그 폴더로 옮겨서 부른다(프로그램이 결과 파일을 그 폴더에 쓴다). 부른 뒤에는 원래 폴더로 돌아온다.
과제의 테스트 파일은 고치지 않는다.

테스트마다 Python을 새로 띄우면, 프로세스를 띄우는 데 오래 걸리는 PC에서 채점이 몇 분씩 걸린다
(교육장 PC에서 테스트 336개에 8분, 2026-12-10, 앞선 과제). 함수를 부르면 채점하는 동안 띄우는 프로세스는 pytest 하나다.

종료 코드는 시작 파일의 맨 아래 줄 `sys.exit(main(sys.argv[1:]))`이 내는 것과 같게 정한다:
정수를 돌려주면 그 값, 아무것도 돌려주지 않으면 0, main 안에서 sys.exit(n)을 부르면 n, 예외가 나면 1.

main이 없거나 프로그램을 불러오지 못하면 모든 실행이 실패다(종료 코드 1, 표준 오류에 이유).

채점기(runner/grade.py)가 이 폴더를 PYTHONPATH에 넣고 `-p practice_main_caller`로 부른다.
"""

import importlib.util
import inspect
import io
import json
import os
import shlex
import subprocess
import sys
import traceback
from pathlib import Path

import pytest

REPORT_VARIABLE = "PRACTICE_GRADING_REPORT"
# 프로그램을 불러올 때 붙이는 모듈 이름. 프로그램 파일의 이름("l2m")으로 하면 안 된다: 프로그램이 같은 폴더에
# l2m/ 폴더(패키지)를 두고 `from l2m.cli import …`처럼 쓰면, 그 이름이 프로그램 파일 자신을 가리키게 되어 가져오지 못한다.
MODULE_NAME = "practice_program_under_test"


class Kept(io.BytesIO):
    """프로그램이 닫아도 그때까지 쓴 내용을 잃지 않는 출력 버퍼."""

    kept = None

    def close(self) -> None:
        if self.kept is None:
            self.kept = self.getvalue()
        super().close()

    def content(self) -> bytes:
        return self.getvalue() if self.kept is None else self.kept


def text_stream(errors: str):
    """프로그램에 줄 표준 출력(또는 표준 오류). 진짜와 같이 글자를 UTF-8로 받고, buffer와 reconfigure도 쓸 수 있다."""
    raw = Kept()
    return raw, io.TextIOWrapper(raw, encoding="utf-8", errors=errors, newline="\n", write_through=True)


def exit_code(value: object, errors) -> int:
    """sys.exit(value)가 내는 종료 코드."""
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    print(value, file=errors)
    return 1


class MainCaller:
    def __init__(self, script: str) -> None:
        self.script = script
        self.folder = os.path.dirname(os.path.abspath(script))
        self.calls = 0
        self.problem = ""  # main을 부를 수 없는 이유. 비어 있으면 부를 수 있다
        self.main = None
        self._load()

    def _load(self) -> None:
        """프로그램을 한 번 불러온다. 모듈로 가져오는 것이라 맨 아래의 `if __name__ == "__main__":`은 실행되지 않는다."""
        if not os.path.isfile(self.script):
            self.problem = f"{os.path.basename(self.script)} 파일이 없습니다."
            return
        sys.path.insert(0, self.folder)  # 프로그램이 같은 폴더의 자기 모듈을 가져올 수 있게
        try:
            spec = importlib.util.spec_from_file_location(MODULE_NAME, self.script)
            module = importlib.util.module_from_spec(spec)
            sys.modules[MODULE_NAME] = module
            spec.loader.exec_module(module)
        except BaseException:  # 문법 오류, 가져올 수 없는 모듈, 불러오는 중에 끝내 버리는 프로그램(sys.exit)
            sys.modules.pop(MODULE_NAME, None)
            self.problem = f"{os.path.basename(self.script)}를 불러오지 못했습니다.\n" + traceback.format_exc(limit=-3)
            return
        main = getattr(module, "main", None)
        if not callable(main):
            self.problem = f"{os.path.basename(self.script)}에 main(argv) 함수가 없습니다."
            return
        try:
            inspect.signature(main).bind([])
        except TypeError:
            self.problem = f"{os.path.basename(self.script)}의 main이 인자 목록(argv) 하나를 받는 모양이 아닙니다."
            return
        except ValueError:  # 모양을 알 수 없는 함수는 그대로 불러 본다
            pass
        self.main = main

    def call(self, command: list[str], cwd=None) -> subprocess.CompletedProcess:
        """main(인자)를 한 번 부르고, 프로그램을 실행한 결과와 같은 모양으로 돌려준다."""
        self.calls += 1
        if self.main is None:
            return subprocess.CompletedProcess(command, 1, "", self.problem + "\n")
        arguments = list(command[2:])
        raw_out, out = text_stream("surrogateescape")
        raw_err, err = text_stream("backslashreplace")
        before = (sys.stdout, sys.stderr, sys.argv, os.getcwd())
        if cwd is not None:
            os.chdir(cwd)  # 테스트가 정해 준 폴더에서 실행한다. 없는 폴더면 프로그램을 띄울 때처럼 오류가 난다
        sys.stdout, sys.stderr = out, err
        sys.argv = [self.script, *arguments]  # 인자를 argv가 아니라 sys.argv에서 읽는 프로그램도 같은 값을 본다
        try:
            code = exit_code(self.main(arguments), err)
        except SystemExit as error:
            code = exit_code(error.code, err)
        except Exception:
            traceback.print_exc(file=err)
            code = 1
        finally:
            # 프로그램이 표준 출력을 바꿔 끼웠으면 그것부터 비운다.
            for stream in (sys.stdout, sys.stderr, out, err):
                try:
                    stream.flush()
                except Exception:
                    pass
            sys.stdout, sys.stderr, sys.argv = before[:3]
            try:
                os.chdir(before[3])
            except OSError:
                pass
        return subprocess.CompletedProcess(command, code, raw_out.content().decode("utf-8", "replace"), raw_err.content().decode("utf-8", "replace"))

    def report(self) -> dict:
        return {"calls": self.calls, "main": self.main is not None, "problem": self.problem}


def pytest_configure(config) -> None:
    # 과제의 테스트는 결과 비교를 tests/helpers.py의 함수 안에서 한다. pytest는 테스트 파일의 assert만 풀어서 보여 주므로,
    # 그대로면 틀린 이유가 "AssertionError" 한마디로만 남는다. helpers도 풀어 보이게 해서 실제 값과 기대한 값이 남게 한다.
    pytest.register_assert_rewrite("helpers")
    entry = shlex.split(config.getoption("--entrypoint"))  # [python, 프로그램 파일의 경로]
    caller = MainCaller(entry[1])
    original = subprocess.run

    def run(*popenargs, **kwargs):
        command = popenargs[0] if len(popenargs) == 1 else None
        if isinstance(command, list) and command[: len(entry)] == entry and kwargs.get("capture_output") and kwargs.get("text"):
            return caller.call(command, kwargs.get("cwd"))
        return original(*popenargs, **kwargs)

    subprocess.run = run
    config._practice_main_caller = (caller, original)


def pytest_unconfigure(config) -> None:
    held = getattr(config, "_practice_main_caller", None)
    if held is None:
        return
    caller, original = held
    subprocess.run = original
    target = os.environ.get(REPORT_VARIABLE)
    if target:
        try:
            Path(target).write_text(json.dumps(caller.report(), ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
