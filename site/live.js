// 실행 화면: 파이프라인이 도는 동안 Codex가 하는 일을 실시간 기록으로 그린다. 실습 1의 실행 화면(live.js)을 가져왔다.
//   계기판        누적 환산 비용, 경과 시간, 완료 작업, 모델 호출, cache hit. 그 아래 완료한 작업의 비율 막대
//   진행 (왼쪽)   Codex가 한 일을 순서대로. 작업이 바뀌는 곳에 그 작업의 이름 줄을 넣는다.
//   작업 (오른쪽) 작업마다 한 줄: 상태 표시(완료 체크, 실행 중 회전, 대기 점), 번호·종류, 상태 글(걸린 시간, 테스트 결과).
//                 맨 아래에 최종 채점 줄을 둔다: 작업이 다 끝난 뒤 채점하는 동안 멈춘 것처럼 보이지 않게(사용자 지시 2026-12-09).
// 실습 1에만 있던 것(질문, context에 들어온 것, 읽은 문서)은 가져오지 않았다.

import { $, duration, el, num } from "./util.js";

const KIND = { message: "메시지", command: "명령", file_change: "파일", other: "기타" };
const CHANGE = { add: "추가", update: "수정", delete: "삭제" };
// 작업의 상태(러너 pipeline.BLOCK_MESSAGES의 키). 아직 시작하지 않은 작업은 "대기".
const STATUS = {
  running: "실행 중",
  completed: "완료",
  "no-change": "코드 변경 없음",
  "no-output": "산출물 없음",
  "codex-failed": "실패",
  timeout: "시간 초과",
  stopped: "중단",
  error: "오류",
};
const GOOD = new Set(["completed", "no-change"]);
const SVG = "http://www.w3.org/2000/svg";
const money = (usd) => (usd == null ? "–" : `$${usd.toFixed(3)}`);

/** 상태 표시: 완료 = 체크, 실행 중 = 회전, 대기 = 점, 실패·시간 초과·오류 = 느낌표, 중단 = 네모 */
function statusIcon(status) {
  const node = el("span", { class: "status-icon", "aria-hidden": "true" });
  if (!status || status === "running") return node;
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  const path = document.createElementNS(SVG, "path");
  path.setAttribute("d", GOOD.has(status) ? "m4.5 8.3 2.3 2.3 4.7-5" : status === "stopped" ? "M5.5 5.5h5v5h-5z" : "M8 4.2v4.6M8 11.3v.2");
  svg.append(path);
  node.append(svg);
  return node;
}

export function createLive(state) {
  const gauges = $("#gauges");
  const timeline = $("#timeline");
  const scroller = $("#timeline-box");
  const blocksBox = $("#run-blocks");
  const progress = $("#run-progress");
  const models = Object.fromEntries(state.models.map((model) => [model.id, model]));
  const shortName = (name) => name.split("-").pop();
  const effortName = (effort) => effort.charAt(0).toUpperCase() + effort.slice(1);
  const twoDigits = (number) => String(number).padStart(2, "0");
  const rangeText = (number) => (number === 1 ? "1단계" : `1~${number}단계`);
  let shownSteps = 0;
  let lastBlock = 0;
  let pipeline = [];

  const label = (block) =>
    block.kind === "T"
      ? `${state.kinds.T.name} ${rangeText(block.scope)}`
      : `${state.kinds[block.kind].name} · ${shortName(models[block.model]?.name || block.model)} · ${effortName(block.effort)}`;

  // ---- 계기판 ----
  function gauge(name, value, sub) {
    return el("div", { class: "gauge" }, el("div", { class: "k" }, el("span", { class: "name", text: name })), el("div", { class: "v", text: value }), el("div", { class: "s", text: sub || " " }));
  }

  /**
   * 최종 채점이 지금 어디쯤인지: "waiting" 아직 작업이 돌고 있음 / "running" 채점하는 중 / "done" 채점을 마침 /
   * "none" 채점 없이 끝남(중단). 작업이 다 끝났거나 한 작업이 실패해 멈추면, 지금까지의 코드로 최종 채점을 한다.
   */
  function gradingPhase(detail) {
    if (detail.summary?.final_grade) return "done";
    if (!detail.running) return "none";
    const records = detail.blocks;
    const settled = records.length > 0 && records.every((record) => record.status !== "running");
    const stopped = settled && !GOOD.has(records.at(-1).status);
    return settled && (records.length === pipeline.length || stopped) ? "running" : "waiting";
  }

  function drawGauges({ elapsed, tokens, cost, running, records, grading }) {
    // token 숫자와 비용은 Codex의 세션 기록에서 온다. 아직 못 읽었으면 줄표로 둔다.
    const waiting = running ? "집계 중" : "기록 없음";
    const has = tokens?.input_total != null;
    const calls = tokens?.calls;
    const done = records.filter((record) => record.status !== "running").length;
    const current = records.find((record) => record.status === "running");
    gauges.replaceChildren(
      gauge("누적 환산 비용", money(cost), cost != null ? "OpenAI API 표준 요금" : waiting),
      gauge("경과 시간", duration(elapsed), running ? "실행 중" : "끝남"),
      gauge("완료 작업", `${done} / ${pipeline.length}`, current ? `${twoDigits(current.index)} ${state.kinds[current.kind].name} 실행 중` : grading === "running" ? "최종 채점 중" : running ? "준비 중" : ""),
      gauge("모델 호출", calls != null ? `${num(calls)}회` : "–", calls != null ? "" : waiting),
      gauge("cache hit", has && tokens.input_total ? `${Math.round((tokens.cached_input / tokens.input_total) * 100)}%` : "–", has ? "입력 중 재사용한 비율" : waiting),
    );
    const share = pipeline.length ? done / pipeline.length : 0;
    progress.firstChild.style.width = `${share * 100}%`;
    progress.setAttribute("aria-valuenow", String(Math.round(share * 100)));
  }

  // ---- 작업 목록 ----
  /** 맨 아래의 최종 채점 줄: 대기 / 채점 중 / 통과 수와 걸린 시간. 걸린 시간은 전체 시간에서 작업들의 시간을 뺀 것이다. */
  function gradingRow(detail) {
    const phase = gradingPhase(detail);
    const grade = detail.summary?.final_grade;
    const status = phase === "running" ? "running" : phase === "waiting" ? null : phase === "none" ? "stopped" : grade.status === "error" ? "error" : "completed";
    const spent = (detail.blocks || []).reduce((sum, record) => sum + (record.elapsed_seconds || 0), 0);
    const time = phase === "done" && detail.summary.elapsed_seconds != null ? duration(Math.max(0, detail.summary.elapsed_seconds - spent)) : "";
    const text = phase === "running" ? "채점 중"
      : phase === "waiting" ? "대기"
        : phase === "none" ? "채점 안 함"
          : grade.status === "error" ? "채점 못 함"
            : [`${num(grade.passed)} / ${num(grade.total)} 통과`, time].filter(Boolean).join(" · ");
    return el("li", { class: `run-block grading${status ? ` is-${status}` : " is-waiting"}${status === "error" ? " is-bad" : ""}` },
      statusIcon(status),
      el("span", { class: "num" }),
      el("span", { class: "letter", text: "✓" }),
      el("span", { class: "what", text: `최종 채점 · ${rangeText(state.checkpoints)} 테스트` }),
      el("span", { class: "state", text }));
  }

  function drawBlocks(detail) {
    const records = detail.blocks;
    const byIndex = new Map(records.map((record) => [record.index, record]));
    blocksBox.replaceChildren(
      ...pipeline.map((block, offset) => {
        const index = offset + 1;
        const record = byIndex.get(index);
        const status = record?.status;
        const result = record?.test ? `${num(record.test.passed)} / ${num(record.test.total)} 통과` : "";
        const time = record && status !== "running" && record.elapsed_seconds != null ? duration(record.elapsed_seconds) : "";
        return el(
          "li",
          { class: `run-block k-${block.kind}${status ? ` is-${status}` : " is-waiting"}${status && !GOOD.has(status) && status !== "running" ? " is-bad" : ""}` },
          statusIcon(status),
          el("span", { class: "num", text: twoDigits(index) }),
          el("span", { class: "letter", text: block.kind }),
          el("span", { class: "what", text: label(block) }),
          el("span", { class: "state", text: [STATUS[status] || "대기", result, time].filter(Boolean).join(" · ") }),
        );
      }),
      gradingRow(detail),
    );
  }

  // ---- 진행 ----
  function stepRow(step) {
    let what = "";
    let tag = "";
    if (step.kind === "message") what = step.text;
    else if (step.kind === "command") {
      what = step.command;
      tag = step.status === "failed" ? `실패${step.exit_code != null ? ` (종료 코드 ${step.exit_code})` : ""}` : step.output_chars ? `출력 ${num(step.output_chars)}자` : "";
    } else if (step.kind === "file_change") {
      what = step.changes.map((change) => `${CHANGE[change.kind] || change.kind} ${change.path}`).join(", ");
      tag = step.status === "failed" ? "실패" : "";
    } else what = step.text || step.item_type;

    const hasOutput = step.kind === "command" && step.output;
    const row = el(
      "div",
      { class: "row" },
      el("span", { class: "i", text: String(step.index) }),
      el("span", { class: "kind", text: KIND[step.kind] || step.kind }),
      el("span", { class: "what", title: step.kind === "message" ? null : what, text: what }),
      el("span", { class: "tag", text: tag }),
      // 그 명령의 출력이 얼마나 컸는지
      step.kind === "command" && step.output_chars
        ? el("span", { class: "size k-other", title: `출력 ${num(step.output_chars)}자`, style: { width: `${Math.max(3, Math.min(72, Math.round(step.output_chars / 450)))}px` } })
        : el("span", { class: "size none" }),
    );
    const item = el("li", { class: `step ${step.kind}${step.status === "failed" ? " failed" : ""}${hasOutput ? " has-output" : ""}` }, row);
    if (hasOutput) {
      let pre = null;
      row.addEventListener("click", () => {
        if (pre) {
          pre.remove();
          pre = null;
          return;
        }
        const more = step.output_chars > step.output.length ? `\n… (${num(step.output_chars)}자 중 앞부분. 전체는 블록 폴더의 events.jsonl에서)` : "";
        pre = el("pre", { text: step.output + more });
        item.append(pre);
      });
    }
    return item;
  }

  function addSteps(steps) {
    if (!steps.length) return;
    const nearBottom = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 80;
    for (const step of steps) {
      if (step.index <= shownSteps) continue;
      if (step.block !== lastBlock) {
        // 작업이 바뀌는 곳: 그 작업의 이름 줄
        const block = pipeline[step.block - 1];
        if (block) timeline.append(el("li", { class: `block-head k-${block.kind}` }, el("span", { class: "letter", text: block.kind }), `${twoDigits(step.block)} ${label(block)}`));
        lastBlock = step.block;
      }
      timeline.append(stepRow(step));
      shownSteps = step.index;
    }
    if (nearBottom) scroller.scrollTop = scroller.scrollHeight;
  }

  return {
    /** 새 실행을 그리기 전에 비운다. */
    reset() {
      shownSteps = 0;
      lastBlock = 0;
      pipeline = [];
      timeline.replaceChildren();
      blocksBox.replaceChildren();
      drawGauges({ elapsed: 0, tokens: null, cost: null, running: true, records: [] });
    },
    /** 서버가 준 새 일과 지금까지의 상태를 반영한다. */
    update(detail) {
      pipeline = detail.pipeline;
      addSteps(detail.steps);
      drawBlocks(detail);
      drawGauges({ elapsed: detail.elapsed, tokens: detail.tokens, cost: detail.cost_usd, running: detail.running, records: detail.blocks, grading: gradingPhase(detail) });
      if (!detail.steps.length && !shownSteps && !detail.running && !timeline.children.length) {
        timeline.append(el("li", { class: "empty", text: "기록된 것이 없습니다." }));
      }
    },
    tick(elapsed) {
      const value = gauges.querySelectorAll(".gauge .v")[1];
      if (value) value.textContent = duration(elapsed);
    },
    stepCount: () => shownSteps,
  };
}
