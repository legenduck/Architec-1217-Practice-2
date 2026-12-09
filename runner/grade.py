"""채점: 프로그램 폴더를 과제의 1~N단계 테스트로 채점하고, 묶음별 통과 수와 전체 수를 낸다.

블록 사이의 테스트(T)와 파이프라인이 끝난 뒤의 최종 채점(N=5)이 함께 쓴다.

채점 방식은 벤치마크 원본 채점(SlopCodeBench evaluation/pytest_runner.py)과 인계메모 5절을 따른다.
  1. 프로그램 폴더를 채점 폴더로 복사하고, 그 안의 .evaluation_tests/에 과제 tests/의
     conftest.py, utils.py, data/와 1~N단계의 test_checkpoint_*.py를 넣는다.
  2. 채점 폴더에 pytest.ini를 만들어 표시(error, functionality, regression)를 등록한다.
  3. 채점 폴더에서 pytest를 한 번 실행한다. 테스트 하나당 10초 제한(pytest-timeout),
     결과는 pytest-json-report로 받는다.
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
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TASK_DIR = REPO_ROOT / "tasks" / "log_query"

# config.yaml의 checkpoint_1 ~ checkpoint_5
CHECKPOINTS = 5
# 명세의 %%%ENTRYPOINT:entry_file%%%를 이 이름으로 바꿔 넘긴다.
ENTRY_FILE = "logql.py"
# config.yaml의 timeout. 테스트 하나당 제한(초).
TEST_TIMEOUT = 10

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


def _environment() -> dict[str, str]:
    """지금 환경을 물려받는다(start.py가 정한 테스트 임시 폴더 등). 실습 1의 채점과 같다."""
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    env.update(
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
    )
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


def classify(entry: dict, checkpoint: int) -> dict:
    """pytest-json-report의 테스트 하나를 단계, 묶음, 상태로 나눈다."""
    nodeid = str(entry.get("nodeid") or "")
    file_path = nodeid.split("::", 1)[0] if "::" in nodeid else ""
    current = f"checkpoint_{checkpoint}"
    found = re.search(r"test_([^/]+)\.py", file_path)
    test_checkpoint = found.group(1) if found else current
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
    }
    folder = out_dir / "grading"
    try:
        probe = subprocess.run([python, "-m", "pytest", "--version"], capture_output=True, text=True, timeout=60)
        if probe.returncode != 0:
            raise RuntimeError("pytest가 설치되어 있지 않아 채점할 수 없습니다.")
        _build_grading_folder(Path(program), task_dir, checkpoint, folder)
        report = folder / "report.json"
        done = subprocess.run(
            pytest_command(python, folder, checkpoint, report),
            cwd=folder,
            env=_environment(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        output = (done.stdout + "\n" + done.stderr).strip()[-800:]
        if not report.exists():
            raise RuntimeError("채점 결과가 남지 않았습니다.\n" + output)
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
