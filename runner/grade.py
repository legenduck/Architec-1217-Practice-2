"""채점: 프로그램 폴더를 과제의 1~N단계 테스트로 채점하고, 묶음별 통과 수와 전체 수를 낸다.

블록 사이의 테스트(T)와 파이프라인이 끝난 뒤의 최종 채점(N=5)이 함께 쓴다.

채점 방식은 벤치마크 원본 채점(SlopCodeBench evaluation/pytest_runner.py)과 인계메모 5절을 따른다.
  1. 프로그램 폴더를 채점 폴더로 복사하고, 그 안의 .evaluation_tests/에 과제 tests/의
     conftest.py, helpers.py, removed_tests.txt와 1~N단계의 test_checkpoint_*.py를 넣는다.
     이름에 단계 번호가 없는 테스트 파일(EXTRA_TESTS)은 정해 둔 단계부터 넣는다.
     removed_tests.txt에 적힌 테스트는 과제의 conftest.py가 채점에서 뺀다(인계메모 5절).
  2. 채점 폴더에 pytest.ini를 만들어 표시(error, functionality, regression)를 등록한다.
  3. 채점 폴더에서 pytest를 한 번 실행한다. 테스트 하나당 30초 제한(pytest-timeout),
     결과는 pytest-json-report로 받는다.
     테스트는 하나마다 프로그램을 한 번 실행한다. 원본은 그때마다 `python l2m.py 인자…`를 새로 띄우지만,
     여기서는 프로그램을 한 번 불러와 테스트마다 main(인자)를 부른다(runner/main_caller/). 과제의 프로그램이
     l2m.py의 main(argv) 함수이기 때문이다(시작 파일과 공통 지침이 정한다). 프로세스를 띄우는 데 오래 걸리는
     PC에서 채점이 몇 분씩 걸리던 것을 없앤다(교육장 PC에서 테스트 336개에 8분, 2026-12-10, 앞선 과제).
     main이 없거나 프로그램을 불러오지 못하면 모든 실행이 실패이고, 그 이유를 결과의 program에 남긴다.
  4. 테스트마다 묶음을 정한다. 이전 단계 파일이면 regression, 이번 단계 파일이면 표시에 따라
     error, regression, functionality, 표시가 없으면 core.
     skipped와 xfailed는 개수에서 빼고, xpassed는 통과, error는 실패로 센다.

환경 변수, 실행하는 Python(러너의 Python), 끝나면 채점 폴더를 지우는 것은 실습 1의 채점 방식을 따른다.
테스트는 언제나 과제 폴더의 원본을 쓴다. 프로그램 폴더에 .evaluation_tests가 있어도 복사하지 않는다.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TASK_DIR = REPO_ROOT / "tasks" / "l2m"

# config.yaml의 checkpoint_1 ~ checkpoint_5
CHECKPOINTS = 5
# 명세의 %%%ENTRYPOINT:entry_file%%%를 이 이름으로 바꿔 넘긴다.
ENTRY_FILE = "l2m.py"
# config.yaml의 timeout. 테스트 하나당 제한(초).
TEST_TIMEOUT = 30
# 이름에 단계 번호가 없는 테스트 파일과 그 파일을 넣는 단계. 인계 때 새로 넣은 31개(test_added_cases.py)는
# 4~5단계의 기능(mkdocs 상자, exercice)을 쓰는 것이 대부분이라 5단계 테스트로 센다. 1~4단계만 채점할 때는 넣지 않는다.
EXTRA_TESTS = {"test_added_cases.py": 5}

GROUPS = ("core", "functionality", "error", "regression")
# 원본 채점이 pytest.ini에 등록하는 표시와 설명.
MARKERS = {
    "error": "error-handling / edge-case tests",
    "functionality": "non-core / nice-to-have tests",
    "regression": "regression tests from prior checkpoints",
}
# pytest-json-report의 outcome을 원본 채점의 상태로 바꾼다. 표에 없는 값은 error다.
STATUS = {
    "passed": "passed",
    "failed": "failed",
    "skipped": "skipped",
    "error": "error",
    "xfailed": "skipped",
    "xpassed": "passed",
}

# 테스트의 프로그램 실행을 main(argv) 호출로 바꾸는 pytest 플러그인이 있는 폴더와 그 이름.
# 플러그인은 프로그램을 불렀는지, 못 불렀다면 왜인지를 REPORT 파일에 적는다.
MAIN_CALLER_DIR = Path(__file__).resolve().parent / "main_caller"
MAIN_CALLER_PLUGIN = "practice_main_caller"
REPORT_VARIABLE = "PRACTICE_GRADING_REPORT"
PROGRAM_REPORT = "program.json"

# 채점 폴더로 복사하지 않는 것. 실행하면서 생긴 찌꺼기(실습 1과 같다)와 프로그램 쪽의 테스트 폴더.
IGNORED = shutil.ignore_patterns(
    "__pycache__", ".pytest_cache", "*.pyc", ".venv", ".mypy_cache", ".ruff_cache", ".evaluation_tests"
)
TEST_FILE = re.compile(r"test_checkpoint_\d+\.py")
PYTEST_INI = "[pytest]\ntestpaths = tests\nmarkers =\n" + "".join(
    f"    {name}: {description}\n" for name, description in MARKERS.items()
)


def entrypoint(python: str, program: Path) -> str:
    """--entrypoint 값. 과제의 conftest.py가 shlex.split으로 나누므로, 윈도우 경로의 역슬래시가
    사라지지 않게 /로 바꾸고, 공백이나 한글이 든 경로가 쪼개지지 않게 따옴표로 감싼다."""
    parts = (str(python), str(program / ENTRY_FILE))
    return " ".join(shlex.quote(part.replace("\\", "/")) for part in parts)


def _environment(program_report: Path | None = None) -> dict[str, str]:
    """지금 환경을 물려받는다(start.py가 정한 테스트 임시 폴더 등). 실습 1의 채점과 같다.
    pytest가 main(argv)를 부르는 플러그인을 찾을 수 있게 그 폴더를 PYTHONPATH에 넣는다."""
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    env.update(
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
    )
    env["PYTHONPATH"] = os.pathsep.join(item for item in (str(MAIN_CALLER_DIR), env.get("PYTHONPATH")) if item)
    if program_report is not None:
        env[REPORT_VARIABLE] = str(program_report)
    return env


def _build_grading_folder(program: Path, task_dir: Path, checkpoint: int, folder: Path) -> None:
    """프로그램 폴더 복사본 + .evaluation_tests(1~N단계 테스트) + pytest.ini."""
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(program, folder, ignore=IGNORED)
    tests = folder / ".evaluation_tests"
    tests.mkdir()
    wanted = {f"test_checkpoint_{number}.py" for number in range(1, checkpoint + 1)}
    for item in sorted((task_dir / "tests").iterdir()):
        if item.name == "__pycache__" or (TEST_FILE.fullmatch(item.name) and item.name not in wanted):
            continue
        if EXTRA_TESTS.get(item.name, 0) > checkpoint:
            continue
        if item.is_dir():
            shutil.copytree(item, tests / item.name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copyfile(item, tests / item.name)
    (folder / "pytest.ini").write_text(PYTEST_INI, encoding="utf-8")


def pytest_command(python: str, folder: Path, checkpoint: int, report: Path) -> list[str]:
    return [
        python, "-m", "pytest",
        # 플러그인 자동 로드를 끄므로 쓸 플러그인을 직접 부른다.
        "-p", "pytest_timeout",
        "-p", "pytest_jsonreport.plugin",
        "-p", MAIN_CALLER_PLUGIN,
        f"--entrypoint={entrypoint(python, folder)}",
        f"--checkpoint=checkpoint_{checkpoint}",
        "--confcutdir=.evaluation_tests",
        "--json-report",
        f"--json-report-file={report}",
        "--json-report-omit", "traceback", "streams", "log", "collectors", "warnings",
        f"--timeout={TEST_TIMEOUT}",
        # 원본 채점과 같다. 실패 메시지에 기대 출력과 실제 출력의 차이가 줄이지 않고 다 남는다.
        "-vv",
        "-p", "no:cacheprovider",
        ".evaluation_tests",
    ]  # fmt: skip


def _failure_message(entry: dict) -> str | None:
    """실패한 단계의 메시지. 원본 채점처럼 call, setup, teardown 순으로 찾는다."""
    for phase in ("call", "setup", "teardown"):
        data = entry.get(phase)
        if not isinstance(data, dict) or data.get("outcome") not in ("failed", "error"):
            continue
        for key in ("longreprtext", "longrepr", "crash", "message"):
            value = data.get(key)
            if value:
                return value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=True)
    return None


def _test_seconds(entry: dict) -> float | None:
    """테스트 하나에 걸린 시간(준비, 실행, 정리의 합, 초). 기록에 없으면 None."""
    values = [(entry.get(phase) or {}).get("duration") for phase in ("setup", "call", "teardown")]
    values = [value for value in values if isinstance(value, (int, float))]
    return round(sum(values), 4) if values else None


def classify(entry: dict, checkpoint: int) -> dict:
    """pytest-json-report의 테스트 하나를 단계, 묶음, 상태로 나눈다."""
    nodeid = str(entry.get("nodeid") or "")
    file_path = nodeid.split("::", 1)[0] if "::" in nodeid else ""
    current = f"checkpoint_{checkpoint}"
    found = re.search(r"test_([^/]+)\.py", file_path)
    test_checkpoint = found.group(1) if found else current
    if found and found.group(0) in EXTRA_TESTS:
        test_checkpoint = f"checkpoint_{EXTRA_TESTS[found.group(0)]}"
    markers = [word for word in entry.get("keywords") or [] if word in MARKERS]
    if test_checkpoint != current:
        group = "regression"
    elif "error" in markers:
        group = "error"
    elif "regression" in markers:
        group = "regression"
    elif "functionality" in markers:
        group = "functionality"
    else:
        group = "core"
    return {
        "name": nodeid,
        "checkpoint": test_checkpoint,
        "group": group,
        "status": STATUS.get(str(entry.get("outcome")), "error"),
        "message": _failure_message(entry),
        "seconds": _test_seconds(entry),
    }


def count_groups(results: list[dict]) -> dict:
    """묶음마다 통과 수와 전체 수. skipped는 세지 않는다."""
    groups = {name: {"passed": 0, "total": 0} for name in GROUPS}
    for result in results:
        if result["status"] == "skipped":
            continue
        groups[result["group"]]["total"] += 1
        if result["status"] == "passed":
            groups[result["group"]]["passed"] += 1
    return groups


def grade(
    program: Path,
    checkpoint: int,
    out_dir: Path,
    *,
    python: str = sys.executable,
    task_dir: Path = TASK_DIR,
) -> dict:
    """채점 결과를 돌려주고 out_dir/grade.json에도 남긴다. 프로그램 폴더는 건드리지 않는다.

    status: "passed" 모두 통과 / "failed" 틀린 것이 있음 / "error" 채점 자체를 못 함
    program: 프로그램의 main(argv)를 불렀는지. {"main": 부를 수 있었는가, "problem": 못 불렀다면 그 이유, "calls": 부른 횟수}
    seconds: 채점(pytest 한 번 실행)에 걸린 시간. tests의 항목마다 있는 seconds는 그 테스트 하나에 걸린 시간이다.
    """
    if not isinstance(checkpoint, int) or not 1 <= checkpoint <= CHECKPOINTS:
        raise ValueError(f"단계는 1~{CHECKPOINTS} 사이의 정수여야 합니다: {checkpoint!r}")
    out_dir.mkdir(parents=True, exist_ok=True)
    result: dict = {
        "status": "error",
        "checkpoint": checkpoint,
        "message": "",
        "passed": None,
        "total": None,
        "groups": None,
        "tests": [],
        "program": None,
        "seconds": None,
    }
    folder = out_dir / "grading"
    try:
        _build_grading_folder(Path(program), task_dir, checkpoint, folder)
        report = folder / "report.json"
        program_report = folder / PROGRAM_REPORT
        started = time.monotonic()
        done = subprocess.run(
            pytest_command(python, folder, checkpoint, report),
            cwd=folder,
            env=_environment(program_report),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        result["seconds"] = round(time.monotonic() - started, 2)
        output = (done.stdout + "\n" + done.stderr).strip()[-800:]
        if not report.exists():
            # pytest가 있는지는 채점이 안 됐을 때만 확인한다(start.bat이 시작할 때 이미 확인한다).
            # 미리 확인하면 채점할 때마다 Python을 한 번 더 띄우게 된다.
            probe = subprocess.run([python, "-m", "pytest", "--version"], capture_output=True, text=True, timeout=60)
            if probe.returncode != 0:
                raise RuntimeError("pytest가 설치되어 있지 않아 채점할 수 없습니다.")
            raise RuntimeError("채점 결과가 남지 않았습니다.\n" + output)
        try:
            result["program"] = json.loads(program_report.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result["program"] = None
        tests = json.loads(report.read_text(encoding="utf-8")).get("tests") or []
        if not tests:
            raise RuntimeError("테스트를 하나도 모으지 못했습니다.\n" + output)
        results = [classify(entry, checkpoint) for entry in tests]
        groups = count_groups(results)
        passed = sum(group["passed"] for group in groups.values())
        total = sum(group["total"] for group in groups.values())
        result.update(
            status="passed" if total and passed == total else "failed",
            passed=passed,
            total=total,
            groups=groups,
            tests=results,
        )
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        result["message"] = str(error)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    (out_dir / "grade.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
