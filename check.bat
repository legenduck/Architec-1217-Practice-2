@echo off & where py >nul 2>nul & (if errorlevel 1 (python -x "%~f0" %*) else (py -3 -x "%~f0" %*)) & echo. & pause & exit /b
# -*- coding: utf-8 -*-
"""실습 환경 점검 스크립트.

이 파일 하나를 더블클릭하면 이 PC의 환경을 점검해 창에 보여 주고, 같은 내용을 이 파일 옆의
check-result.txt로 저장한다. 실습 폴더는 필요 없다.

첫 줄은 cmd가 읽는 줄이다(Python을 찾아 이 파일을 Python으로 다시 실행한다). Python은 -x 옵션으로 첫 줄을 건너뛴다.
첫 줄은 cmd가 예전 코드 페이지로 읽으므로 영문만 쓴다.

점검하는 것:
  1. Windows와 실행 환경      2. Python      3. Codex와 Node
  4. Codex 샌드박스 세 방식(모델을 부르지 않음)
  5. 실제 Codex 실행(작은 과제 하나, 모델을 부름)
  6. 리더보드용 네트워크 설정(방화벽, 프록시)

묻지 않고 끝까지 진행한다. elevated 방식을 시험할 때 그 PC에 Codex의 샌드박스 전용 계정 2개가 생긴다.
PC에 남기는 것: 결과 파일 하나(와 위의 계정). 점검에 쓴 임시 폴더는 끝나면 지운다.
읽지 않는 것: Codex 로그인 정보(auth.json)의 내용, Codex 설정 파일의 모델·샌드박스 밖의 값.
"""

import ctypes
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

VERSION = "2026-12-09"
HERE = Path(sys.argv[0]).resolve().parent
RESULT_NAME = "check-result.txt"
MODEL = "gpt-6-luna"
EFFORT = "medium"
PYTEST = "pytest==9.2.0"
SANDBOX_MODES = ("unelevated", "mxc", "elevated")
LINES = []

# start.bat의 4단계가 샌드박스 안에서 돌리는 것과 같은 테스트: 작업 폴더와 pytest 임시 폴더(tmp_path)에 쓰고 읽는다.
SANDBOX_TEST = '''from pathlib import Path


def test_sandbox_check(tmp_path):
    path = Path("sandbox-check.txt")
    path.write_text("ok", encoding="utf-8")
    assert path.read_text(encoding="utf-8") == "ok"
    path.unlink()
    probe = tmp_path / "probe.txt"
    probe.write_text("ok", encoding="utf-8")
    assert probe.read_text(encoding="utf-8") == "ok"
'''

# 실습이 가상환경에 넣는 설정(mkdir의 0o700을 뺌)과 같다. CHECK_NO_SHIM이 있으면 아무것도 하지 않아서,
# 같은 가상환경으로 "설정 있음"과 "설정 없음"을 둘 다 시험할 수 있다.
SHIM = '''import os
import sys

if sys.platform == "win32" and not os.environ.get("CHECK_NO_SHIM"):
    _original_mkdir = os.mkdir

    def _mkdir(path, mode=0o777, *, dir_fd=None):
        if mode == 0o700:
            mode = 0o777
        return _original_mkdir(path, mode, dir_fd=dir_fd)

    os.mkdir = _mkdir
'''

ENCODING_HINT = (
    "- 파일은 모두 UTF-8로 저장되어 있다. Windows PowerShell에서 파일을 읽을 때는 Get-Content에 "
    "-Encoding utf8을 붙인다. 붙이지 않으면 한글이 깨진다.\n"
)
RUN_REQUEST = (
    "이 폴더에서 아래 세 가지를 해 줘.\n"
    "1. config.txt의 mode=old를 mode=new로 고친다. 다른 줄은 그대로 둔다.\n"
    "2. obsolete.txt를 지운다.\n"
    "3. docs/요금표.md를 읽고, 주말 기본 요금의 숫자만 result.txt에 적는다(쉼표 없이, 예: 1234).\n"
    "끝나면 '완료'라고만 답한다.\n"
)
WEEKEND_FEE = "4700"


# ---------------------------------------------------------------------------
# 출력과 실행
# ---------------------------------------------------------------------------


def say(text=""):
    LINES.append(text)
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        print(text.encode("ascii", "replace").decode("ascii"), flush=True)


def section(title):
    say()
    say("=" * 72)
    say(title)
    say("=" * 72)


def item(label, value):
    lines = str(value if value is not None else "").strip().splitlines() or ["(없음)"]
    say("- %s: %s" % (label, lines[0]))
    for extra in lines[1:]:
        say("      " + extra)


def tail(text, count=6):
    lines = [line.rstrip() for line in str(text).splitlines() if line.strip()]
    return "\n".join(lines[-count:])


def decode(data):
    if not data:
        return ""
    for encoding in ("utf-8", "cp949"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", "replace")


def run(command, timeout=60, cwd=None, env=None, text_in=None):
    """명령을 실행해 (종료 코드, 출력)을 돌려준다. 실행하지 못했으면 종료 코드는 None이다."""
    options = {"cwd": cwd, "env": env, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "timeout": timeout}
    if text_in is None:
        options["stdin"] = subprocess.DEVNULL
    else:
        options["input"] = text_in.encode("utf-8")
    try:
        done = subprocess.run(command, **options)
    except subprocess.TimeoutExpired as error:
        return None, "(%d초 안에 끝나지 않음)\n%s" % (timeout, tail(decode(error.stdout or b"")))
    except OSError as error:
        return None, "(실행하지 못함: %s)" % error
    return done.returncode, decode(done.stdout).replace("\r\n", "\n").strip()


def ps(script, timeout=60, profile=False):
    """PowerShell 명령을 실행한다. profile=True면 사용자의 PowerShell 프로필도 읽는다(평소 PowerShell 창과 같게)."""
    full = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'; " + script
    command = ["powershell.exe", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", full]
    if not profile:
        command.insert(1, "-NoProfile")
    return run(command, timeout=timeout)


def reg(root_name, path, name):
    import winreg

    try:
        with winreg.OpenKey(getattr(winreg, root_name), path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def where(name):
    code, output = run(["where", name])
    return [line.strip() for line in output.splitlines() if line.strip()] if code == 0 else []


def progress():
    """오래 걸리는 점검 앞에 창에만 보여 준다(결과 파일에는 넣지 않는다)."""
    print("점검 중...", flush=True)


def yes_no(value):
    return "예" if value else "아니오"


def path_notes(path):
    text = str(path)
    notes = ["%d자" % len(text)]
    if any(ord(char) > 127 for char in text):
        notes.append("한글 등 영문이 아닌 글자 있음")
    if " " in text:
        notes.append("공백 있음")
    return ", ".join(notes)


# ---------------------------------------------------------------------------
# 1. Windows와 실행 환경
# ---------------------------------------------------------------------------


def check_windows():
    section("1. Windows와 실행 환경")
    current = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    product = reg("HKEY_LOCAL_MACHINE", current, "ProductName") or platform.platform()
    build = str(reg("HKEY_LOCAL_MACHINE", current, "CurrentBuild") or "")
    if build.isdigit() and int(build) >= 22000:
        product = product.replace("Windows 10", "Windows 11")  # Windows 11도 레지스트리에는 10으로 적혀 있다
    item("Windows", "%s %s (빌드 %s.%s, %s)" % (
        product,
        reg("HKEY_LOCAL_MACHINE", current, "DisplayVersion") or "",
        build,
        reg("HKEY_LOCAL_MACHINE", current, "UBR"),
        reg("HKEY_LOCAL_MACHINE", current, "EditionID"),
    ))
    _, domain = ps("'도메인 가입: ' + (Get-CimInstance Win32_ComputerSystem).PartOfDomain")
    item("도메인", domain)

    codepage = r"SYSTEM\CurrentControlSet\Control\Nls\CodePage"
    item("콘솔", "%s, 이 창의 코드 페이지 %s, 시스템 기본 OEM %s / ANSI %s" % (
        "Windows Terminal" if os.environ.get("WT_SESSION") else "Windows Terminal이 아님(옛 콘솔 창 등)",
        ctypes.windll.kernel32.GetConsoleOutputCP(),
        reg("HKEY_LOCAL_MACHINE", codepage, "OEMCP"),
        reg("HKEY_LOCAL_MACHINE", codepage, "ACP"),
    ))

    _, powershell = ps(
        "'버전 ' + $PSVersionTable.PSVersion; "
        "Get-ExecutionPolicy -List | ForEach-Object { '실행 정책 ' + $_.Scope + ' = ' + $_.ExecutionPolicy }"
    )
    item("Windows PowerShell", powershell)
    item("임시 폴더(TEMP)", "%s (%s)" % (tempfile.gettempdir(), path_notes(tempfile.gettempdir())))
    git = shutil.which("git")
    item("Git", "%s (%s)" % (git, run([git, "--version"])[1]) if git else "없음")


# ---------------------------------------------------------------------------
# 2. Python
# ---------------------------------------------------------------------------


def owner_only(folder):
    """위 폴더의 권한을 물려받지 않게 막혀 있는가(mkdir(mode=0o700)으로 만든 폴더가 이렇다). 실습의 start.py와 같은 판정."""
    import ctypes.wintypes as w

    advapi = ctypes.WinDLL("advapi32")
    kernel = ctypes.WinDLL("kernel32")
    advapi.GetNamedSecurityInfoW.argtypes = [
        w.LPCWSTR, ctypes.c_int, w.DWORD,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi.GetSecurityDescriptorControl.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.WORD), ctypes.POINTER(w.DWORD)]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    descriptor = ctypes.c_void_p()
    # SE_FILE_OBJECT = 1, DACL_SECURITY_INFORMATION = 4
    if advapi.GetNamedSecurityInfoW(str(folder), 1, 4, None, None, None, None, ctypes.byref(descriptor)) != 0:
        return False
    try:
        control, revision = w.WORD(), w.DWORD()
        if not advapi.GetSecurityDescriptorControl(descriptor, ctypes.byref(control), ctypes.byref(revision)):
            return False
        return bool(control.value & 0x1000)  # SE_DACL_PROTECTED
    finally:
        kernel.LocalFree(descriptor)


def mkdir_locks_folders():
    probe = Path(tempfile.gettempdir()) / ("check-mkdir-" + secrets.token_hex(4))
    try:
        os.mkdir(probe, 0o700)
        return owner_only(probe)
    finally:
        shutil.rmtree(probe, ignore_errors=True)


def pytest_folder_state():
    user = os.environ.get("USERNAME") or "unknown"
    folder = Path(tempfile.gettempdir()) / ("pytest-of-" + user)
    if not folder.is_dir():
        return "없음"
    try:
        os.listdir(folder)
    except PermissionError:
        return "잠김: 지금 권한으로 열 수 없음(관리자 권한으로 만들어진 폴더)"
    return "잠김: 만든 사람만 접근" if owner_only(folder) else "있음(문제없음)"


def check_python():
    section("2. Python")
    item("이 점검을 실행한 Python", "%s (%s)" % (platform.python_version(), sys.executable))
    if shutil.which("py"):
        item("설치된 Python 전부(py -0p)", run(["py", "-0p"])[1])
    else:
        item("Python 실행기(py)", "없음")
    pythons = where("python")
    item("PATH의 python", "\n".join(
        path + ("  <- Microsoft Store 연결 파일" if "windowsapps" in path.lower() else "") for path in pythons) or "없음")
    if pythons:
        item("python --version", run(["python", "--version"])[1])
    try:
        item("mkdir(mode=0o700)이 폴더를 잠그는가", yes_no(mkdir_locks_folders()) + " ('예'면 실습이 임시 폴더 설정을 넣는 PC)")
    except Exception as error:
        item("mkdir(mode=0o700)이 폴더를 잠그는가", "(확인 못 함: %s)" % error)
    try:
        item("같이 쓰는 pytest 임시 폴더(pytest-of-<사용자>)", pytest_folder_state())
    except Exception as error:
        item("같이 쓰는 pytest 임시 폴더", "(확인 못 함: %s)" % error)


# ---------------------------------------------------------------------------
# 3. Codex와 Node
# ---------------------------------------------------------------------------


def find_codex():
    """실습 프로그램이 Codex를 고르는 방식 그대로(runner/config.py의 find_codex)."""
    found = shutil.which("codex")
    if not found:
        return None, "PATH에서 codex를 찾지 못함"
    path = Path(found)
    if path.suffix.lower() in (".cmd", ".bat"):
        script = path.parent / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
        bundled = path.parent / "node.exe"
        node = str(bundled) if bundled.exists() else shutil.which("node")
        if script.exists() and node:
            return [node, str(script)], "npm 설치(%s)를 node(%s)로 실행" % (path, node)
    return [str(path)], "실행 파일을 그대로 실행(%s)" % path


def codex_home():
    return Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))


def selected_config(path):
    """Codex 설정에서 모델·샌드박스에 관한 값만 고른다. 다른 값은 읽어도 내보내지 않는다."""
    text = path.read_text(encoding="utf-8", errors="replace")
    wanted_top = ("model", "model_provider", "model_reasoning_effort", "sandbox_mode", "approval_policy")
    wanted_tables = {"windows": ("sandbox",), "features": ("prefer_mxc",)}
    picked = []
    try:
        import tomllib

        data = tomllib.loads(text)
        for key in wanted_top:
            if key in data:
                picked.append("%s = %r" % (key, data[key]))
        for table, keys in wanted_tables.items():
            for key in keys:
                if isinstance(data.get(table), dict) and key in data[table]:
                    picked.append("%s.%s = %r" % (table, key, data[table][key]))
    except Exception:  # Python 3.10 이하에는 tomllib이 없다. 줄 단위로 어림해 읽는다.
        table = ""
        for line in text.splitlines():
            line = line.strip()
            header = re.fullmatch(r"\[+([^\]]+)\]+", line)
            if header:
                table = header.group(1).strip()
                continue
            pair = re.match(r"([A-Za-z0-9_]+)\s*=\s*(.+)", line)
            if not pair:
                continue
            if not table and pair.group(1) in wanted_top:
                picked.append("%s = %s" % (pair.group(1), pair.group(2)))
            elif pair.group(1) in wanted_tables.get(table, ()):
                picked.append("%s.%s = %s" % (table, pair.group(1), pair.group(2)))
    return picked


def check_codex():
    section("3. Codex와 Node")
    found = where("codex")
    item("PATH에서 잡히는 codex(cmd 기준, 위에 있는 것이 먼저)", "\n".join(found) or "없음")
    seen = set()
    for path in found:
        path = Path(path)
        if path.suffix.lower() not in (".exe", ".cmd", ".bat") or path.parent in seen:
            continue
        seen.add(path.parent)
        kind = "npm 설치" if (path.parent / "node_modules" / "@openai" / "codex").is_dir() else "실행 파일"
        item("  %s" % path, "%s, 버전: %s" % (kind, tail(run([str(path), "--version"])[1], 1)))
    _, in_powershell = ps(
        "Get-Command codex -All -ErrorAction SilentlyContinue | ForEach-Object { $_.CommandType.ToString() + ' | ' + "
        "$(if ($_.Source) { $_.Source } else { $_.Definition }) }; '버전: ' + ((codex --version 2>&1 | Out-String).Trim())",
        profile=True,
    )
    item("PowerShell 창에서 잡히는 codex(프로필 포함)", in_powershell)

    codex, how = find_codex()
    item("실습 프로그램이 고르는 codex", how)
    if codex:
        item("  그 codex의 버전", tail(run(codex + ["--version"])[1], 2))

    nodes = where("node")
    item("PATH의 node", "\n".join("%s  (%s)" % (path, run([path, "-v"])[1]) for path in nodes) or "없음")
    if shutil.which("npm"):
        item("npm", "버전 %s, 전역 설치 위치 %s" % (
            run(["cmd", "/d", "/c", "npm -v"])[1], run(["cmd", "/d", "/c", "npm config get prefix"])[1]))
    managers = [name for name in ("NVM_HOME", "NVM_SYMLINK", "FNM_DIR", "FNM_MULTISHELL_PATH", "VOLTA_HOME", "NVS_HOME")
                if os.environ.get(name)]
    item("Node 버전 관리 도구의 환경 변수", ", ".join(managers) or "없음")

    if codex:
        code, login = run(codex + ["login", "status"])
        item("로그인", "%s (종료 코드 %s)" % (tail(login, 1), code))

    home = codex_home()
    item("Codex 설정 폴더", "%s%s" % (home, " (CODEX_HOME 환경 변수로 지정됨)" if os.environ.get("CODEX_HOME") else ""))
    config = home / "config.toml"
    if config.exists():
        try:
            item("  config.toml의 모델·샌드박스 값", "\n".join(selected_config(config)) or "해당 값 없음")
        except Exception as error:
            item("  config.toml", "(읽지 못함: %s)" % error)
    else:
        item("  config.toml", "없음")
    cache = home / "models_cache.json"
    if cache.exists():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            models = data.get("models") if isinstance(data, dict) else data
            item("  계정에 보이는 모델(models_cache.json, 받은 때 %s)" % (data.get("fetched_at") if isinstance(data, dict) else "?"),
                 "\n".join("%s (%s)" % (model.get("slug"), "목록에 나옴" if model.get("visibility") == "list" else "숨김")
                           for model in models or []))
        except Exception as error:
            item("  모델 목록", "(읽지 못함: %s)" % error)
    else:
        item("  모델 목록(models_cache.json)", "없음")
    return codex


# ---------------------------------------------------------------------------
# 4. 샌드박스
# ---------------------------------------------------------------------------


def make_work_folder():
    """점검에 쓰는 폴더. 실습처럼 보통 폴더 만들기로 만든다(tempfile로 만들면 잠긴 폴더가 될 수 있다)."""
    for base in (HERE, Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir())):
        folder = base / ("check-work-" + secrets.token_hex(4))
        try:
            folder.mkdir()
            return folder
        except OSError:
            continue
    return None


def prepare_venv(work):
    """pytest가 든 가상환경을 만든다. 실습의 start.bat 1단계와 같은 일이다. (가상환경의 python, 오류)"""
    venv = work / "venv"
    started = time.time()
    code, output = run([sys.executable, "-m", "venv", str(venv)], timeout=300)
    python = venv / "Scripts" / "python.exe"
    if code != 0 or not python.exists():
        return None, "가상환경을 만들지 못함\n" + tail(output)
    code, output = run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "-q", PYTEST], timeout=600)
    if code != 0:
        return None, "pytest를 설치하지 못함\n" + tail(output)
    (venv / "Lib" / "site-packages" / "sitecustomize.py").write_text(SHIM, encoding="utf-8")
    return python, "%.0f초" % (time.time() - started)


def child_environment(python):
    env = dict(os.environ)
    env["PATH"] = str(python.parent) + os.pathsep + env.get("PATH", "")
    env["VIRTUAL_ENV"] = str(python.parent.parent)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def sandbox_run(codex, mode, python, work, with_setting):
    """start.bat 4단계와 같은 명령으로 샌드박스 안에서 pytest를 돌린다. (통과 여부, 걸린 시간, 출력)"""
    workspace = work / ("ws-%s-%s" % (mode, "setting" if with_setting else "plain"))
    workspace.mkdir()
    (workspace / "test_sandbox_check.py").write_text(SANDBOX_TEST, encoding="utf-8")
    env = child_environment(python)
    if not with_setting:
        env["CHECK_NO_SHIM"] = "1"
        # 설정 없이 돌리면 잠긴 임시 폴더가 남는다. PC의 임시 폴더를 더럽히지 않게 점검용 폴더 안에 만들게 한다.
        (workspace / "pytest-tmp").mkdir()
        env["PYTEST_DEBUG_TEMPROOT"] = str(workspace / "pytest-tmp")
    command = codex + [
        "sandbox", "-c", "windows.sandbox=" + mode, "--include-managed-config", "-P", ":workspace", "-C", str(workspace),
        "--", str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_sandbox_check.py",
    ]
    started = time.time()
    code, output = run(command, timeout=180, cwd=str(workspace), env=env)
    return code == 0 and "1 passed" in output, time.time() - started, output


def check_sandbox(codex, python, work):
    section("4. Codex 샌드박스 (모델을 부르지 않음)")
    say("실습의 start.bat 4단계와 같은 시험입니다: 샌드박스 안에서 pytest가 작업 폴더와 임시 폴더에 쓰고 읽습니다.")
    say("'설정 있음'은 실습이 넣는 임시 폴더 설정을 넣은 상태, '설정 없음'은 넣지 않은 상태입니다.")
    passed = {}
    for mode in SANDBOX_MODES:
        for with_setting in (True, False):
            label = "%s, %s" % (mode, "설정 있음" if with_setting else "설정 없음")
            progress()
            try:
                ok, seconds, output = sandbox_run(codex, mode, python, work, with_setting)
            except Exception as error:
                item(label, "(시험하지 못함: %s)" % error)
                continue
            if with_setting:
                passed[mode] = ok
            if ok:
                item(label, "통과 (%.0f초)" % seconds)
            else:
                note = "  <- 오류 1385(샌드박스 계정 로그온이 정책으로 막힘)" if "1385" in output else ""
                item(label, "실패 (%.0f초)%s\n%s" % (seconds, note, tail(output, 8)))
    return passed


# ---------------------------------------------------------------------------
# 5. 실제 Codex 실행
# ---------------------------------------------------------------------------


def parse_events(text):
    """codex exec --json의 출력에서 필요한 것만 모은다."""
    found = {"thread": None, "commands": [], "file_changes": [], "errors": [], "usage": None, "messages": []}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        entry = event.get("item") or {}
        if kind == "thread.started":
            found["thread"] = event.get("thread_id")
        elif kind == "turn.completed":
            found["usage"] = event.get("usage")
        elif kind in ("error", "turn.failed"):
            message = event.get("message") or (event.get("error") or {}).get("message") or json.dumps(event, ensure_ascii=False)
            found["errors"].append(str(message))
        elif kind == "item.completed" and entry.get("type") == "command_execution":
            found["commands"].append(entry)
        elif kind == "item.completed" and entry.get("type") == "file_change":
            found["file_changes"].append(entry)
        elif kind == "item.completed" and entry.get("type") == "agent_message":
            found["messages"].append(str(entry.get("text") or ""))
    return found


def session_calls(thread_id):
    """Codex 세션 기록에서 이번 실행의 모델 호출 수를 센다. 실습의 결과 화면이 쓰는 기록이다."""
    if not thread_id or not re.fullmatch(r"[0-9a-fA-F-]{8,64}", thread_id):
        return "실행 번호를 받지 못함"
    sessions = codex_home() / "sessions"
    files = list(sessions.glob("**/*%s*.jsonl" % thread_id)) if sessions.is_dir() else []
    if len(files) != 1:
        return "세션 기록 파일을 찾지 못함(%d개)" % len(files)
    totals = []
    for line in files[0].read_text(encoding="utf-8", errors="replace").splitlines():
        if '"token_count"' not in line:
            continue
        try:
            info = (json.loads(line).get("payload") or {}).get("info") or {}
        except ValueError:
            continue
        total = (info.get("total_token_usage") or {}).get("input_tokens")
        if isinstance(total, int) and (not totals or total != totals[-1]):
            totals.append(total)
    return "읽힘, 모델 호출 %d회" % len(totals)


def check_run(codex, python, work, passed):
    section("5. 실제 Codex 실행")
    mode = next((name for name in SANDBOX_MODES if passed.get(name)), None)
    if not mode:
        item("실행", "건너뜀: 통과한 샌드박스 방식이 없음")
        return
    workspace = work / "ws-run"
    (workspace / "docs").mkdir(parents=True)
    (workspace / "AGENTS.md").write_text("# 작업 환경\n" + ENCODING_HINT, encoding="utf-8")
    (workspace / "config.txt").write_text("name=check\nmode=old\nlimit=10\n", encoding="utf-8")
    (workspace / "obsolete.txt").write_text("지워도 되는 파일\n", encoding="utf-8")
    (workspace / "docs" / "요금표.md").write_text(
        "# 주차 요금표\n\n- 평일 기본 요금은 3,200원이다.\n- 주말 기본 요금은 4,700원이다.\n- 야간 기본 요금은 2,500원이다.\n",
        encoding="utf-8",
    )
    last_message = work / "last-message.txt"
    command = codex + [
        "-c", "windows.sandbox=" + mode, "exec", "--json", "--sandbox", "workspace-write", "--skip-git-repo-check",
        "-C", str(workspace), "-o", str(last_message), "--model", MODEL, "-c", "model_reasoning_effort=" + EFFORT, "-",
    ]
    progress()
    started = time.time()
    code, output = run(command, timeout=480, cwd=str(workspace), env=child_environment(python), text_in=RUN_REQUEST)
    found = parse_events(output)
    item("샌드박스 방식", mode)
    item("종료", "종료 코드 %s, %.0f초" % (code, time.time() - started))
    if found["errors"]:
        item("Codex가 알린 오류", "\n".join(found["errors"][:5]))
    if not found["commands"] and not found["file_changes"] and not found["usage"]:
        item("출력의 끝", tail(output, 10))

    commands = found["commands"]
    failed = [entry for entry in commands if entry.get("status") == "failed" or entry.get("exit_code") not in (0, None)]
    item("Codex가 실행한 명령", "%d개 (실패 %d개)" % (len(commands), len(failed)))
    shells = {"powershell.exe": 0, "pwsh": 0, "cmd.exe": 0}
    for entry in commands:
        text = str(entry.get("command") or "").lower()
        for name in shells:
            if name in text[:120]:
                shells[name] += 1
                break
    item("  명령을 실행한 셸", ", ".join("%s %d개" % pair for pair in shells.items() if pair[1]) or "알 수 없음")
    for entry in failed[:5]:
        item("  실패한 명령", "%s\n(종료 코드 %s) %s" % (
            str(entry.get("command") or "")[:200], entry.get("exit_code"), tail(entry.get("aggregated_output") or "", 3)))
    reads = [str(entry.get("command") or "") for entry in commands if "요금표" in str(entry.get("command") or "")]
    if reads:
        item("  문서를 읽은 명령에 -Encoding utf8", "%d개 중 %d개에 있음" % (
            len(reads), sum("-encoding utf8" in text.lower() for text in reads)))

    changes = found["file_changes"]
    bad = [entry for entry in changes if entry.get("status") != "completed"]
    item("Codex의 파일 수정 기능(file_change)", "%d번 (실패 %d번)" % (len(changes), len(bad)))
    for entry in changes[:6]:
        item("  %s" % entry.get("status"), ", ".join(
            "%s %s" % (change.get("kind"), Path(str(change.get("path") or "")).name) for change in entry.get("changes") or []))

    def read(name):
        try:
            return (workspace / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None

    config, result = read("config.txt"), read("result.txt")
    item("결과: config.txt를 고쳤는가", yes_no(config is not None and "mode=new" in config and "limit=10" in config))
    item("결과: obsolete.txt를 지웠는가", yes_no(not (workspace / "obsolete.txt").exists()))
    item("결과: 한글 문서를 읽고 맞는 숫자(%s)를 적었는가" % WEEKEND_FEE,
         "%s (result.txt: %r)" % (yes_no(result is not None and WEEKEND_FEE in result.replace(",", "")), (result or "")[:40]))
    usage = found["usage"]
    item("token 기록(usage)", ", ".join("%s %s" % pair for pair in usage.items()) if isinstance(usage, dict) else "없음")
    try:
        item("호출별 token 기록(세션 기록)", session_calls(found["thread"]))
    except Exception as error:
        item("호출별 token 기록(세션 기록)", "(확인 못 함: %s)" % error)
    try:
        item("Codex의 마지막 답", last_message.read_text(encoding="utf-8", errors="replace").strip()[:120])
    except OSError:
        item("Codex의 마지막 답", "없음")


# ---------------------------------------------------------------------------
# 6. 리더보드용 네트워크 설정
# ---------------------------------------------------------------------------

NETWORK_SCRIPT = r"""
$r = [ordered]@{}
try { $r.ip = @(Get-NetIPConfiguration -ErrorAction Stop | Where-Object { $_.IPv4Address } | ForEach-Object {
    $a = Get-NetAdapter -InterfaceIndex $_.InterfaceIndex -ErrorAction SilentlyContinue
    [ordered]@{ alias = $_.InterfaceAlias; ipv4 = @($_.IPv4Address.IPAddress) -join ', '; gateway = [bool]$_.IPv4DefaultGateway;
      dhcp = (Get-NetIPInterface -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4).Dhcp.ToString();
      description = [string]$a.InterfaceDescription; media = [string]$a.PhysicalMediaType } }) } catch { $r.ip_error = $_.Exception.Message }
try { $r.profiles = @(Get-NetConnectionProfile -ErrorAction Stop | ForEach-Object {
    [ordered]@{ alias = $_.InterfaceAlias; category = $_.NetworkCategory.ToString() } }) } catch { $r.profiles_error = $_.Exception.Message }
try { $r.firewall = @(Get-NetFirewallProfile -PolicyStore ActiveStore -ErrorAction Stop | ForEach-Object {
    [ordered]@{ name = $_.Name; enabled = $_.Enabled.ToString(); inbound = $_.DefaultInboundAction.ToString();
      local_rules = $_.AllowLocalFirewallRules.ToString(); notify = $_.NotifyOnListen.ToString() } }) } catch { $r.firewall_error = $_.Exception.Message }
try { $r.python_rules = @(Get-NetFirewallRule -Direction Inbound -Enabled True -Action Allow -ErrorAction Stop |
    Get-NetFirewallApplicationFilter -ErrorAction Stop | Where-Object { $_.Program -match 'python' } | ForEach-Object { $_.Program } |
    Sort-Object -Unique) } catch { $r.python_rules_error = $_.Exception.Message }
$r | ConvertTo-Json -Depth 5 -Compress
"""


def hide_login(value):
    """프록시 주소에 아이디와 비밀번호가 들어 있으면 가린다."""
    return re.sub(r"//[^/@\s]+@", "//***@", str(value))


def inbound_verdict(data, is_admin):
    """방화벽 설정으로 '다른 PC의 접속을 받을 수 있는가'를 판정한다. 실제로 접속해 보는 것은 아니다."""
    firewall = {entry.get("name"): entry for entry in data.get("firewall") or []}
    categories = sorted({entry.get("category") for entry in data.get("profiles") or [] if entry.get("category")})
    if not firewall or not categories:
        return "판정 못 함(방화벽 또는 네트워크 종류를 읽지 못함)"
    names = {"DomainAuthenticated": "Domain", "Private": "Private", "Public": "Public"}
    verdicts = []
    for category in categories:
        profile = firewall.get(names.get(category, category))
        if not profile:
            verdicts.append("%s: 판정 못 함" % category)
        elif profile.get("enabled") == "False":
            verdicts.append("%s: 방화벽이 꺼져 있어, 설정상 다른 PC의 접속을 받을 수 있음" % category)
        elif profile.get("inbound") == "Allow":
            verdicts.append("%s: 들어오는 연결이 기본 허용이라, 설정상 다른 PC의 접속을 받을 수 있음" % category)
        elif data.get("python_rules"):
            verdicts.append("%s: 들어오는 연결은 기본 차단이지만 Python 허용 규칙이 있음(규칙이 어느 네트워크·포트까지인지는 보지 않음)" % category)
        elif profile.get("local_rules") == "False":
            verdicts.append("%s: 들어오는 연결이 기본 차단이고, 회사 정책이 PC에서 만든 규칙을 적용하지 않음. 규칙을 추가해도 받을 수 없음" % category)
        else:
            verdicts.append("%s: 들어오는 연결이 기본 차단이고 Python 허용 규칙이 없어 지금은 받지 못함. "
                            "PC에서 만든 규칙은 적용되므로 관리자 권한으로 허용 규칙을 추가하면 받을 수 있음(관리자 그룹: %s)"
                            % (category, yes_no(is_admin)))
    return "\n".join(verdicts)


def check_network():
    section("6. 리더보드용 네트워크 설정")
    say("다른 PC에서 실제로 접속해 보는 것이 아니라, 이 PC의 설정을 읽어 판정합니다.")
    progress()
    code, output = ps(NETWORK_SCRIPT, timeout=180)
    try:
        data = json.loads(output[output.index("{"):])
    except ValueError:
        item("네트워크 설정", "(읽지 못함)\n" + tail(output))
        data = {}
    for entry in data.get("ip") or []:
        item("연결 %s" % entry.get("alias"), "IP %s, 자동 할당(DHCP) %s, 게이트웨이 %s, 종류 %s (%s)" % (
            entry.get("ipv4"), entry.get("dhcp"), yes_no(entry.get("gateway")), entry.get("media") or "?", entry.get("description")))
    if data.get("ip_error"):
        item("IP", "(읽지 못함: %s)" % data["ip_error"])
    item("네트워크 종류", ", ".join("%s=%s" % (entry.get("alias"), entry.get("category")) for entry in data.get("profiles") or [])
         or "(읽지 못함: %s)" % data.get("profiles_error"))
    item("방화벽(적용 중인 설정)", "\n".join(
        "%s: 켜짐 %s, 들어오는 연결 기본값 %s, PC에서 만든 규칙 적용 %s, 새 프로그램이 포트를 열 때 알림 %s" % (
            entry.get("name"), entry.get("enabled"), entry.get("inbound"), entry.get("local_rules"), entry.get("notify"))
        for entry in data.get("firewall") or []) or "(읽지 못함: %s)" % data.get("firewall_error"))
    if "python_rules" in data:
        item("들어오는 연결을 허용하는 Python 규칙", "\n".join(data["python_rules"]) or "없음")
    else:
        item("들어오는 연결을 허용하는 Python 규칙", "(읽지 못함: %s)" % data.get("python_rules_error"))
    _, groups = run(["whoami", "/groups", "/fo", "csv", "/nh"])
    item("판정: 다른 PC의 접속을 받을 수 있는가", inbound_verdict(data, "S-1-5-32-544" in groups))

    settings = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    enabled = reg("HKEY_CURRENT_USER", settings, "ProxyEnable")
    server = reg("HKEY_CURRENT_USER", settings, "ProxyServer")
    script = reg("HKEY_CURRENT_USER", settings, "AutoConfigURL")
    item("시스템 프록시", "사용 %s, 서버 %s, 자동 구성 스크립트 %s" % (
        yes_no(enabled), hide_login(server) if server else "없음", hide_login(script) if script else "없음"))
    item("  프록시 예외 목록", reg("HKEY_CURRENT_USER", settings, "ProxyOverride") or "없음")
    variables = ["%s=%s" % (name, hide_login(os.environ[name])) for name in os.environ
                 if name.upper() in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")]
    item("프록시 환경 변수", "\n".join(variables) or "없음")


# ---------------------------------------------------------------------------


def save_result():
    text = "\r\n".join(LINES) + "\r\n"
    for folder in (HERE, Path.home() / "Desktop", Path(tempfile.gettempdir())):
        try:
            target = folder / RESULT_NAME
            # Path.write_text의 newline 인자는 Python 3.10부터라서 open을 쓴다.
            with open(str(target), "w", encoding="utf-8-sig", newline="") as handle:
                handle.write(text)
            return target
        except OSError:
            continue
    return None


def main():
    if os.name != "nt":
        print("이 점검은 Windows에서 실행합니다.")
        return
    say("실습 환경 점검 (스크립트 %s, 실행한 때 %s)" % (VERSION, time.strftime("%Y-%m-%d %H:%M")))
    say("끝나면 이 창의 내용이 %s 파일로 저장됩니다. 몇 분 걸립니다." % RESULT_NAME)
    work = None
    try:
        for check in (check_windows, check_python):
            try:
                check()
            except Exception as error:
                say("(이 묶음을 점검하다 오류: %r)" % error)
        codex = None
        try:
            codex = check_codex()
        except Exception as error:
            say("(이 묶음을 점검하다 오류: %r)" % error)

        if codex:
            section("점검용 가상환경 준비")
            work = make_work_folder()
            progress()
            python, note = prepare_venv(work) if work else (None, "점검용 폴더를 만들지 못함")
            item("가상환경과 pytest", ("준비함 (%s)" % note) if python else note)
            if python:
                try:
                    passed = check_sandbox(codex, python, work)
                    check_run(codex, python, work, passed)
                except Exception as error:
                    say("(이 묶음을 점검하다 오류: %r)" % error)
            else:
                say("가상환경이 없어 4번과 5번은 건너뜁니다.")
        else:
            say()
            say("Codex를 찾지 못해 4번과 5번은 건너뜁니다.")
        try:
            check_network()
        except Exception as error:
            say("(이 묶음을 점검하다 오류: %r)" % error)
    except KeyboardInterrupt:
        say()
        say("(중간에 멈췄습니다. 여기까지의 내용만 저장합니다.)")
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)
            if work.exists():
                say()
                say("점검용 폴더를 다 지우지 못했습니다. 직접 지워도 됩니다: %s" % work)
        target = save_result()
        say()
        say("=" * 72)
        if target:
            print("점검이 끝났습니다. 결과 파일: %s" % target)
            print("이 파일을 보내 주세요.")
        else:
            print("점검이 끝났지만 결과 파일을 저장하지 못했습니다. 이 창의 내용을 복사해 보내 주세요.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # 어떤 경우에도 창이 그냥 닫히지 않게 한다
        print("점검 중 오류가 났습니다: %r" % error)
    sys.exit(0)
