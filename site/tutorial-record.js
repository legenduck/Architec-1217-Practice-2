// 튜토리얼의 결과창 팝업이 보여 주는 고정 기록(사용자 지시 2026-12-09: 실제로 돌린 단독 실행의 결과를 그대로 넣어 둔다).
// 2026-12-15에 실제 Codex(codex-cli 0.177.4)로 돌린 두 실행이다: 구현 하나에 1~5단계 전부, Luna · Medium과 Sol · Medium.
// runs는 오른쪽 비교에 놓는 두 실행의 요약, detail은 왼쪽에 자세히 보여 주는 Luna 실행이다.
// 실행 기록(run-history)의 요약과 같은 모양이라 결과 화면이 그대로 그린다. 이 PC의 경로는 지웠고,
// 틀린 테스트의 메시지는 화면에 보이는 이유 한 줄만 남겼다. 다시 만들 때는 실행 기록에서 같은 방법으로 뽑는다.
export const TUTORIAL_RECORD = {
 "runs": [
  {
   "id": "luna",
   "name": "Luna 하나에 전부",
   "status": "completed",
   "status_message": "모든 블록을 끝내고 최종 채점을 했습니다.",
   "elapsed_seconds": 97.3,
   "failed_block": null,
   "final_grade": {
    "status": "failed",
    "message": "",
    "passed": 124,
    "total": 270,
    "groups": {
     "core": {
      "passed": 2,
      "total": 6
     },
     "functionality": {
      "passed": 24,
      "total": 89
     },
     "error": {
      "passed": 0,
      "total": 0
     },
     "regression": {
      "passed": 98,
      "total": 175
     }
    }
   },
   "totals": {
    "input_total": 232240,
    "cached_input": 217690,
    "new_input": 14550,
    "output": 5953,
    "calls": 11,
    "cost_usd": 0.0066
   },
   "pipeline": [
    {
     "kind": "I",
     "scope": 5,
     "spec": [
      1,
      2,
      3,
      4,
      5
     ],
     "model": "gpt-6-luna",
     "effort": "medium",
     "inputs": [],
     "prompt": ""
    }
   ],
   "blocks": [
    {
     "index": 1,
     "kind": "I",
     "scope": 5,
     "spec": [
      1,
      2,
      3,
      4,
      5
     ],
     "model": "gpt-6-luna",
     "effort": "medium",
     "inputs": [],
     "prompt": "",
     "status": "completed",
     "status_message": "끝났습니다.",
     "elapsed_seconds": 95.8,
     "cost": {
      "usd": 0.0066,
      "long_context_calls": 0
     },
     "test": null,
     "tokens": {
      "new_input": 14550,
      "cached_input": 217690,
      "output": 5953,
      "calls": 11,
      "input_total": 232240,
      "reasoning_output": 874
     },
     "final_message": "`l2m.py`에 1~5단계 변환 기능을 구현하고, 작업 내용을 [메시지.md](메시지.md)에 기록했습니다.\n\n`python -m py_compile l2m.py`와 제목·리스트·`exercice` 메타데이터 관련 직접 실행 사례를 확인했습니다."
    }
   ]
  },
  {
   "id": "sol",
   "name": "Sol 하나에 전부",
   "status": "completed",
   "status_message": "모든 블록을 끝내고 최종 채점을 했습니다.",
   "elapsed_seconds": 260.6,
   "failed_block": null,
   "final_grade": {
    "status": "failed",
    "message": "",
    "passed": 216,
    "total": 270,
    "groups": {
     "core": {
      "passed": 6,
      "total": 6
     },
     "functionality": {
      "passed": 87,
      "total": 89
     },
     "error": {
      "passed": 0,
      "total": 0
     },
     "regression": {
      "passed": 123,
      "total": 175
     }
    }
   },
   "totals": {
    "input_total": 280326,
    "cached_input": 256375,
    "new_input": 23951,
    "output": 14699,
    "calls": 10,
    "cost_usd": 0.2205
   },
   "pipeline": [
    {
     "kind": "I",
     "scope": 5,
     "spec": [
      1,
      2,
      3,
      4,
      5
     ],
     "model": "gpt-6.2-sol",
     "effort": "medium",
     "inputs": [],
     "prompt": ""
    }
   ],
   "blocks": [
    {
     "index": 1,
     "kind": "I",
     "scope": 5,
     "spec": [
      1,
      2,
      3,
      4,
      5
     ],
     "model": "gpt-6.2-sol",
     "effort": "medium",
     "inputs": [],
     "prompt": "",
     "status": "completed",
     "status_message": "끝났습니다.",
     "elapsed_seconds": 259.6,
     "cost": {
      "usd": 0.2205,
      "long_context_calls": 0
     },
     "test": null,
     "tokens": {
      "new_input": 23951,
      "cached_input": 256375,
      "output": 14699,
      "calls": 10,
      "input_total": 280326,
      "reasoning_output": 5046
     },
     "final_message": "[l2m.py](l2m.py)에 1~5단계 변환을 구현했습니다. Python 표준 라이브러리만 사용했고 `main(argv)`의 호출 형식과 종료 코드 반환 방식을 유지했습니다.\n\n변환 결과, 줄바꿈, UTF-8 입출력, 출력 경로, 오류 메시지와 종료 코드를 확인하는 41개 검증을 통과했습니다. 구현 및 검증 내역은 [메시지.md](메시지.md)에 기록했습니다.\n\n초기 `git status`가 상위 저장소의 상태까지 조회했습니다. 작업 폴더 밖의 소스 파일을 열거나 수정하지 않았습니다."
    }
   ]
  }
 ],
 "detail": {
  "summary": {
   "id": "luna",
   "name": "Luna 하나에 전부",
   "status": "completed",
   "status_message": "모든 블록을 끝내고 최종 채점을 했습니다.",
   "elapsed_seconds": 97.3,
   "failed_block": null,
   "final_grade": {
    "status": "failed",
    "message": "",
    "passed": 124,
    "total": 270,
    "groups": {
     "core": {
      "passed": 2,
      "total": 6
     },
     "functionality": {
      "passed": 24,
      "total": 89
     },
     "error": {
      "passed": 0,
      "total": 0
     },
     "regression": {
      "passed": 98,
      "total": 175
     }
    }
   },
   "totals": {
    "input_total": 232240,
    "cached_input": 217690,
    "new_input": 14550,
    "output": 5953,
    "calls": 11,
    "cost_usd": 0.0066
   },
   "pipeline": [
    {
     "kind": "I",
     "scope": 5,
     "spec": [
      1,
      2,
      3,
      4,
      5
     ],
     "model": "gpt-6-luna",
     "effort": "medium",
     "inputs": [],
     "prompt": ""
    }
   ],
   "blocks": [
    {
     "index": 1,
     "kind": "I",
     "scope": 5,
     "spec": [
      1,
      2,
      3,
      4,
      5
     ],
     "model": "gpt-6-luna",
     "effort": "medium",
     "inputs": [],
     "prompt": "",
     "status": "completed",
     "status_message": "끝났습니다.",
     "elapsed_seconds": 95.8,
     "cost": {
      "usd": 0.0066,
      "long_context_calls": 0
     },
     "test": null,
     "tokens": {
      "new_input": 14550,
      "cached_input": 217690,
      "output": 5953,
      "calls": 11,
      "input_total": 232240,
      "reasoning_output": 874
     },
     "final_message": "`l2m.py`에 1~5단계 변환 기능을 구현하고, 작업 내용을 [메시지.md](메시지.md)에 기록했습니다.\n\n`python -m py_compile l2m.py`와 제목·리스트·`exercice` 메타데이터 관련 직접 실행 사례를 확인했습니다."
    }
   ]
  },
  "pipeline": [
   {
    "kind": "I",
    "scope": 5,
    "spec": [
     1,
     2,
     3,
     4,
     5
    ],
    "model": "gpt-6-luna",
    "effort": "medium",
    "inputs": [],
    "prompt": ""
   }
  ],
  "blocks": [
   {
    "index": 1,
    "kind": "I",
    "scope": 5,
    "spec": [
     1,
     2,
     3,
     4,
     5
    ],
    "model": "gpt-6-luna",
    "effort": "medium",
    "inputs": [],
    "prompt": "",
    "status": "completed",
    "status_message": "끝났습니다.",
    "elapsed_seconds": 95.8,
    "cost": {
     "usd": 0.0066,
     "long_context_calls": 0
    },
    "test": null,
    "tokens": {
     "new_input": 14550,
     "cached_input": 217690,
     "output": 5953,
     "calls": 11,
     "input_total": 232240,
     "reasoning_output": 874
    },
    "final_message": "`l2m.py`에 1~5단계 변환 기능을 구현하고, 작업 내용을 [메시지.md](메시지.md)에 기록했습니다.\n\n`python -m py_compile l2m.py`와 제목·리스트·`exercice` 메타데이터 관련 직접 실행 사례를 확인했습니다."
   }
  ],
  "final_failures": [
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[definition_mkdocs__math_on_own_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    Lead\\n$$\\na+b\\n$$\\n    Tail' == '!!!tip \"Definition\"\\n\\n    Lead\\n    $$\\n    a+b\\n    $$\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[definition_mkdocs__math_sharing_a_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    Lead\\nAvant\\n$$\\na+b\\n$$\\napres\\n    Tail' == '!!!tip \"Definition\"\\n\\n    Lead\\n    Avant\\n    $$\\n    a+b\\n    $$\\n    apres\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[definition_mkdocs__math_over_several_lines]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    Lead\\n    \\\\[\\n    a+b\\n    \\\\]\\n    Tail' == '!!!tip \"Definition\"\\n\\n    Lead\\n    $$\\n    a+b\\n    $$\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[solution_mkdocs__math_on_own_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Solution:\"\\n    Lead\\n$$\\na+b\\n$$\\n    Tail' == '!!!tip \"Solution:\"\\n\\n    Lead\\n    $$\\n    a+b\\n    $$\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[solution_mkdocs__math_sharing_a_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Solution:\"\\n    Lead\\nAvant\\n$$\\na+b\\n$$\\napres\\n    Tail' == '!!!tip \"Solution:\"\\n\\n    Lead\\n    Avant\\n    $$\\n    a+b\\n    $$\\n    apres\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[solution_mkdocs__math_over_several_lines]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Solution:\"\\n    Lead\\n    \\\\[\\n    a+b\\n    \\\\]\\n    Tail' == '!!!tip \"Solution:\"\\n\\n    Lead\\n    $$\\n    a+b\\n    $$\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[exercice_mkdocs__math_on_own_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!info \"Exercice 1: Titre /3 points\"\\n    Lead\\n$$\\na+b\\n$$\\n    Tail' == '!!!info \"Exercice 1: Titre /3 points\"\\n\\n    Lead\\n    $$\\n    a+b\\n    $$\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[exercice_mkdocs__math_sharing_a_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!info \"Exercice 1: Titre /3 points\"\\n    Lead\\nAvant\\n$$\\na+b\\n$$\\napres\\n    Tail' == '!!!info \"Exercice 1: Titre /3 points\"\\n\\n    Lead\\n    Avant\\n    $$\\n    a+b\\n    $$\\n    apres\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[exercice_mkdocs__math_over_several_lines]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!info \"Exercice 1: Titre /3 points\"\\n    Lead\\n    \\\\[\\n    a+b\\n    \\\\]\\n    Tail' == '!!!info \"Exercice 1: Titre /3 points\"\\n\\n    Lead\\n    $$\\n    a+b\\n    $$\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[solution_in_definition_mkdocs__math_on_own_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    !!!tip \"Solution:\"\\n        Lead\\n$$\\na+b\\n$$\\n        Tail' == '!!!tip \"Definition\"\\n\\n    !!!tip \"Solution:\"\\n    \\n        Lead\\n        $$\\n        a+b\\n        $$\\n        Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[solution_in_definition_mkdocs__math_sharing_a_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    !!!tip \"Solution:\"\\n        Lead\\nAvant\\n$$\\na+b\\n$$\\napres\\n        Tail' == '!!!tip \"Definition\"\\n\\n    !!!tip \"Solution:\"\\n    \\n        Lead\\n        Avant\\n        $$\\n        a+b\\n        $$\\n        apres\\n        Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[solution_in_definition_mkdocs__math_over_several_lines]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    !!!tip \"Solution:\"\\n        Lead\\n        \\\\[\\n        a+b\\n        \\\\]\\n        Tail' == '!!!tip \"Definition\"\\n\\n    !!!tip \"Solution:\"\\n    \\n        Lead\\n        $$\\n        a+b\\n        $$\\n        Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[enumerate_item_in_definition_mkdocs__math_on_own_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    **1.** Lead\\n$$\\na+b\\n$$\\n    Tail\\n    **2.** Fin' == '!!!tip \"Definition\"\\n\\n    **1.** Lead\\n    $$\\n    a+b\\n    $$\\n    Tail\\n    \\n    **2.** Fin'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[enumerate_item_in_definition_mkdocs__math_sharing_a_line]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    **1.** Lead\\nAvant\\n$$\\na+b\\n$$\\napres\\n    Tail\\n    **2.** Fin' == '!!!tip \"Definition\"\\n\\n    **1.** Lead\\n    Avant\\n    $$\\n    a+b\\n    $$\\n    apres\\n    Tail\\n    \\n    **2.** Fin'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_display_math_inside_mkdocs_block[enumerate_item_in_definition_mkdocs__math_over_several_lines]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    **1.** Lead\\n    \\\\[\\n    a+b\\n    \\\\]\\n    Tail\\n    **2.** Fin' == '!!!tip \"Definition\"\\n\\n    **1.** Lead\\n    $$\\n    a+b\\n    $$\\n    Tail\\n    \\n    **2.** Fin'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_unknown_environment_inside_mkdocs_block[definition_mkdocs__unknown_environment]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    Lead\\n    \\\\begin{lemma}\\n    Texte\\n    \\\\end{lemma}\\n    Tail' == '!!!tip \"Definition\"\\n\\n    Lead\\n    \\\\begin{lemma}\\n    Texte\\n    \\\\end{lemma}\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_unknown_environment_inside_mkdocs_block[solution_mkdocs__unknown_environment]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Solution:\"\\n    Lead\\n    \\\\begin{lemma}\\n    Texte\\n    \\\\end{lemma}\\n    Tail' == '!!!tip \"Solution:\"\\n\\n    Lead\\n    \\\\begin{lemma}\\n    Texte\\n    \\\\end{lemma}\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_unknown_environment_inside_mkdocs_block[exercice_mkdocs__unknown_environment]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!info \"Exercice 1: Titre /3 points\"\\n    Lead\\n    \\\\begin{lemma}\\n    Texte\\n    \\\\end{lemma}\\n    Tail' == '!!!info \"Exercice 1: Titre /3 points\"\\n\\n    Lead\\n    \\\\begin{lemma}\\n    Texte\\n    \\\\end{lemma}\\n    Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_unknown_environment_inside_mkdocs_block[solution_in_definition_mkdocs__unknown_environment]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    !!!tip \"Solution:\"\\n        Lead\\n        \\\\begin{lemma}\\n        Texte\\n        \\\\end{lemma}\\n        Tail' == '!!!tip \"Definition\"\\n\\n    !!!tip \"Solution:\"\\n    \\n        Lead\\n        \\\\begin{lemma}\\n        Texte\\n        \\\\end{lemma}\\n        Tail'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_unknown_environment_inside_mkdocs_block[enumerate_item_in_definition_mkdocs__unknown_environment]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    **1.** Lead\\n    \\\\begin{lemma}\\n    Texte\\n    \\\\end{lemma}\\n    Tail\\n    **2.** Fin' == '!!!tip \"Definition\"\\n\\n    **1.** Lead\\n    \\\\begin{lemma}\\n    Texte\\n    \\\\end{lemma}\\n    Tail\\n    \\n    **2.** Fin'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_linebreak_command_is_not_an_escape[linebreak_with_spacing_in_item]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       AssertionError: assert '**1.** Un\\\\\\\\[2pt]\\n**2.** Deux' == '**1.** Un\\\\\\\\[2pt]\\n\\n**2.** Deux'"
   },
   {
    "name": ".evaluation_tests/test_added_cases.py::test_linebreak_command_is_not_an_escape[textbf_linebreak_inside_mkdocs_definition]",
    "checkpoint": "checkpoint_5",
    "group": "functionality",
    "message": "E       assert '!!!tip \"Definition\"\\n    **First\\\\\\\\** after' == '!!!tip \"Definition\"\\n\\n    **First\\\\\\\\** after'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_comments_and_escaped_percent",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert '% full-line comment\\nSome text\\nKeep \\\\% this escaped percent' == '\\nSome text\\nKeep \\\\% this escaped percent'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_layout_command_deletion",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert 'keep\\nstay' == 'keep\\n\\nstay'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_layout_command_deletion_respects_command_boundaries",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert 'left\\\\medskipper right\\nafter' == 'left\\\\medskipper right\\n\\nafter'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_newline_collapse",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert 'A\\nB' == 'A\\n\\nB'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_two_newlines_preserved",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert 'A\\nB' == 'A\\n\\nB'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_commented_begin_document",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert '\\nVisible line' == '\\nVisible line\\n\\\\end{document}\\nTrailing line'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_commented_end_document",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert '\\nKeep before comment\\n%' == '\\nKeep before comment\\n\\nKeep after comment'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_line_strip_tabs_spaces",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert 'First value\\nSecond value' == 'First value\\n\\nSecond value'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_blank_normalization_edges",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert '\\nA\\nB' == '\\n\\nA\\n\\nB'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_command_delete_then_normalize",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert 'Top\\nBottom' == 'Top\\n\\nBottom'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_display_math_own_lines",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert '\\\\[\\nx + y\\n\\\\]' == '$$\\nx + y\\n$$'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_list_convert[enumerate]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**1.** Resolve x^2=4\\n**2.** Resolve x^2=-2' == '**1.** Resolve x^2=4\\n\\n**2.** Resolve x^2=-2'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_list_convert[nested_enum]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**1.** Parent\\n**1.a)** Child A\\n**1.b)** Child B\\n**2.** Tail' == '**1.** Parent\\n\\n**1.a)** Child A\\n\\n**1.b)** Child B\\n\\n**2.** Tail'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_list_convert[multi_restart]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**1.** First block item 1\\n**2.** First block item 2\\n**1.** Second block item 1' == '**1.** First block item 1\\n\\n**2.** First block item 2\\n\\n**1.** Second block item 1'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_list_convert[start_attr]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**3.** Third item\\n**4.** Fourth item' == '**3.** Third item\\n\\n**4.** Fourth item'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_list_convert[nested_restart]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**1.** First parent\\n**1.a)** First child\\n**2.** Second parent\\n**1.a)** Second child' == '**1.** First parent\\n\\n**1.a)** First child\\n\\n**2.** Second parent\\n\\n**2.a)** Second child'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_list_convert[multi_starts]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**2.** First block item\\n**5.** Second block item' == '**2.** First block item\\n\\n**5.** Second block item'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_list_convert[nested_start]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**3.** Parent\\n**1.a)** Child A\\n**1.b)** Child B\\n**4.** Tail' == '**3.** Parent\\n\\n**3.a)** Child A\\n\\n**3.b)** Child B\\n\\n**4.** Tail'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_list_convert[formatting]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**1.** Solve with **algebra** and _logic_\\n-   Keep **bold** and _italic_' == '**1.** Solve with **algebra** and _logic_\\n\\n-   Keep **bold** and _italic_'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_list_convert[comments]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**1.** Keep \\\\% literal percent\\n-   Bullet text' == '**1.** Keep \\\\% literal percent\\n\\n-   Bullet text'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_asymmetric_nesting_plain_then_nested_parent",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert '**1.** Plain parent\\n**2.** Nested parent\\n**1.a)** Child A\\n**1.b)** Child B\\n**3.** Tail' == '**1.** Plain parent\\n\\n**2.** Nested parent\\n\\n**2.a)** Child A\\n\\n**2.b)** Child B\\n\\n**3.** Tail'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_unwrap_multicols_minipage",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert '\\n{2}\\nColumn content.\\n{0.5\\\\linewidth}\\nBoxed content.' == '\\nColumn content.\\nBoxed content.'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_commented_macro_ignored",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert '\\nvalue' == '\\n\\\\HIDDEN'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_inline_unwrap[multicols]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert '\\n{2}Inline content' == '\\nInline content'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_inline_unwrap[minipage]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert '\\n{0.4\\\\linewidth}Inline box' == '\\nInline box'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_nested_unwrap_envs",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert '\\n{2}\\n{0.4\\\\linewidth}\\nInner content.' == '\\nInner content.'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_multicols_itemize",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert '\\n{2}\\n-   Inside columns' == '\\n-   Inside columns'"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_multicols_enumerate",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert '\\n{2}\\n**1.** First\\n**2.** Second' == '\\n**1.** First\\n\\n**2.** Second'"
   }
  ],
  "final_failed_count": 146
 }
};

// 튜토리얼의 로그 분석 팝업이 대화 칸에 보여 주는 고정 대화(사용자 지시 2026-12-16: 결과창처럼, 실제로 대화하지 않고 받아 둔 것을 보여 준다).
// 위의 Luna 실행의 기록에 실제 Codex(codex-cli 0.177.4, 로그 분석과 같은 모델과 지침)로 질문 하나를 해서 받은 대화 그대로다.
// 대화 칸이 서버에서 받는 것과 같은 모양이라 그대로 그린다. 답의 끝에 있던 근거 파일 링크의 주소(이 PC의 경로)만 지웠다.
export const TUTORIAL_ANALYSIS = {
 "model": "GPT-6.1-Terra",
 "effort": "medium",
 "messages": [
  {
   "role": "user",
   "text": "최종 채점에서 틀린 테스트는 어떤 기능과 관련됩니까?",
   "imported": null
  },
  {
   "role": "assistant",
   "text": "최종 채점 결과의 실패 테스트 이름을 확인하고, 기록에서 관련 기능을 살펴보겠습니다.\n\n최종 채점에서 틀린 테스트는 주로 **LaTeX 문서를 변환하는 기능**과 관련됩니다. 실패한 테스트 이름을 기준으로 분류하면 다음과 같습니다.\n\n- **문서 정리:** 주석과 이스케이프된 `%`, 레이아웃 명령 삭제, 공백과 줄바꿈 정규화, 수식의 독립 행 처리\n- **목록 변환:** `enumerate`와 `itemize`의 중첩, 번호 시작값과 재시작, 목록 안의 서식\n- **환경 처리:** `multicols`, `minipage`, `parbox`와 그 안에 중첩된 목록 처리\n- **교육용 블록 변환:** 정의, 정리, 예제, 증명, 풀이 등의 환경과 중첩 처리, MkDocs·Docusaurus 형식 출력\n- **복합 사례:** 블록 안의 수식과 줄바꿈, 알 수 없는 환경, 제목과 배점이 있는 연습문제, 중첩 목록\n\n최종 채점에서는 **270개 중 124개가 통과하고 146개가 실패**했습니다. 결과에 이름이 나열되지 않은 나머지 26개 실패 테스트의 관련 기능은 기록만으로 확인할 수 없습니다. 테스트 이름은 확인 항목을 나타내지만, 구체적인 입력과 기대 출력은 제공되지 않습니다.\n\n근거: 테스트 결과.md",
   "commands": [
    {
     "command": "/usr/bin/zsh -lc \"cat '테스트 결과.md'\"",
     "exit_code": 0
    }
   ],
   "running": "",
   "done": true,
   "error": "",
   "seconds": 8.8
  }
 ]
};
