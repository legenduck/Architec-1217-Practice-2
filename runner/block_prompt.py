"""블록 하나에서 Codex에게 보내는 글을 만든다.

글의 순서: 작업 환경(공통) → 과제 → 역할 나누기(공통) → 맡은 역할 → 작업 범위 → 받은 자료 → 추가 요청 → 명세.
고정 지침은 prompts/ 아래 파일에서 읽는다. 명세는 프롬프트 안에 글로 넣는다.
명세는 공개 범위만큼 1단계부터 차례로 붙이고, 자리표시자는 실제 이름으로 바꾼다.
"""

from __future__ import annotations

import re

from .config import Paths
from .grade import CHECKPOINTS

ROLE_FILES = {"P": "role-plan.md", "I": "role-implement.md", "R": "role-review.md"}
# 모든 역할 앞에 똑같이 붙는 소개: 어떤 역할들이 과제를 나누어 맡는지.
ROLES_INTRO_FILE = "roles.md"
# 명세의 자리표시자. 인계메모 3절의 값으로 바꿔서 넘긴다.
PLACEHOLDERS = {
    "%%%ENTRYPOINT:entry_file%%%": "l2m.py",
    "%%%ENTRYPOINT:entry_command%%%": "python l2m.py",
}
GROUP_ORDER = ("core", "functionality", "error", "regression")


class NotReady(RuntimeError):
    """실행에 필요한 파일이 없다."""


def _read(path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        raise NotReady(f"실습 파일이 없습니다: {path}") from None


def role_texts(paths: Paths) -> dict:
    """작업 종류마다 들어가는 역할 글: 역할 나누기 소개(roles.md) 뒤에 그 역할의 지침(role-*.md)."""
    intro = _read(paths.prompts / ROLES_INTRO_FILE).strip()
    return {kind: intro + "\n\n" + _read(paths.prompts / name).strip() for kind, name in ROLE_FILES.items()}


def load_texts(paths: Paths) -> dict:
    """블록에 들어가는 고정 글과 명세. 하나라도 없으면 아무것도 만들기 전에 멈추도록 NotReady."""
    specs = {}
    for number in range(1, CHECKPOINTS + 1):
        text = _read(paths.task / f"checkpoint_{number}.md")
        for placeholder, value in PLACEHOLDERS.items():
            text = text.replace(placeholder, value)
        specs[number] = text.strip()
    return {
        "common": _read(paths.prompts / "common.md").strip(),
        "task": _read(paths.prompts / "task.md").strip(),
        "roles": role_texts(paths),
        "specs": specs,
    }


def range_text(checkpoint: int) -> str:
    """1 → "1단계", 3 → "1~3단계"."""
    return "1단계" if checkpoint == 1 else f"1~{checkpoint}단계"


def stages_text(stages) -> str:
    """보여 주는 명세 단계: [1, 2, 3] → "1~3단계", [3] → "3단계", [1, 2, 4] → "1~2, 4단계"."""
    runs: list[list[int]] = []
    for number in sorted(stages):
        if runs and number == runs[-1][1] + 1:
            runs[-1][1] = number
        else:
            runs.append([number, number])
    return ", ".join(str(first) if first == last else f"{first}~{last}" for first, last in runs) + "단계"


# 다음 블록에 넘기는 틀린 테스트 이름의 수. 그보다 많으면 앞의 이만큼만 적고 나머지는 개수로 알린다.
MAX_FAILED_NAMES = 120


def short_test_name(name: str) -> str:
    """테스트의 짧은 이름: 무엇을 보는 테스트인지만 남긴다.

    ".evaluation_tests/test_checkpoint_2.py::test_list_convert[enum_start]" → "enum_start"
    "…::test_default_output_path" → "default_output_path"
    """
    last = name.split("::")[-1]
    case = re.search(r"\[(.+)\]\Z", last)
    return case.group(1) if case else re.sub(r"\Atest_(checkpoint_\d+_)?", "", last)


def results_text(test: dict) -> str:
    """다음 블록에 넘기는 테스트 결과: 통과 개수와, 틀린 테스트의 이름(단계별).

    사용자 결정(2026-12-09): 개수만으로는 다음 작업이 무엇을 고쳐야 할지 알 수 없어서 틀린 테스트의 이름도 넘긴다.
    실패 메시지(숨긴 테스트의 입력과 기대 출력이 찍힌다)는 넘기지 않는다. 전체 결과는 블록 폴더의 grade.json에만 남는다.

    사용자 결정(2026-12-14): 프로그램을 실행조차 못 한 경우(main(argv)가 없음, 불러오다 오류)에는 그 이유를 맨 앞에
    한 줄 넣는다. 이름 목록만으로는 원인이 함수 하나라는 것을 알 수 없기 때문이다. 이 이유는 프로그램 쪽의 것이고
    테스트의 내용은 들어 있지 않다.
    """
    groups = ", ".join(
        f"{name} {test['groups'][name]['passed']}/{test['groups'][name]['total']}"
        for name in GROUP_ORDER
        if test["groups"][name]["total"]
    )
    lines = [f"{range_text(test['checkpoint'])} 테스트에서 {test['passed']}/{test['total']}개 통과 ({groups})"]
    if test.get("problem"):
        lines.insert(0, f"프로그램을 실행하지 못했습니다: {test['problem']}")
    failed = test.get("failed") or []  # 예전 기록에는 없다
    if failed:
        lines.append(f"  틀린 테스트 {len(failed)}개의 이름(무엇을 확인하는 테스트인지 나타낸다):")
        shown = failed[:MAX_FAILED_NAMES]
        for stage in sorted({item["stage"] for item in shown}):
            names = ", ".join(item["name"] for item in shown if item["stage"] == stage)
            lines.append(f"  - {stage}단계: {names}")
        if len(failed) > len(shown):
            lines.append(f"  - 그 밖에 {len(failed) - len(shown)}개")
    return "\n".join(lines)


def compose(texts: dict, kind: str, scope: int, spec, given: dict, prompt: str = "") -> str:
    """spec: 보여 줄 명세 단계 번호들. given: 이 블록이 받은 자료. {"plan": True, "review": True, "test": 테스트 결과} 중 고른 것만 들어 있다."""
    parts = [texts["common"], texts["task"], texts["roles"][kind], f"# 작업 범위\n{range_text(scope)}"]
    received = []
    if "plan" in given:
        received.append("- plan.md: 이전 블록이 쓴 계획이 작업 폴더 맨 위에 있다.")
    if "review" in given:
        received.append("- review.md: 이전 블록이 쓴 리뷰가 작업 폴더 맨 위에 있다.")
    if "test" in given:
        received.append(f"- 테스트 결과: {results_text(given['test'])}")
    if received:
        parts.append("# 받은 자료\n" + "\n".join(received))
    if prompt.strip():
        parts.append("# 추가 요청\n" + prompt.strip())
    specs = "\n\n".join(f"## {number}단계\n\n{texts['specs'][number]}" for number in sorted(spec))
    parts.append(f"# 명세 ({stages_text(spec)})\n\n{specs}")
    return "\n\n".join(parts) + "\n"
