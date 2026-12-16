// 결과 화면: 실습 1의 결과 화면(results.js)에서 가져왔다.
//   위    이번 실행의 주요 지표. 이름은 실행 화면의 계기판과 같다.
//   왼쪽  이번 실행의 세부: 최종 채점(묶음 넷을 가로로), 작업별 시간과 비용, 채점에서 틀린 것,
//         작업별 Codex의 마지막 응답, 실행 화면 다시 보기, 이 실행의 로그 다운로드.
//   오른쪽 누적 비교: 실행마다 한 줄. 구성(P → I → T …)과 채점·시간·비용을 세로로 줄 맞춘 막대로 견준다.
//         구성 아래의 "구성 보기"를 누르면 그 실행의 설정 전체가 창으로 뜬다(작업 설계의 실행 전 확인 창과 같은 표).
// 그래프 규칙: 색은 작업 종류를 따른다(막대의 조각 = 그 작업). 단위가 다른 시간과 비용은 한 축에 그리지 않고 나란히 둔다.
//             값은 막대 옆에 글자로 적고, 조각에 마우스를 올리면 그 작업의 값이 나온다.
// 실습 1의 호출별 입력 token, 최종 context 구성, 오른쪽 누적 비교, 읽은 문서, 지침에서 고친 문장은 가져오지 않았다.

import { summaryBody } from "./summary.js";
import { $, api, duration, el, gaugeLabel, num } from "./util.js";

// 채점 묶음(runner/grade.py의 GROUPS). 원래 벤치마크의 이름을 괄호에 둔다.
const GROUPS = [
  ["core", "핵심"],
  ["functionality", "기능"],
  ["error", "오류 처리"],
  ["regression", "앞 단계 회귀"],
];
const MAX_ROWS = 20;

/** 실패 이유: pytest가 실패한 줄에 붙이는 "E " 줄(예: assert …). 없으면 마지막 줄. 너무 길면 자른다. */
function reason(message) {
  const lines = String(message || "").split("\n").map((line) => line.trimEnd()).filter(Boolean);
  const failed = lines.find((line) => /^E\s/.test(line));
  const text = (failed ? failed.replace(/^E\s+/, "") : lines.at(-1) || "").trim();
  return text.length > 180 ? `${text.slice(0, 180)}…` : text;
}

export function createResults(state, { onSelect } = {}) {
  const compare = $("#compare");
  const detail = $("#detail");
  const top = $("#result-top");
  const models = Object.fromEntries(state.models.map((model) => [model.id, model]));
  const twoDigits = (number) => String(number).padStart(2, "0");
  const shortName = (name) => name.split("-").pop();
  const effortName = (effort) => effort.charAt(0).toUpperCase() + effort.slice(1);
  const rangeText = (number) => (number === 1 ? "1단계" : `1~${number}단계`);
  const money = (usd) => (usd == null ? "–" : `$${usd.toFixed(3)}`);
  const blockName = (record) => `${twoDigits(record.index)} ${state.kinds[record.kind].name}`;
  const blockTime = (run) => (run.blocks || []).reduce((sum, record) => sum + (record.elapsed_seconds || 0), 0);
  /** 최종 채점에 걸린 시간: 전체 경과 시간에서 작업들의 시간을 뺀 것(따로 재지 않으므로). */
  const gradingTime = (run) => (run.final_grade ? Math.max(0, Math.round(((run.elapsed_seconds || 0) - blockTime(run)) * 10) / 10) : 0);

  function gauge(label, value, sub = "") {
    const [name, tip] = gaugeLabel(label);
    return el("div", { class: "gauge" }, name, el("div", { class: "v", text: value }), sub ? el("div", { class: "s", text: sub }) : null, tip);
  }

  /** 주요 지표의 채점 칸: 최종 채점(1~5단계)의 통과 수. */
  function gradeGauge(grade, reason) {
    const done = grade && grade.status !== "error";
    const node = gauge(
      "최종 채점",
      done ? `${num(grade.passed)} / ${num(grade.total)}` : grade ? "채점 못 함" : "채점 안 함",
      done ? `${Math.round((grade.passed / grade.total) * 100)}% 통과` : grade ? grade.message : reason,
    );
    node.classList.add("grade");
    if (done) node.classList.add(grade.status === "passed" ? "pass" : "fail");
    return node;
  }

  /** 최종 채점의 묶음별 결과와 틀린 테스트. */
  /**
   * 최종 채점: 묶음을 가로로 놓고, 칸마다 통과 / 전체와 통과율, 통과한 만큼 찬 막대(회색 바탕에 초록 한 색).
   * 테스트가 없는 묶음은 그리지 않고, 나온 묶음 수만큼 폭을 나눠 갖는다(l2m에는 오류 처리 묶음의 테스트가 없다).
   */
  function gradeBlock(grade) {
    const block = el("div", { class: "card" }, el("h3", {}, "최종 채점", el("small", { text: "1~5단계 요구사항 전체를 히든 테스트로 채점했습니다." })));
    if (!grade) {
      block.append(el("p", { class: "empty", text: "채점하지 않았습니다." }));
      return block;
    }
    if (grade.status === "error") {
      block.append(el("p", { class: "empty", text: `채점하지 못했습니다: ${grade.message}` }));
      return block;
    }
    const shown = GROUPS.filter(([key]) => grade.groups?.[key]?.total);
    block.append(el("div", { class: "groups", style: { gridTemplateColumns: `repeat(${Math.max(shown.length, 1)}, minmax(0, 1fr))` } },
      shown.map(([key, name]) => {
        const { passed, total } = grade.groups[key];
        return el("div", { class: "group" },
          el("span", { class: "name" }, name, el("small", { text: key })),
          el("span", { class: "score" }, el("b", { text: `${num(passed)} / ${num(total)}` }), el("small", { text: `${Math.round((passed / total) * 100)}%` })),
          el("span", { class: "ratio", title: `${num(passed)}개 통과, ${num(total - passed)}개 틀림` }, el("i", { style: { width: `${(passed / total) * 100}%` } })));
      })));
    return block;
  }

  /**
   * 작업별 시간과 비용: 작업마다 한 줄(실행 순서대로). 시간과 비용을 각각 전체에 대한 흐름으로 그린다:
   * 그 작업의 막대가 앞 작업이 끝난 자리에서 시작해, 막대 끝이 그때까지의 누적이다(맨 아래 줄이 합계).
   * 줄마다 이름이 붙어 있어 색을 찾아 읽을 필요가 없고, 길이로 어느 작업이 많이 썼는지, 자리로 언제 썼는지가 보인다.
   * 시간과 비용은 단위가 달라 한 축에 그리지 않고 나란히 둔다.
   */
  function blocksBlock(summary) {
    const records = summary.blocks || [];
    const block = el("div", { class: "card" }, el("h3", {}, "작업별 시간과 비용", el("small", { text: "비용은 OpenAI API 표준 요금으로 환산한 값입니다." })));
    if (!records.length) {
      block.append(el("p", { class: "empty", text: "실행한 작업이 없습니다." }));
      return block;
    }
    const name = blockName;
    const model = (record) => (record.kind === "T" ? `${rangeText(record.scope)} 테스트` : `${shortName(models[record.model]?.name || record.model)} · ${effortName(record.effort)}`);
    const grading = gradingTime(summary);
    const time = blockTime(summary) + grading;
    const costs = records.filter((record) => record.kind !== "T").map((record) => record.cost?.usd);
    const cost = costs.length && !costs.some((value) => value == null) ? costs.reduce((sum, value) => sum + value, 0) : null;

    /** 흐름 한 칸: 회색 길 위에, 앞까지의 누적(before)에서 시작하는 그 작업의 막대. */
    const lane = (before, value, whole, title) =>
      el("span", { class: "lane-track", title },
        value > 0 && whole > 0 ? el("i", { style: { left: `${(before / whole) * 100}%`, width: `${Math.max(0.8, (value / whole) * 100)}%` } }) : null);
    let timeSoFar = 0;
    let costSoFar = 0;
    const rows = records.map((record) => {
      const seconds = record.elapsed_seconds || 0;
      const usd = record.kind === "T" ? 0 : record.cost?.usd || 0;
      const row = el("div", { class: `flow-row k-${record.kind}` },
        el("span", { class: "who" }, el("span", { class: "letter", text: record.kind }), el("b", { text: name(record) }), el("small", { text: model(record) })),
        lane(timeSoFar, seconds, time, `${name(record)}: ${duration(seconds)} (누적 ${duration(timeSoFar + seconds)})`),
        el("span", { class: "num", text: record.elapsed_seconds != null ? duration(seconds) : "–" }),
        lane(costSoFar, usd, cost || 0, record.kind === "T" ? `${name(record)}: Codex를 쓰지 않습니다` : `${name(record)}: ${money(record.cost?.usd)} (누적 ${money(costSoFar + usd)})`),
        el("span", { class: "num", text: record.kind === "T" ? "–" : money(record.cost?.usd) }));
      timeSoFar += seconds;
      costSoFar += usd;
      return row;
    });
    if (summary.final_grade) {
      rows.push(el("div", { class: "flow-row grading" },
        el("span", { class: "who" }, el("span", { class: "letter", text: "✓" }), el("b", { text: "최종 채점" }), el("small", { text: `${rangeText(state.checkpoints)} 테스트` })),
        lane(timeSoFar, grading, time, `최종 채점: ${duration(grading)}`),
        el("span", { class: "num", text: duration(grading) }),
        lane(0, 0, 0, "최종 채점: Codex를 쓰지 않습니다"),
        el("span", { class: "num", text: "–" })));
    }
    block.append(el("div", { class: "flow" },
      el("div", { class: "flow-row head" }, el("span", { text: "작업" }), el("span", { text: "시간" }), el("span", {}), el("span", { text: "환산 비용" }), el("span", {})),
      rows,
      el("div", { class: "flow-row total" }, el("span", { text: "합계" }), el("span", {}), el("span", { class: "num", text: duration(time) }), el("span", {}), el("span", { class: "num", text: money(cost) }))));
    return block;
  }

  /** 채점에서 틀린 것: 틀린 테스트 앞의 몇 개. */
  function failuresBlock(failures, failedCount) {
    if (!failures?.length) return null;
    const table = el("table", { class: "failures" }, el("tr", {}, el("th", { text: "틀린 테스트" }), el("th", { text: "단계" }), el("th", { text: "묶음" }), el("th", { text: "이유" })));
    for (const failure of failures.slice(0, MAX_ROWS)) {
      table.append(el("tr", {},
        el("td", { class: "mono", text: String(failure.name).split("::").pop() }),
        el("td", { class: "nowrap", text: `${String(failure.checkpoint).replace(/\D/g, "")}단계` }),
        el("td", { class: "nowrap", text: GROUPS.find(([key]) => key === failure.group)?.[1] || failure.group }),
        el("td", { class: "mono", text: reason(failure.message) })));
    }
    return el("div", { class: "card" }, el("h3", {}, "채점에서 틀린 것", el("small", { text: failedCount > MAX_ROWS ? `${num(failedCount)}개 중 앞의 ${MAX_ROWS}개` : `${num(failedCount)}개` })), table);
  }

  /** link: 맨 아래에 "실행 화면 다시 보기"와 "이 실행의 로그 다운로드"를 둘지(사전 실행 기록에는 두지 않는다). */
  function renderDetail(data, { link = true } = {}) {
    detail.replaceChildren();
    top.replaceChildren();
    if (!data) return;
    const summary = data.summary;
    const totals = summary.totals || {};

    // ---- 위: 기본 정보와 주요 지표. 이름은 실행 화면의 계기판과 같다.
    const has = totals.input_total != null;
    const calls = totals.calls;
    top.append(el("p", { class: "info", text: summary.status_message }));
    top.append(
      el("div", { class: "gauges" },
        gradeGauge(summary.final_grade, summary.status_message),
        gauge("경과 시간", duration(summary.elapsed_seconds)),
        // OpenAI API 표준 요금으로 계산한 값. 요금표와 계산은 runner/count_tokens.py의 estimated_cost에 있다.
        gauge("누적 환산 비용", totals.cost_usd != null ? `$${totals.cost_usd.toFixed(3)}` : "–", totals.cost_usd != null ? "OpenAI API 표준 요금" : ""),
        gauge("모델 호출", calls != null ? `${num(calls)}회` : "–"),
        gauge("cache hit", has && totals.input_total ? `${Math.round((totals.cached_input / totals.input_total) * 100)}%` : "–", has ? "입력 중 재사용한 비율" : ""),
      ),
    );

    // ---- 아래: 이번 실행의 세부
    detail.append(gradeBlock(summary.final_grade), blocksBlock(summary));
    const wrong = failuresBlock(data.final_failures, data.final_failed_count);
    if (wrong) detail.append(wrong);
    const tail = el("div", { class: "card" });
    for (const record of summary.blocks || []) {
      if (!record.final_message) continue;
      tail.append(el("details", { class: "fold" }, el("summary", { text: `${twoDigits(record.index)} ${state.kinds[record.kind].name}: Codex의 마지막 응답` }), el("pre", { text: record.final_message })));
    }
    if (link) {
      tail.append(el("div", { class: "links" },
        el("a", { href: `#/run/${summary.id}`, text: "실행 화면 다시 보기" }),
        // 실행 폴더 전체(작업 설계, Codex 기록, 채점 결과, 만든 코드)를 ZIP 하나로 받는다. 데모에는 없다.
        !state.demo && el("a", { href: `/api/runs/${summary.id}/download`, download: "", text: "이 실행의 로그 다운로드" }),
        // 화면의 대화 칸(analysis.js)이 동작하지 않을 때를 위한 길: 새 창에서 대화형 Codex를 연다. Windows에서만 있다.
        state.analysis?.window && el("a", {
          href: "#",
          text: "cmd 창에서 Codex 열기",
          title: "화면의 로그 분석이 동작하지 않을 때, 새 창에서 Codex를 열어 이 실행의 기록에 대해 질문할 수 있습니다.",
          onclick: (event) => {
            event.preventDefault();
            api(`/api/runs/${summary.id}/analysis/window`, { method: "POST", body: {} }).catch((error) => alert(error.message));
          },
        })));
    }
    if (tail.children.length) detail.append(tail);
  }

  // ---- 오른쪽: 누적 비교. 줄의 짜임은 실습 1의 "실행별 총 token 비교"를 따른다 ----
  //   왼쪽: 실행 이름과 구성(P → I → T …) / 오른쪽: 이름표가 붙은 굵은 막대 세 줄(채점, 시간, 비용)과 값
  //   막대는 실행들 중 가장 큰 값이 끝까지 차는 길이다. 시간·비용 막대의 조각은 작업(작업 색) 순서대로다.

  // 구성 보기: 그 실행의 설정 전체를 한 장으로 보여 주는 창. 표는 작업 설계의 실행 전 확인 창과 같고(summary.js),
  // 작업마다 Input·Output과 추가 프롬프트가 더 붙는다. 결과 화면에 펼치지 않고 창으로 띄운다(사용자 결정 2026-12-17).
  const configDialog = el("dialog", { class: "summary-dialog", "aria-labelledby": "config-title" });
  document.body.append(configDialog);
  // 창 바깥(어두운 바탕)을 누르면 닫는다.
  configDialog.addEventListener("click", (event) => {
    if (event.target === configDialog) configDialog.close();
  });

  function showConfig(name, pipeline) {
    const { counts, legend, table } = summaryBody(state, pipeline, { details: true });
    configDialog.replaceChildren(el("div", { class: "summary" },
      el("div", { class: "sum-top" }, el("h2", { id: "config-title", text: `${name}의 구성` }), counts),
      legend,
      table,
      el("div", { class: "sum-actions" }, el("button", { type: "button", class: "ghost", onclick: () => configDialog.close() }, "닫기"))));
    configDialog.showModal();
  }

  /** 막대 한 줄: [이름표, 길(조각들), 값]. parts: [{ kind | cls, value, title }], most: 길 끝에 해당하는 값 */
  function bar(name, value, parts, most) {
    return [
      el("span", { class: "what", text: name }),
      el("span", { class: "track" }, parts.filter((part) => part.value > 0).map((part) =>
        el("i", { class: part.cls || `k-${part.kind}`, style: { width: `${(part.value / most) * 100}%` }, title: part.title }))),
      el("b", { text: value }),
    ];
  }

  /** selectable: 줄을 눌러 그 실행의 결과로 갈 수 있는지(사전 실행 기록은 보기만 한다). 이름(name)이 있는 기록은 그 이름으로 적는다. */
  function renderCompare(runs, selectedId, { selectable = true } = {}) {
    compare.replaceChildren();
    const card = el("div", { class: "card" }, el("h3", {}, "실행별 구성과 결과", el("small", { text: "채점은 채점끼리, 시간은 시간끼리, 비용은 비용끼리 비교합니다." })));
    compare.append(card);
    const done = runs.map((run, index) => ({ run, order: index + 1 })).filter(({ run }) => run.status !== "running");
    if (!done.length) {
      card.append(el("p", { class: "empty", text: "아직 끝난 실행이 없습니다." }));
      return;
    }
    const mostTime = Math.max(1, ...done.map(({ run }) => run.elapsed_seconds || 0));
    const mostCost = Math.max(0.000001, ...done.map(({ run }) => run.totals?.cost_usd || 0));
    card.append(
      el("div", { class: "legend" },
        el("span", {}, el("i", { style: { background: "var(--pass)" } }), "채점 통과"),
        ["P", "I", "R", "T"].map((kind) => el("span", {}, el("i", { style: { background: `var(--k-${kind})` } }), state.kinds[kind].name)),
        el("span", {}, el("i", { style: { background: "var(--ink-3)" } }), "최종 채점")),
      ...done.map(({ run, order }) => {
        const records = run.blocks || [];
        const grade = run.final_grade && run.final_grade.status !== "error" ? run.final_grade : null;
        const cost = run.totals?.cost_usd;
        // 화살표는 뒤 작업에 붙여 한 덩어리로 둔다(줄이 바뀔 때 화살표만 줄 끝에 남지 않게).
        const sequence = (run.pipeline || []).map((block, at) =>
          el("span", { class: "seq-step" },
            at ? el("span", { class: "arrow", text: "→" }) : null,
            el("span", {
              class: `letter k-${block.kind}`,
              text: block.kind,
              title: block.kind === "T" ? `${state.kinds.T.name} ${rangeText(block.scope)}` : `${state.kinds[block.kind].name} · ${shortName(models[block.model]?.name || block.model)} · ${effortName(block.effort)} · ${rangeText(block.scope)}`,
            })));
        const open = () => onSelect?.(run.id);
        const name = run.name || `실행 ${order}`;
        // 구성 보기: 줄을 누른 것으로 치지 않게 한다(줄을 누르면 그 실행의 결과로 간다). 보기만 하는 줄(사전 실행 기록)에는 두지 않는다.
        const config = selectable && (run.pipeline || []).length
          ? el("button", {
            type: "button",
            class: "cmp-config",
            title: "이 실행의 작업별 설정을 모두 봅니다.",
            onclick: (event) => {
              event.stopPropagation();
              showConfig(name, run.pipeline);
            },
            onkeydown: (event) => event.stopPropagation(),
          }, "구성 보기")
          : null;
        const press = selectable
          ? {
            title: run.id === selectedId ? "지금 보고 있는 실행" : "이 실행의 결과 보기",
            role: "button",
            tabindex: "0",
            onclick: open,
            onkeydown: (event) => {
              if (event.key !== "Enter" && event.key !== " ") return;
              event.preventDefault();
              open();
            },
          }
          : {};
        return el("div", { class: `runrow${run.id === selectedId ? " on" : ""}${selectable ? "" : " fixed"}`, ...press },
        el("div", { class: "label" }, name,
          el("span", { class: "cmp-seq" }, sequence),
          config,
          run.status === "completed" ? null : el("span", { class: "badge fail", title: run.status_message, text: run.status === "stopped" ? "중단" : `${run.failed_block}번 작업에서 실패` })),
        el("div", { class: "bars" },
          bar("채점", grade ? `${num(grade.passed)} / ${num(grade.total)}` : "–",
            grade ? [{ cls: "pass", value: grade.passed, title: `${num(grade.passed)}개 통과 (${Math.round((grade.passed / grade.total) * 100)}%)` }] : [], grade?.total || 1),
          bar("시간", duration(run.elapsed_seconds), [
            ...records.map((record) => ({ kind: record.kind, value: record.elapsed_seconds || 0, title: `${blockName(record)} ${duration(record.elapsed_seconds)}` })),
            { cls: "grading", value: gradingTime(run), title: `최종 채점 ${duration(gradingTime(run))}` },
          ], mostTime),
          bar("비용", money(cost), records.filter((record) => record.kind !== "T").map((record) => ({ kind: record.kind, value: record.cost?.usd || 0, title: `${blockName(record)} ${money(record.cost?.usd)}` })), mostCost)));
      }),
    );
  }

  return { renderDetail, renderCompare };
}
