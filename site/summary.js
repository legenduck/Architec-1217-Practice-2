// 구성 요약표: 구성 하나(작업 목록)를 표 한 장으로 보여 준다. 작업마다 한 줄이고, 단계마다 막대 두 줄이다
// (참고 시안의 생각만 가져옴).
//   위 줄 = 제공한 요구사항, 아래 줄 = 맡긴 범위(테스트는 테스트 범위). 맨 아래는 최종 채점.
// 같이 쓰는 곳: 작업 설계의 실행 전 확인 창(design.js)과 결과 화면 누적 비교의 "구성 보기" 창(results.js).
// details를 켜면(구성 보기 창) 작업마다 한 줄이 더 붙는다: Input(받은 자료)과 Output(만든 자료), 적었다면 추가 프롬프트.
//   자료 표시의 규칙은 작업 설계 카드(design.js의 ioParts)와 같다. 한쪽을 바꾸면 다른 쪽도 바꾼다.

import { el } from "./util.js";

const KIND_ORDER = ["P", "I", "R", "T"];
const INPUT_LABELS = { plan: "plan.md", review: "review.md", test: "테스트 결과" };
const OUTPUTS = { P: "plan.md", I: "코드", R: "review.md", T: "테스트 결과" };
const shortName = (name) => name.split("-").pop(); // GPT-6.1-Terra → Terra
const effortName = (effort) => effort.charAt(0).toUpperCase() + effort.slice(1); // high → High
const twoDigits = (number) => String(number).padStart(2, "0");

/**
 * 요약표의 조각들을 돌려준다. 제목과 버튼은 쓰는 쪽이 붙인다.
 *   counts  종류별·모델별 작업 수 한 줄 / legend  막대 두 줄의 뜻 / table  작업마다 한 줄과 최종 채점
 */
export function summaryBody(state, blocks, { details = false } = {}) {
  const kinds = state.kinds;
  const models = Object.fromEntries(state.models.map((model) => [model.id, model]));
  const steps = Array.from({ length: state.checkpoints }, (_, offset) => offset + 1);
  const count = (kind) => blocks.filter((block) => block.kind === kind).length;
  const kindsLine = KIND_ORDER.filter(count).map((kind) => `${kinds[kind].name} ${count(kind)}`).join(" · ");
  const modelsLine = state.models
    .map((model) => [shortName(model.name), blocks.filter((block) => block.kind !== "T" && block.model === model.id).length])
    .filter(([, number]) => number)
    .map(([name, number]) => `${name} ${number}`)
    .join(" · ");
  const lanes = (shown, worked) =>
    steps.map((step) => el("span", { class: "sum-stage" },
      el("i", { class: `lane spec${shown(step) ? " on" : ""}` }),
      el("i", { class: `lane work${worked(step) ? " on" : ""}` })));
  const head = el("div", { class: "sum-row sum-head" },
    el("span", { text: "작업 · 모델" }),
    ...steps.map((step) => el("span", { class: "sum-step", text: `${step}단계` })),
  );

  // 자료의 판: 그 작업이 같은 종류 중 몇 번째인지(plan.md v1, v2, …). 자료를 만든 작업은 앞에서 가장 가까운 것이다.
  const versionOf = (at) => blocks.slice(0, at + 1).filter((other) => other.kind === blocks[at].kind).length;
  const nearest = (kind, index) => {
    for (let at = index - 1; at >= 0; at -= 1) if (blocks[at].kind === kind) return at;
    return -1;
  };
  const fileTag = (kind, text, version) => el("span", { class: `io-file k-${kind}`, text: `${text} v${version}` });
  /** 작업 줄 아래의 한 줄: Input(왼쪽)과 Output(오른쪽), 추가 프롬프트를 적은 작업이면 그 글. */
  function detail(block, index) {
    const coder = nearest("I", index); // 지금의 코드: 앞에서 가장 가까운 구현 작업이 만든 판
    const inputs = coder >= 0 ? [fileTag("I", "코드", versionOf(coder))] : [];
    for (const name of (block.kind !== "T" && block.inputs) || []) {
      const from = nearest(state.producers[name], index);
      if (from >= 0) inputs.push(fileTag(blocks[from].kind, INPUT_LABELS[name], versionOf(from)));
    }
    const prompt = block.kind === "T" ? "" : String(block.prompt || "").trim();
    return el("div", { class: "sum-detail" },
      el("div", { class: "sum-files" },
        el("span", { class: "sum-side" }, el("span", { class: "sum-label", text: "Input" }),
          inputs.length ? el("span", { class: "sum-tags" }, inputs) : el("span", { class: "muted", text: "없음" })),
        el("span", { class: "sum-side" }, el("span", { class: "sum-label", text: "Output" }), fileTag(block.kind, OUTPUTS[block.kind], versionOf(index)))),
      prompt ? el("div", { class: "sum-prompt" }, el("span", { class: "sum-label", text: "추가 프롬프트" }), el("p", { text: prompt })) : null);
  }

  const rows = blocks.flatMap((block, index) => {
    const model = models[block.model];
    const test = block.kind === "T";
    // 예전 기록에는 제공한 요구사항이 숫자 N(1~N단계)으로 적힌 것이 있다.
    const shown = Array.isArray(block.spec) ? block.spec : steps.filter((step) => step <= block.spec);
    const row = el("div", { class: `sum-row k-${block.kind}` },
      el("span", { class: "sum-info" },
        el("span", { class: "sum-name" },
          el("span", { class: "sum-num", text: twoDigits(index + 1) }),
          el("span", { class: "sum-letter", text: block.kind }),
          el("b", { text: kinds[block.kind].name }),
          test ? null : el("span", { class: "sum-model", text: `${model ? shortName(model.name) : block.model} · ${effortName(block.effort)}` }))),
      ...lanes((step) => !test && shown.includes(step), (step) => step <= block.scope));
    return details ? [row, detail(block, index)] : [row];
  });
  const final = el("div", { class: "sum-row sum-final" },
    el("span", { class: "sum-info" },
      el("span", { class: "sum-name" }, el("b", { text: "최종 채점" }))),
    ...lanes(() => false, () => true));
  const key = (cls, text) => el("span", { class: "sum-key" }, el("i", { class: `lane ${cls} on` }), text);
  return {
    counts: el("p", { class: "sum-counts" }, el("span", { text: kindsLine }), modelsLine ? el("span", { text: modelsLine }) : null),
    legend: el("div", { class: "sum-legend" }, key("spec", "위 줄: 제공한 요구사항"),
      el("span", { class: "sum-key" }, el("span", { class: "sum-swatches" }, KIND_ORDER.map((kind) => el("i", { class: `lane work on k-${kind}` }))), "아래 줄: 작업 범위")),
    table: el("div", { class: `sum-table${details ? " detailed" : ""}` }, head, ...rows, final),
  };
}
