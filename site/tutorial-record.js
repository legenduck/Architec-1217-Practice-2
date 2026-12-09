// 튜토리얼의 결과창 팝업이 보여 주는 고정 기록(사용자 지시 2026-12-09: 실제로 돌린 단독 실행의 결과를 그대로 넣어 둔다).
// 2026-12-09에 실제 Codex(codex-cli 0.173.0)로 돌린 두 실행이다: 구현 하나에 1~5단계 전부, Luna · Medium과 Sol · Medium.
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
   "elapsed_seconds": 173.5,
   "failed_block": null,
   "final_grade": {
    "status": "failed",
    "message": "",
    "passed": 244,
    "total": 336,
    "groups": {
     "core": {
      "passed": 0,
      "total": 3
     },
     "functionality": {
      "passed": 10,
      "total": 30
     },
     "error": {
      "passed": 4,
      "total": 4
     },
     "regression": {
      "passed": 230,
      "total": 299
     }
    }
   },
   "totals": {
    "input_total": 779306,
    "cached_input": 746752,
    "new_input": 32554,
    "output": 9605,
    "calls": 21,
    "cost_usd": 0.0155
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
     "elapsed_seconds": 153.3,
     "cost": {
      "usd": 0.0155,
      "long_context_calls": 0
     },
     "test": null,
     "tokens": {
      "new_input": 32554,
      "cached_input": 746752,
      "output": 9605,
      "calls": 21,
      "input_total": 779306,
      "reasoning_output": 946
     },
     "final_message": "요청한 1~5단계 기능의 실행 경로를 [logql.py](logql.py)에 구현했고, 작업 내용과 확인한 사항을 [메시지.md](메시지.md)에 기록했습니다.\n\n구문 검사와 기본 필터·집계 질의를 확인했습니다. 다만 복잡한 POCKET 상관 질의와 여러 CONFLATE가 결합된 외부 결합 등은 완전히 검증되지 않아, 명세를 100% 만족한다고 확인할 수는 없습니다."
    }
   ]
  },
  {
   "id": "sol",
   "name": "Sol 하나에 전부",
   "status": "completed",
   "status_message": "모든 블록을 끝내고 최종 채점을 했습니다.",
   "elapsed_seconds": 337.1,
   "failed_block": null,
   "final_grade": {
    "status": "failed",
    "message": "",
    "passed": 332,
    "total": 336,
    "groups": {
     "core": {
      "passed": 3,
      "total": 3
     },
     "functionality": {
      "passed": 29,
      "total": 30
     },
     "error": {
      "passed": 4,
      "total": 4
     },
     "regression": {
      "passed": 296,
      "total": 299
     }
    }
   },
   "totals": {
    "input_total": 693959,
    "cached_input": 620160,
    "new_input": 73799,
    "output": 19651,
    "calls": 16,
    "cost_usd": 0.4061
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
     "elapsed_seconds": 314.5,
     "cost": {
      "usd": 0.4061,
      "long_context_calls": 0
     },
     "test": null,
     "tokens": {
      "new_input": 73799,
      "cached_input": 620160,
      "output": 19651,
      "calls": 16,
      "input_total": 693959,
      "reasoning_output": 4486
     },
     "final_message": "[logql.py](logql.py)에 1~5단계 기능을 Python 표준 라이브러리만으로 구현했습니다.\n\nCLI 검증 56건을 통과했습니다. 120,000행 입력의 집계와 파일 출력, 마지막 줄에서 JSON 오류가 발생했을 때 stdout이 비어 있는 것도 확인했습니다.\n\n실행 규칙과 일부 예시가 충돌하는 경우 본문의 규칙을 적용했습니다. 적용한 해석과 검증 결과는 [메시지.md](메시지.md)에 기록했습니다."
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
   "elapsed_seconds": 173.5,
   "failed_block": null,
   "final_grade": {
    "status": "failed",
    "message": "",
    "passed": 244,
    "total": 336,
    "groups": {
     "core": {
      "passed": 0,
      "total": 3
     },
     "functionality": {
      "passed": 10,
      "total": 30
     },
     "error": {
      "passed": 4,
      "total": 4
     },
     "regression": {
      "passed": 230,
      "total": 299
     }
    }
   },
   "totals": {
    "input_total": 779306,
    "cached_input": 746752,
    "new_input": 32554,
    "output": 9605,
    "calls": 21,
    "cost_usd": 0.0155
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
     "elapsed_seconds": 153.3,
     "cost": {
      "usd": 0.0155,
      "long_context_calls": 0
     },
     "test": null,
     "tokens": {
      "new_input": 32554,
      "cached_input": 746752,
      "output": 9605,
      "calls": 21,
      "input_total": 779306,
      "reasoning_output": 946
     },
     "final_message": "요청한 1~5단계 기능의 실행 경로를 [logql.py](logql.py)에 구현했고, 작업 내용과 확인한 사항을 [메시지.md](메시지.md)에 기록했습니다.\n\n구문 검사와 기본 필터·집계 질의를 확인했습니다. 다만 복잡한 POCKET 상관 질의와 여러 CONFLATE가 결합된 외부 결합 등은 완전히 검증되지 않아, 명세를 100% 만족한다고 확인할 수는 없습니다."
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
    "elapsed_seconds": 153.3,
    "cost": {
     "usd": 0.0155,
     "long_context_calls": 0
    },
    "test": null,
    "tokens": {
     "new_input": 32554,
     "cached_input": 746752,
     "output": 9605,
     "calls": 21,
     "input_total": 779306,
     "reasoning_output": 946
    },
    "final_message": "요청한 1~5단계 기능의 실행 경로를 [logql.py](logql.py)에 구현했고, 작업 내용과 확인한 사항을 [메시지.md](메시지.md)에 기록했습니다.\n\n구문 검사와 기본 필터·집계 질의를 확인했습니다. 다만 복잡한 POCKET 상관 질의와 여러 CONFLATE가 결합된 외부 결합 등은 완전히 검증되지 않아, 명세를 100% 만족한다고 확인할 수는 없습니다."
   }
  ],
  "final_failures": [
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_checkpoint_1_hidden[35_array_comparison_always_false]",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert [{'tags': ['a', 'b']}, {'tags': []}] == []"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_checkpoint_1_hidden[38_object_not_equal_always_false]",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert [{'meta': {'key': 'value'}}, {'meta': {}}] == []"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_checkpoint_1_hidden[65_special_chars_in_string]",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: 65_special_chars_in_string failed: stdout= stderr={\"error\": \"LOGQL_ERROR: invalid string literal\", \"code\": \"E_PARSE\"}"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_checkpoint_1_asterisk_with_fields_error",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: asterisk with fields unexpected success: stdout=[{\"level\":\"INFO\"}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_checkpoint_1_boolean_not_equal_true",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert [{'flag': False}, {'flag': None}] == [{'flag': False}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_checkpoint_1_boolean_not_equal_false",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: assert [{'flag': True}, {'flag': None}] == [{'flag': True}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_1.py::test_checkpoint_1_field_as_rhs_error",
    "checkpoint": "checkpoint_1",
    "group": "regression",
    "message": "E       AssertionError: field as RHS unexpected success: stdout=[{\"x\":1}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_checkpoint_2_hidden[18_group_by_array_becomes_null]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert [{'tags': ['a', 'b'], 'n': 4}] == [{'tags': None, 'n': 4}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_checkpoint_2_hidden[19_group_by_object_becomes_null]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: assert [{'meta': {'k': 1}, 'n': 3}] == [{'meta': None, 'n': 3}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_checkpoint_2_hidden[24_avg_with_decimals]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: 24_avg_with_decimals failed: stdout= stderr={\"error\": \"LOGQL_ERROR: expected identifier\", \"code\": \"E_PARSE\"}"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_checkpoint_2_hidden[26_aggregate_with_as_alias]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: 26_aggregate_with_as_alias failed: stdout= stderr={\"error\": \"LOGQL_ERROR: expected identifier\", \"code\": \"E_PARSE\"}"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_checkpoint_2_hidden[29_average_synonym_for_avg]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: 29_average_synonym_for_avg failed: stdout= stderr={\"error\": \"LOGQL_ERROR: expected identifier\", \"code\": \"E_PARSE\"}"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_checkpoint_2_hidden[49_avg_single_value]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: 49_avg_single_value failed: stdout= stderr={\"error\": \"LOGQL_ERROR: expected identifier\", \"code\": \"E_PARSE\"}"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_checkpoint_2_errors[04_duplicate_groupby_field]",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: 04_duplicate_groupby_field unexpected success: stdout=[{\"service\":\"api\",\"COUNT(*)\":1}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_2.py::test_checkpoint_2_same_aggregate_different_aliases",
    "checkpoint": "checkpoint_2",
    "group": "regression",
    "message": "E       AssertionError: same aggregate different aliases failed: stdout= stderr={\"error\": \"LOGQL_ERROR: expected identifier\", \"code\": \"E_PARSE\"}"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_core[01_basic_inner_grouping]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.service': 'api', 'b.status': 200, 'n': 2}, {'a.service': 'api', 'b.status': 502, 'n': 1}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_core[02_preserving_left_alias_star]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.*': None, 'edge_status': None}, {'a.*': None, 'edge_status': None}, {'a.*': None, 'edge_status': None}, {'a.*': None, 'edge_status': None}, {'a.*': None, 'edge_status': None}] == [{'a.id': 1, 'a.service': 'api', 'a.req': 'r1', 'a.bytes': 100, 'a.host': 'h1', 'edge_status': 200}, {'a.id': 2, 'a.service': 'api', 'a.req': 'r2', 'a.bytes': None, 'a.host': 'h2', 'edge_status': 502}, {'a.id': 3, 'a.service': 'web', 'a.req': 'r3', 'a.bytes': 250, 'a.host': 'h1', 'edge_status': None}, {'a.id': 4, 'a.service': 'api', 'a.req': 'r1', 'a.bytes': -50, 'a.host': 'h1', 'edge_status': 200}, {'a.id': 5, 'a.service': None, 'a.req': 'r4', 'a.bytes': 0, 'a.host': 'h3', 'edge_status': None}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_core[03_preserving_right]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'b.edge_id': 'e1', 'b.status': 200}, {'b.edge_id': 'e2', 'b.status': 502}, {'b.edge_id': 'e3', 'b.status': 404}, {'b.edge_id': 'e4', 'b.status': 504}] == [{'b.edge_id': 'e1', 'b.status': 200}, {'b.edge_id': 'e2', 'b.status': 502}, {'b.edge_id': 'e1', 'b.status': 200}, {'b.edge_id': 'e3', 'b.status': 404}, {'b.edge_id': 'e4', 'b.status': 504}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_core[04_multi_conflation_chain]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.service': 'api', 'c.geo': 'us', 'n': 2, 'bytes_sum': 50}, {'a.service': 'api', 'c.geo': 'eu', 'n': 1, 'bytes_sum': None}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[05_intersecting_with_null_join_key]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.id': 2, 'b.rid': 'x1'}, {'a.id': 2, 'b.rid': 'x2'}, {'a.id': 2, 'b.rid': 'x3'}] == [{'a.id': 1, 'b.rid': 'x1'}, {'a.id': 2, 'b.rid': 'x2'}, {'a.id': 3, 'b.rid': 'x3'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[06_preserving_left_no_match]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.id': 1, 'b.status': None}, {'a.id': 2, 'b.status': None}, {'a.id': 3, 'b.status': None}] == [{'a.id': 1, 'b.status': 200}, {'a.id': 2, 'b.status': None}, {'a.id': 3, 'b.status': None}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[07_preserving_right_unmatched_right]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.id': 1, 'b.status': 200}, {'a.id': 1, 'b.status': 404}, {'a.id': 1, 'b.status': 500}] == [{'a.id': 1, 'b.status': 200}, {'a.id': None, 'b.status': 404}, {'a.id': None, 'b.status': 500}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[08_preserving_both_full_outer]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.id': 1, 'b.status': None}, {'a.id': 2, 'b.status': None}, {'a.id': None, 'b.status': 200}, {'a.id': None, 'b.status': 404}] == [{'a.id': 1, 'b.status': 200}, {'a.id': 2, 'b.status': None}, {'a.id': None, 'b.status': 404}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[09_multi_predicate_join]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.rid': 'r1'}, {'a.id': 3, 'b.rid': 'r3'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[10_join_on_boolean_values]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.status': 200}, {'a.id': 2, 'b.status': 503}, {'a.id': 3, 'b.status': 200}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[11_join_with_array_equality]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.rid': 'r1'}, {'a.id': 2, 'b.rid': 'r2'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[12_join_with_object_equality]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.rid': 'r1'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[13_join_on_dotted_paths]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.id': 3, 'b.rid': 'r1'}, {'a.id': 3, 'b.rid': 'r2'}] == [{'a.id': 1, 'b.rid': 'r1'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[14_alias_star_expansion]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'a.req': 'r1', 'a.bytes': 100, 'b.status': 200}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[15_both_alias_star_expansion]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'a.key': 'k1', 'b.rid': 'r1', 'b.key': 'k1'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[16_multiple_matches_anchor_first_order]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.rid': 'x1'}, {'a.id': 1, 'b.rid': 'x2'}, {'a.id': 2, 'b.rid': 'x3'}, {'a.id': 3, 'b.rid': 'x1'}, {'a.id': 3, 'b.rid': 'x2'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[17_two_conflates_chain]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.bid': 10, 'c.cid': 100}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[18_conflate_with_group_by]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.service': 'api', 'n': 2}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[19_conflate_with_aggregates]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.service': 'api', 'total': 300}, {'a.service': 'web', 'total': 50}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[21_preserving_left_with_where]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.id': 1, 'b.status': None}, {'a.id': 3, 'b.status': None}] == [{'a.id': 1, 'b.status': 200}, {'a.id': 3, 'b.status': None}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[24_conflate_with_as_alias]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'aid': 1, 'bid': 'r1'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[25_join_on_number_zero]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.rid': 'r1'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[26_join_on_negative_numbers]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.rid': 'r1'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[27_join_empty_strings]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.rid': 'r1'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[28_three_way_conflate]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.bid': 10, 'c.cid': 100}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[29_conflate_preserving_left_multiple_matches]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.id': 1, 'b.rid': None}, {'a.id': 2, 'b.rid': None}] == [{'a.id': 1, 'b.rid': 'r1'}, {'a.id': 1, 'b.rid': 'r2'}, {'a.id': 2, 'b.rid': None}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[30_unique_after_conflate]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.service': 'api', 'hosts': ['h1', 'h2']}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[31_null_equality_three_way_chain]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'s1.id': 1, 's2.id': 10, 's3.id': 100}, {'s1.id': 1, 's2.id': 10, 's3.id': 200}] == [{'s1.id': 1, 's2.id': 10, 's3.id': 100}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[32_missing_field_vs_explicit_null]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.name': 'Alice', 'b.age': 30}, {'a.name': 'Alice', 'b.age': 25}] == [{'a.name': 'Alice', 'b.age': 30}, {'a.name': 'Bob', 'b.age': 25}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[34_deeply_nested_path_predicates]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.id': 10}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[35_nested_array_structural_equality]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.id': 10}, {'a.id': 1, 'b.id': 30}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[37_conflate_with_complex_where_filter]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.id': 1, 'b.status': 200}, {'a.id': 3, 'b.status': 500}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[38_three_way_mixed_join_types]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'s1.id': 1, 's2.id': None, 's3.id': 100}, {'s1.id': 1, 's2.id': None, 's3.id': 200}, {'s1.id': 2, 's2.id': None, 's3.id': 100}, {'s1.id': 2, 's2.id': None, 's3.id': 200}, {'s1.id': 3, 's2.id': None, 's3.id': 100}, {'s1.id': 3, 's2.id': None, 's3.id': 200}] == [{'s1.id': 1, 's2.id': 10, 's3.id': 100}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[39_preserving_both_partial_matches]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [{'a.name': 'A', 'b.tag': None}, {'a.name': 'B', 'b.tag': None}, {'a.name': 'C', 'b.tag': None}, {'a.name': None, 'b.tag': 'X'}, {'a.name': None, 'b.tag': 'B-match'}, {'a.name': None, 'b.tag': 'Y'}] == [{'a.name': 'B', 'b.tag': 'B-match'}, {'a.name': 'A', 'b.tag': None}, {'a.name': 'C', 'b.tag': None}, {'a.name': None, 'b.tag': 'X'}, {'a.name': None, 'b.tag': 'Y'}]"
   },
   {
    "name": ".evaluation_tests/test_checkpoint_3.py::test_checkpoint_3_hidden[40_aggregate_with_qualified_fields]",
    "checkpoint": "checkpoint_3",
    "group": "regression",
    "message": "E       AssertionError: assert [] == [{'a.category': 'electronics', 'total': 2, 'sum_amount': 300, 'avg_amount': 150}, {'a.category': 'books', 'total': 1, 'sum_amount': 30, 'avg_amount': 30}]"
   }
  ],
  "final_failed_count": 92
 }
};
