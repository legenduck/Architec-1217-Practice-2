// 작업 설계: 작업을 위에서 아래로 놓아 "개발을 어떻게 맡길지"를 정한다.
//
// 틀(사용자가 정한 조사 결과)과 여기에 옮긴 것
//   전체 흐름 · Teachable Machine   단순한 구성(구현 작업 하나)에서 시작한다. 카드마다 할 일이 하나씩 분명하다.
//   편집 · Apple Shortcuts          가운데 세로 목록. 작업 사이는 가운데 선으로 잇는다. 추가, 순서 바꾸기, 삭제.
//   교육적 상호작용 · PhET           조작할 것을 줄이고 이름표는 짧게. 설정을 바꾸면 카드의 값이 바로 바뀐다(즉각적인 피드백).
//                                   되돌리기(처음 구성으로, 삭제 취소)가 쉬워서 마음 놓고 바꿔 볼 수 있다.
//   산출물 전달 · Dify               넘기는 것을 "1번 작업의 plan.md"처럼 만든 작업과 파일 이름으로 보여 준다.
//   원칙                            설정은 값을 눌렀을 때만 펼친다(Progressive Disclosure). 설정 이름은 기술 용어가
//                                   아니라 수강생이 내리는 결정으로 적는다.
// 모양(색, 글꼴, 머리와 바닥)은 실습 1 사이트 그대로다.
//
// 카드 한 장은 사용자가 준 시안(2026-12-09)을 따른다(값 옆의 드롭다운은 빼라는 지시).
//   제목 줄   손잡이 · 번호 · 종류 · 종류 글자 · 오른쪽에 기본 역할 지침 보기, 조정 버튼
//             손잡이: 끌면 순서를 옮기고, 누르면 메뉴(설정, 위로·아래로 옮기기, 복제, 삭제)가 뜬다(Notion의 블록 손잡이).
//             조정 버튼: 누르면 카드 오른쪽에 세부 설정이 뜬다. 값 칸을 눌러서는 열리지 않는다(사용자 지시).
//   값 줄     모델 | 추론 강도 | 제공 요구사항 | ○○ 범위
// 수강생에게 보이는 말(사용자 결정 2026-12-09): 과제의 checkpoint 1~5는 "1~5단계 요구사항", 명세는 "요구사항".
// 요구사항은 몇 단계부터 몇 단계까지든 자유롭게 제공하고(두 손잡이 슬라이더), 맡길 범위는 제공한 가장 높은 단계를
// 넘지 못한다(슬라이더).
//   아래      추가 프롬프트(비어 있으면 설정을 열었을 때만), 맨 아래 줄 Input(왼쪽) · Output(오른쪽)
//
// 자료(plan.md, review.md, 테스트 결과)는 그것을 만드는 작업이 앞에 있을 때만 넘길 수 있다.
// 고칠 때마다 서버에 저장한다. 서버는 러너가 실행 전에 하는 확인을 한 번 더 한다.

import { $, api, el } from "./util.js";

const KIND_ORDER = ["P", "I", "R", "T"];
// 작업이 하는 일. 종류를 고르는 곳에서만 보여 준다.
const KIND_HELP = {
  P: "구현 계획을 plan.md에 씁니다. 코드는 고치지 않습니다.",
  I: "코드를 쓰고 고칩니다. 한 일을 메시지.md에 남깁니다.",
  R: "지금의 코드를 요구사항과 비교해 review.md에 문제를 적습니다. 코드는 고치지 않습니다.",
  T: "Codex 없이 숨긴 테스트를 돌립니다. 통과한 개수와 틀린 테스트의 이름을 다음 작업에 알려 줍니다.",
};
const INPUT_LABELS = { plan: "plan.md", review: "review.md", test: "테스트 결과" };
// 작업이 만드는 것(러너가 다음 작업에 넘길 수 있는 것). 구현이 남기는 메시지.md는 기록에만 남는다.
const OUTPUTS = { P: "plan.md", I: "코드", R: "review.md", T: "테스트 결과" };
// 추가 프롬프트 칸의 보기 글. 실제로 넣는 글이 아니다.
const PROMPT_EXAMPLES = {
  P: "예: 전체 요구사항을 고려해 구현 구조와 작업 순서를 정리하세요.",
  I: "예: 이번 범위와 관련된 테스트를 직접 돌려 확인하세요.",
  R: "예: 앞 단계 기능이 깨지지 않았는지 중점적으로 보세요.",
};
const SAVE_WAIT = 500;
const SAMPLE_NOTE = "튜토리얼입니다. 여기서 만든 구성은 저장되지 않습니다.";
const TOAST_MS = 8000;

const SVG = "http://www.w3.org/2000/svg";
/** 작은 그림. shapes: [태그, 속성] 목록. 색과 굵기는 CSS에서 정한다. */
function drawing(viewBox, shapes) {
  const node = document.createElementNS(SVG, "svg");
  node.setAttribute("viewBox", viewBox);
  node.setAttribute("aria-hidden", "true");
  for (const [tag, attributes] of shapes) {
    const shape = document.createElementNS(SVG, tag);
    for (const [name, value] of Object.entries(attributes)) shape.setAttribute(name, value);
    node.append(shape);
  }
  return node;
}
/** 끄는 손잡이: 점 여섯 개 */
const gripIcon = () => drawing("0 0 16 16", [3.5, 8, 12.5].flatMap((cy) => [5.5, 10.5].map((cx) => ["circle", { cx, cy, r: 1.4 }])));
/** 조정: 손잡이가 달린 가로줄 두 개 */
const adjustIcon = () =>
  drawing("0 0 20 20", [["path", { d: "M3 6h6.6M14.4 6H17M3 14h2.6M10.4 14H17" }], ["circle", { cx: 12, cy: 6, r: 2.4 }], ["circle", { cx: 8, cy: 14, r: 2.4 }]]);

const rangeText = (number) => (number === 1 ? "1단계" : `1~${number}단계`);
/** 제공하는 요구사항: [1, 2, 3] → "1~3단계", [3] → "3단계", [1, 2, 4] → "1~2, 4단계" */
function stagesText(stages) {
  const runs = [];
  for (const number of [...stages].sort((a, b) => a - b)) {
    if (runs.length && number === runs.at(-1)[1] + 1) runs.at(-1)[1] = number;
    else runs.push([number, number]);
  }
  return `${runs.map(([first, last]) => (first === last ? String(first) : `${first}~${last}`)).join(", ")}단계`;
}
const shortName = (name) => name.split("-").pop(); // GPT-6.1-Terra → Terra
const effortName = (effort) => effort.charAt(0).toUpperCase() + effort.slice(1); // high → High
const twoDigits = (number) => String(number).padStart(2, "0");

export function createDesign(state, { onRun } = {}) {
  const list = $("#pipeline");
  const meta = $("#design-meta");
  const announce = $("#announce");
  const toast = $("#toast");
  const kinds = state.kinds;
  const models = Object.fromEntries(state.models.map((model) => [model.id, model]));
  const total = state.checkpoints;
  const steps = Array.from({ length: total }, (_, offset) => offset + 1);
  const upTo = (number) => steps.slice(0, number); // 1~N단계
  const highest = (spec) => Math.max(...spec); // 맡길 범위의 상한: 제공한 가장 높은 단계
  const span = (low, high) => steps.filter((step) => step >= low && step <= high); // low단계~high단계
  const share = (number) => (number - 1) / (total - 1); // 슬라이더 위 자리(0~1)

  let blocks = []; // 작업 설정. 서버에 저장하는 모양 그대로다.
  let keys = []; // 작업마다 화면에서만 쓰는 이름. 순서가 바뀌어도 같은 작업을 가리킨다.
  let open = null; // 설정을 펼친 작업의 이름
  let menuFor = null; // 손잡이 메뉴를 연 작업의 이름
  const roleShown = new Set(); // 기본 역할 지침을 펼친 작업들
  let inserting = null; // 작업 종류를 고르고 있는 자리(0 ~ blocks.length)
  let removed = null; // 되돌릴 수 있는 마지막 삭제
  let toastTimer = null;
  let saveTimer = null;
  let saveText = "";
  let serverCheck = { ok: true, error: "" };
  let dragFrom = null;
  let loaded = false;
  let sample = null; // 튜토리얼 페이지에서 다루는 구성. 이때는 바꾼 것을 저장하지 않고, 실행도 하지 않는다
  let nextKey = 1;
  const newKey = () => `b${nextKey++}`;

  // ------------------------------------------------------------ 작업 다루기

  /** 새 작업. 바로 앞의 Codex 작업이 있으면 그 모델·effort·범위를 이어받는다. */
  function newBlock(kind, at) {
    const codex = blocks.slice(0, at).reverse().find((block) => block.kind !== "T");
    const scope = codex ? codex.scope : total;
    if (kind === "T") return { kind: "T", scope };
    return {
      kind,
      scope,
      spec: codex ? [...codex.spec] : upTo(scope),
      model: codex ? codex.model : state.defaults.model,
      effort: codex ? codex.effort : state.defaults.effort,
      inputs: defaultInputs(kind, at),
      prompt: "",
    };
  }

  /**
   * 새 작업이 기본으로 받는 자료(사용자 결정 2026-12-09): 앞에 계획 작업이 있으면 계획·리뷰 작업은 그 plan.md를 받는 것이
   * 기본이다. 설정에서 풀 수 있다(러너가 강제하지는 않는다).
   */
  function defaultInputs(kind, at) {
    return (kind === "P" || kind === "R") && producerOf("plan", at) >= 0 ? ["plan"] : [];
  }

  /** 그 자료를 만든 작업: 앞에서 가장 가까운 것. 러너도 가장 최근의 것을 넘긴다. */
  function producerOf(name, index) {
    for (let at = index - 1; at >= 0; at -= 1) if (blocks[at].kind === state.producers[name]) return at;
    return -1;
  }

    // plan.md·review.md·테스트 결과의 판: 그 작업이 같은 종류 중 몇 번째인지(v1, v2, …)
  const versionOf = (at) => blocks.slice(0, at + 1).filter((other) => other.kind === blocks[at].kind).length;
  const VERSIONED = { plan: true, review: true, test: true };
  /** 넘기는 것의 이름: 판까지 "plan.md v1", "테스트 결과 v2" */
  const givenName = (name, from) => (VERSIONED[name] ? `${INPUT_LABELS[name]} v${versionOf(from)}` : INPUT_LABELS[name]);
  /** Input·Output의 자료 표시: 만든 작업의 색으로 칠한 알약, 판이 있으면 "plan.md v1" */
  const fileTag = (kind, text, version = null, extra = "") =>
    el("span", { class: `io-file k-${kind}${extra}`, text: version ? `${text} v${version}` : text });

  const missingOf = (index) => (blocks[index].kind === "T" ? [] : blocks[index].inputs.filter((name) => producerOf(name, index) < 0));

  function changed(message) {
    render();
    if (message) say(message);
    scheduleSave();
  }

  function update(index, changes) {
    Object.assign(blocks[index], changes);
    changed();
  }

  function changeKind(index, kind) {
    const block = blocks[index];
    if (block.kind === kind) return;
    let next;
    if (kind === "T") next = { kind: "T", scope: block.scope };
    else if (block.kind === "T") {
      const fresh = newBlock(kind, index);
      next = { ...fresh, scope: Math.min(block.scope, highest(fresh.spec)) };
    } else {
      const kept = block.inputs.filter((name) => state.inputs[kind].includes(name));
      next = { ...block, kind, inputs: state.inputs[kind].filter((name) => kept.includes(name) || defaultInputs(kind, index).includes(name)) };
    }
    blocks[index] = next;
    changed();
  }

  function add(position, kind) {
    if (blocks.length >= state.max_blocks) return;
    const key = newKey();
    blocks.splice(position, 0, newBlock(kind, position));
    keys.splice(position, 0, key);
    inserting = null;
    open = key;
    changed(`${position + 1}번째에 ${kinds[kind].name} 작업을 넣었습니다.`);
    focusLater(`${key}:kind:${kind}`);
  }

  function duplicate(index) {
    if (blocks.length >= state.max_blocks) return;
    const key = newKey();
    const copy = structuredClone(blocks[index]);
    // 복제한 계획 작업은 바로 앞(원본)에 계획이 있으므로 기본값대로 그 plan.md를 받는다.
    if (copy.kind === "P" && !copy.inputs.includes("plan")) copy.inputs = state.inputs.P.filter((name) => name === "plan" || copy.inputs.includes(name));
    blocks.splice(index + 1, 0, copy);
    keys.splice(index + 1, 0, key);
    changed(`${index + 1}번 작업을 복제해 ${index + 2}번째에 넣었습니다.`);
    focusLater(`${key}:handle`);
  }

  function remove(index) {
    const [block] = blocks.splice(index, 1);
    const [key] = keys.splice(index, 1);
    if (open === key) open = null;
    removed = { block, key, index };
    changed();
    showToast(`${index + 1}번 ${kinds[block.kind].name} 작업을 지웠습니다.`);
  }

  function undoRemove() {
    if (!removed || blocks.length >= state.max_blocks) return;
    const { block, key, index } = removed;
    blocks.splice(index, 0, block);
    keys.splice(index, 0, key);
    removed = null;
    hideToast();
    changed(`${index + 1}번 작업을 되돌렸습니다.`);
    focusLater(`${key}:handle`);
  }

  function move(from, to) {
    if (to < 0 || to >= blocks.length || to === from) return;
    const [block] = blocks.splice(from, 1);
    const [key] = keys.splice(from, 1);
    blocks.splice(to, 0, block);
    keys.splice(to, 0, key);
    changed(`${kinds[block.kind].name} 작업을 ${to + 1}번째로 옮겼습니다.`);
  }

  /** 카드 오른쪽에 세부 설정을 띄운다. 한 번에 한 작업만. */
  function openSettings(key) {
    open = key;
    menuFor = null;
    inserting = null;
    render();
    focusLater(`${key}:kind:${blocks[keys.indexOf(key)].kind}`);
  }

  function closeSettings(key) {
    open = null;
    render();
    focusLater(`${key}:adjust`);
  }

  // ------------------------------------------------------------ 그리기

  function render() {
    const focused = list.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
    const items = [el("li", { class: "edge", text: "빈 작업 폴더에서 시작" })];
    blocks.forEach((block, index) => {
      items.push(slot(index));
      items.push(card(block, index));
    });
    items.push(slot(blocks.length, true));
    items.push(
      el("li", { class: "final" },
        el("span", { class: "final-name", text: "최종 채점" }),
        el("span", { text: `모든 작업이 끝나면 ${rangeText(total)} 요구사항 전체를 숨긴 테스트로 채점합니다.` })),
    );
    list.replaceChildren(...items);
    list.querySelectorAll("li.task").forEach(fitBadge);
    // 설정이 떠 있으면 목록을 왼쪽으로 붙여 카드 오른쪽에 설정 자리를 만든다.
    list.closest(".design")?.classList.toggle("panel-open", open !== null && keys.includes(open));
    if (focused) list.querySelector(`[data-focus="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
    renderMeta();
  }

  /**
   * 종류 글자 네모(P, I…)를 제목 글자의 윗선~아랫선에 정확히 맞춘다. 글자 윗선·아랫선은 글꼴마다 달라(윈도우·맥)
   * 화면에 뜬 글꼴로 제목 글자의 높이를 재서 네모의 크기와 위치를 정한다. 위치는 transform이라 줄 높이는 그대로다.
   */
  const measure = document.createElement("canvas").getContext("2d");
  function glyphBox(node) {
    const marker = document.createElement("span");
    marker.style.cssText = "display:inline-block;width:0;height:0;vertical-align:baseline";
    node.prepend(marker);
    const baseline = marker.getBoundingClientRect().top;
    marker.remove();
    const style = getComputedStyle(node);
    measure.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const metrics = measure.measureText(node.textContent);
    return { top: baseline - metrics.actualBoundingBoxAscent, bottom: baseline + metrics.actualBoundingBoxDescent };
  }
  function fitBadge(item) {
    const kind = item.querySelector(".kind");
    const badge = item.querySelector(".letter");
    if (!kind || !badge) return;
    badge.style.transform = "";
    const glyph = glyphBox(kind);
    const size = `${glyph.bottom - glyph.top}px`;
    badge.style.width = badge.style.height = size;
    badge.style.transform = `translateY(${glyph.top - badge.getBoundingClientRect().top}px)`;
  }

  /** 작업 사이의 자리. 누르면 그 자리에서 넣을 작업을 고른다. */
  function slot(position, last = false) {
    const full = blocks.length >= state.max_blocks;
    if (inserting === position) {
      return el(
        "li",
        { class: "chooser" },
        el("div", { class: "chooser-title" }, "어떤 작업을 넣을까요?",
          el("button", { class: "text-button", "data-focus": `slot${position}:cancel`, onclick: () => { inserting = null; render(); } }, "취소")),
        el("div", { class: "chooser-list" },
          KIND_ORDER.map((kind) =>
            el("button", { class: `chooser-item k-${kind}`, "data-focus": `slot${position}:${kind}`, onclick: () => add(position, kind) },
              el("b", { text: kinds[kind].name }), el("span", { text: KIND_HELP[kind] })))),
      );
    }
    return el(
      "li",
      { class: `slot${last ? " last" : ""}` },
      el("button", {
        class: last ? "add-block" : "add-between",
        "data-focus": `slot${position}`,
        disabled: full,
        title: full ? `작업은 ${state.max_blocks}개까지 넣을 수 있습니다.` : "여기에 작업 넣기",
        "aria-label": `${position + 1}번째 자리에 작업 넣기`,
        onclick: () => {
          inserting = position;
          menuFor = null;
          render();
          list.querySelector(`[data-focus="slot${position}:I"]`)?.focus();
        },
      }, last ? "+ 작업 추가" : "+"),
    );
  }

  function card(block, index) {
    const key = keys[index];
    const isOpen = open === key;
    const missing = missingOf(index);
    const item = el(
      "li",
      { class: `task k-${block.kind}${isOpen ? " open" : ""}${missing.length ? " invalid" : ""}`, "data-key": key },
      // 위에서 아래로: 제목 줄(오른쪽에 기본 역할 지침 보기, 조정) / 값 줄 / (역할 지침) / (추가 프롬프트) / Input ← → Output
      el("div", { class: "task-top" },
        handleMenu(index, key, isOpen),
        el("span", { class: "title" },
          el("span", { class: "num", text: twoDigits(index + 1) }),
          el("h2", { class: "kind", text: kinds[block.kind].name }),
          el("span", { class: "letter", text: block.kind })),
        el("span", { class: "grow" }),
        block.kind === "T" ? null : roleButton(key),
        el("button", {
          type: "button",
          class: "adjust",
          "data-focus": `${key}:adjust`,
          title: isOpen ? "설정 닫기" : "설정 바꾸기",
          "aria-label": `${index + 1}번 작업 설정`,
          "aria-expanded": String(isOpen),
          "aria-controls": `${key}-settings`,
          onclick: () => (isOpen ? closeSettings(key) : openSettings(key)),
        }, adjustIcon())),
      values(block),
      block.kind !== "T" && roleShown.has(key) ? el("div", { class: "role-text", text: state.roles?.[block.kind] || "역할 지침을 읽지 못했습니다." }) : null,
      block.kind === "T" ? null : promptArea(block, key, isOpen),
      inputOutput(block, index),
      isOpen ? settings(block, index, key) : null,
    );
    // 손잡이를 잡고 끌 때만 카드가 끌린다(카드 안의 글을 고르고 쓸 수 있어야 한다).
    const handle = item.querySelector(".handle");
    item.draggable = false;
    handle.addEventListener("pointerdown", () => (item.draggable = true));
    handle.addEventListener("pointerup", () => (item.draggable = false));
    item.addEventListener("dragstart", (event) => {
      if (event.target !== item) return;
      dragFrom = index;
      menuFor = null;
      list.querySelector(".menu")?.remove();
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", key);
      item.classList.add("dragging");
    });
    item.addEventListener("dragend", () => {
      dragFrom = null;
      clearMarks();
      item.classList.remove("dragging");
      item.draggable = false;
    });
    return item;
  }

  /** 왼쪽 손잡이: 끌면 옮기고, 누르면 메뉴(설정, 위로, 아래로, 복제, 삭제)가 뜬다. */
  function handleMenu(index, key, isOpen) {
    const shown = menuFor === key;
    const entry = (text, run, disabled = false, danger = false) =>
      el("button", {
        type: "button",
        role: "menuitem",
        class: `menu-item${danger ? " danger" : ""}`,
        "data-focus": `${key}:menu:${text}`,
        disabled,
        onclick: () => {
          menuFor = null;
          run();
        },
      }, text);
    return el(
      "div",
      { class: "menu-wrap" },
      el("button", {
        type: "button",
        class: "handle",
        "data-focus": `${key}:handle`,
        title: "끌어서 옮기기 · 눌러서 메뉴",
        "aria-label": `${index + 1}번 작업 메뉴. Alt와 위아래 화살표로 옮깁니다.`,
        "aria-haspopup": "menu",
        "aria-expanded": String(shown),
        onclick: () => {
          // 메뉴 밖을 눌러 닫으면 다시 그리지 않으므로, 열려 있는지는 누를 때 다시 본다.
          const opening = menuFor !== key;
          menuFor = opening ? key : null;
          render();
          if (opening) focusLater(`${key}:menu:${isOpen ? "설정 닫기" : "설정 바꾸기"}`);
        },
        onkeydown: (event) => {
          if (!event.altKey || !["ArrowUp", "ArrowDown"].includes(event.key)) return;
          event.preventDefault();
          move(index, index + (event.key === "ArrowUp" ? -1 : 1));
          focusLater(`${key}:handle`);
        },
      }, gripIcon()),
      shown
        ? el("div", { class: "menu", role: "menu" },
          entry(isOpen ? "설정 닫기" : "설정 바꾸기", () => (isOpen ? closeSettings(key) : openSettings(key))),
          entry("위로 옮기기", () => { move(index, index - 1); focusLater(`${key}:handle`); }, index === 0),
          entry("아래로 옮기기", () => { move(index, index + 1); focusLater(`${key}:handle`); }, index === blocks.length - 1),
          entry("복제", () => duplicate(index), blocks.length >= state.max_blocks),
          entry("삭제", () => remove(index), false, true))
        : null,
    );
  }

  /** 값 줄: 이름표 + 굵은 값. 보기만 한다(바꾸는 곳은 오른쪽 위 조정 버튼). */
  function values(block) {
    const value = (label, text, extra = "") => el("div", { class: `value${extra}` }, el("span", { class: "label", text: label }), el("span", { class: "v", text }));
    const scopeLabel = `${kinds[block.kind].name} 범위`;
    if (block.kind === "T") return el("div", { class: "values" }, value(scopeLabel, rangeText(block.scope), " scope"));
    const model = models[block.model];
    return el("div", { class: "values" },
      value("모델", model ? shortName(model.name) : block.model),
      value("추론 강도", effortName(block.effort)),
      value("제공 요구사항", stagesText(block.spec), " spec"),
      value(scopeLabel, rangeText(block.scope), " scope"));
  }

  /** 추가 Input(앞 작업에서 받는 것) ↔ Output(이 작업이 만드는 것) */
  /** 그 작업이 받는 것(자료 표시 목록)과 만드는 것(자료 표시). 카드와 실행 전 요약도가 같이 쓴다. */
  function ioParts(block, index) {
    // 지금의 코드: 앞에서 가장 가까운 구현 작업이 만든 판(코드 v1, v2, …). 앞에 구현이 없으면 코드가 없다.
    let coder = -1;
    for (let at = index - 1; at >= 0 && coder < 0; at -= 1) if (blocks[at].kind === "I") coder = at;
    const inputs = coder >= 0 ? [fileTag("I", "코드", versionOf(coder))] : [];
    if (block.kind !== "T") {
      for (const name of block.inputs) {
        const from = producerOf(name, index);
        inputs.push(from >= 0
          ? fileTag(blocks[from].kind, INPUT_LABELS[name], VERSIONED[name] ? versionOf(from) : null)
          : fileTag(block.kind, `${INPUT_LABELS[name]} (만드는 작업이 앞에 없음)`, null, " missing"));
      }
    }
    // 만든 것은 작업마다 새 판이 된다: 같은 종류 중 몇 번째 작업인지를 v1, v2로 붙인다.
    return { inputs, output: fileTag(block.kind, OUTPUTS[block.kind], versionOf(index)) };
  }

  function inputOutput(block, index) {
    const { inputs, output } = ioParts(block, index);
    const input = inputs.length ? el("span", { class: "io-value files" }, inputs) : el("span", { class: "io-value none", text: "없음" });
    // 맨 아래 한 줄: Input은 왼쪽, Output은 오른쪽
    return el("div", { class: "io" },
      el("span", { class: "io-side" }, el("span", { class: "io-label", text: "Input" }), input),
      el("span", { class: "io-side" }, el("span", { class: "io-label", text: "Output" }), el("span", { class: "io-value" }, output)));
  }

  /** 기본 역할 지침 보기: 제목 줄 오른쪽(조정 버튼 왼쪽). 누르면 값 줄 아래에 역할 지침이 펼쳐진다. */
  function roleButton(key) {
    const shown = roleShown.has(key);
    return el("button", {
      type: "button",
      class: "link-button",
      "data-focus": `${key}:role`,
      "aria-expanded": String(shown),
      onclick: () => {
        if (shown) roleShown.delete(key);
        else roleShown.add(key);
        render();
      },
    }, shown ? "기본 역할 지침 접기" : "기본 역할 지침 보기");
  }

  /** 추가 프롬프트: 설정을 열었을 때와 글이 있을 때만 보인다. 비워 두고 닫으면 아예 숨긴다. */
  function promptArea(block, key, isOpen) {
    if (!isOpen && !block.prompt.trim()) return null;
    const area = el("textarea", {
      class: "prompt",
      rows: "3",
      spellcheck: "false",
      maxlength: "4000",
      placeholder: PROMPT_EXAMPLES[block.kind],
      "aria-label": "추가 프롬프트",
      "data-focus": `${key}:prompt`,
    });
    area.value = block.prompt;
    area.addEventListener("input", () => {
      // 글을 쓰는 동안에는 목록을 다시 그리지 않는다(한글 입력이 끊기지 않게).
      block.prompt = area.value;
      scheduleSave();
    });
    return el("div", { class: "prompt-box" },
      el("div", { class: "prompt-head" }, el("span", { class: "io-label" }, "추가 프롬프트", el("small", { text: "(선택)" }))),
      area);
  }

  // ------------------------------------------------------------ 펼친 설정: 수강생이 내리는 결정을 묻는다

  /** 버튼 묶음 하나. options: [값, 글, 막힘, 설명] */
  function choice(key, field, options, current, pick) {
    return el(
      "div",
      { class: "seg", role: "group" },
      options.map(([value, text, disabled, title]) =>
        el("button", {
          type: "button",
          class: value === current ? "on" : "",
          "aria-pressed": String(value === current),
          "data-focus": `${key}:${field}:${value}`,
          disabled,
          title,
          onclick: () => pick(value),
        }, text)),
    );
  }

  const question = (text, ...control) => el("div", { class: "question" }, el("div", { class: "q" }, text), ...control);

  function settings(block, index, key) {
    const questions = [
      question("무슨 일을 맡길까요?",
        choice(key, "kind", KIND_ORDER.map((kind) => [kind, kinds[kind].name]), block.kind, (kind) => changeKind(index, kind)),
        el("p", { class: "hint", text: KIND_HELP[block.kind] })),
    ];
    if (block.kind === "T") {
      questions.push(scopeQuestion(block, index, key));
    } else {
      questions.push(
        question(["어떤 모델에게 맡길까요?", el("small", { text: "요금은 1M token당" })],
          el("div", { class: "models" }, state.models.map((model) =>
            el("button", {
              type: "button",
              class: `model${model.id === block.model ? " on" : ""}`,
              "aria-pressed": String(model.id === block.model),
              "data-focus": `${key}:model:${model.id}`,
              onclick: () => update(index, { model: model.id, effort: model.efforts.includes(block.effort) ? block.effort : state.defaults.effort }),
            }, el("b", { text: model.name }), el("small", { text: `입력 $${model.price.input} · 출력 $${model.price.output}` }))))),
        question("추론 강도는 얼마나 줄까요?",
          choice(key, "effort", models[block.model].efforts.map((effort) => [effort, effortName(effort)]), block.effort, (effort) => update(index, { effort }))),
        specQuestion(block, index, key),
        scopeQuestion(block, index, key),
        question("앞 작업에서 무엇을 넘길까요?",
          el("div", { class: "inputs" }, state.inputs[block.kind].map((name) => inputChoice(block, index, key, name)))),
      );
    }
    return el(
      "section",
      { class: "settings", id: `${key}-settings`, "aria-label": `${index + 1}번 작업 설정` },
      el("div", { class: "settings-head" },
        el("b", { text: `${twoDigits(index + 1)} ${kinds[block.kind].name} 설정` }),
        el("button", { type: "button", class: "text-button", "data-focus": `${key}:close`, onclick: () => closeSettings(key) }, "닫기")),
      ...questions,
    );
  }

  /**
   * 제공할 요구사항: 두 손잡이 슬라이더로 a단계~b단계를 고른다. 한 단계만 제공하려면 두 손잡이를 겹친다.
   * 끄는 동안에는 이 슬라이더와 카드 값만 고치고, 놓으면 저장하고 다시 그린다(맡길 범위가 넘치면 그 안으로 줄인다).
   */
  function specQuestion(block, index, key) {
    let low = Math.min(...block.spec);
    let high = Math.max(...block.spec);
    const readout = el("b", { class: "readout" });
    const thumb = (which, label) =>
      el("span", { class: "thumb", role: "slider", tabindex: "0", "aria-label": label, "aria-valuemin": "1", "aria-valuemax": String(total), "data-focus": `${key}:spec-${which}` });
    const thumbs = { low: thumb("low", "제공할 요구사항의 시작 단계"), high: thumb("high", "제공할 요구사항의 끝 단계") };
    const ticks = steps.map((step) => el("span", { text: `${step}단계` }));
    const rail = el("div", { class: "rail" }, thumbs.low, thumbs.high);
    const slider = el("div", { class: "range2" }, rail, el("div", { class: "ticks", "aria-hidden": "true" }, ticks));
    const paint = () => {
      slider.style.setProperty("--low", share(low));
      slider.style.setProperty("--high", share(high));
      for (const [which, value] of [["low", low], ["high", high]]) {
        thumbs[which].style.setProperty("--at", share(value));
        thumbs[which].setAttribute("aria-valuenow", String(value));
        thumbs[which].setAttribute("aria-valuetext", `${value}단계`);
      }
      ticks.forEach((tick, at) => {
        tick.style.setProperty("--at", share(at + 1));
        tick.className = at + 1 >= low && at + 1 <= high ? "in" : "";
      });
      readout.textContent = stagesText(span(low, high));
      const shown = list.querySelector(`[data-key="${key}"] .value.spec .v`);
      if (shown) shown.textContent = stagesText(span(low, high));
    };
    const set = (which, value) => {
      const clamped = Math.min(total, Math.max(1, value));
      if (which === "low") low = Math.min(clamped, high);
      else high = Math.max(clamped, low);
      paint();
    };
    const commit = () => update(index, { spec: span(low, high), scope: Math.min(block.scope, high) });
    // 누른 자리에서 가까운 손잡이를 옮긴다. 두 손잡이가 겹쳐 있으면 처음 움직이는 쪽(왼쪽/오른쪽)으로 고른다.
    const valueAt = (event) => {
      const box = rail.getBoundingClientRect();
      const size = thumbs.low.offsetWidth || 20;
      const ratio = Math.min(1, Math.max(0, (event.clientX - box.left - size / 2) / (box.width - size)));
      return Math.round(ratio * (total - 1)) + 1;
    };
    let dragging = null;
    rail.addEventListener("pointerdown", (event) => {
      event.preventDefault();
      const value = valueAt(event);
      dragging = value < low ? "low" : value > high ? "high" : low === high ? null : value - low <= high - value ? "low" : "high";
      rail.setPointerCapture(event.pointerId);
      if (dragging) set(dragging, value);
      thumbs[dragging || "high"].focus({ preventScroll: true });
    });
    rail.addEventListener("pointermove", (event) => {
      if (!rail.hasPointerCapture(event.pointerId)) return;
      const value = valueAt(event);
      if (!dragging) dragging = value < low ? "low" : value > high ? "high" : null;
      if (dragging) set(dragging, value);
    });
    rail.addEventListener("pointerup", (event) => {
      if (!rail.hasPointerCapture(event.pointerId)) return;
      rail.releasePointerCapture(event.pointerId);
      const moved = thumbs[dragging || "high"].dataset.focus;
      dragging = null;
      commit();
      focusLater(moved);
    });
    for (const which of ["low", "high"]) {
      thumbs[which].addEventListener("keydown", (event) => {
        const current = which === "low" ? low : high;
        const next = { ArrowLeft: current - 1, ArrowDown: current - 1, ArrowRight: current + 1, ArrowUp: current + 1, Home: 1, End: total }[event.key];
        if (next === undefined) return;
        event.preventDefault();
        set(which, next);
        commit();
      });
    }
    paint();
    return el("div", { class: "question" }, el("div", { class: "q scope-q" }, "어떤 요구사항을 제공할까요?", readout), slider);
  }

  // 작업 종류마다 범위를 묻는 말
  const SCOPE_QUESTIONS = { P: "몇 단계까지 계획할까요?", I: "몇 단계까지 구현할까요?", R: "몇 단계까지 리뷰할까요?", T: "몇 단계까지 테스트할까요?" };

  /** 맡길 범위: 1단계부터 몇 단계까지를 슬라이더로 고른다. 제공한 가장 높은 단계를 넘지 못한다(테스트는 제한 없음). */
  function scopeQuestion(block, index, key) {
    const limit = block.kind === "T" ? total : highest(block.spec);
    const readout = el("b", { class: "readout", text: rangeText(block.scope) });
    const input = el("input", {
      type: "range",
      class: "scope-range",
      min: "1",
      max: String(total),
      step: "1",
      "data-focus": `${key}:scope`,
      "aria-label": SCOPE_QUESTIONS[block.kind],
    });
    input.value = String(block.scope);
    const ticks = steps.map((step) => el("span", { text: `${step}단계` }));
    const slider = el("div", { class: "scope-slider" }, input, el("div", { class: "ticks", "aria-hidden": "true" }, ticks));
    // 리뷰·테스트: 고른 범위가 앞의 구현 작업이 맡은 범위(가장 넓은 것)를 넘을 때만 알려 준다.
    let built = null;
    let implemented = total;
    if (block.kind === "R" || block.kind === "T") {
      const scopes = blocks.slice(0, index).filter((other) => other.kind === "I").map((other) => other.scope);
      implemented = scopes.length ? Math.max(...scopes) : 0;
      built = el("small", { class: "built", text: implemented ? `앞에서 ${implemented}단계까지 구현한 것으로 보여요` : "앞에 구현 작업이 없어요" });
    }
    const paint = () => {
      if (built) built.hidden = block.scope <= implemented;
      const share = (number) => (number - 1) / (total - 1);
      slider.style.setProperty("--fill", share(block.scope));
      slider.style.setProperty("--limit", share(limit));
      ticks.forEach((tick, at) => {
        tick.style.setProperty("--at", share(at + 1));
        tick.className = at + 1 > limit ? "off" : at + 1 <= block.scope ? "in" : "";
      });
      readout.textContent = rangeText(block.scope);
      input.setAttribute("aria-valuetext", rangeText(block.scope));
    };
    // 끄는 동안에는 다시 그리지 않고(슬라이더가 끊기지 않게) 이 슬라이더와 카드의 범위 값만 고친다. 놓으면 저장하고 다시 그린다.
    input.addEventListener("input", () => {
      block.scope = Math.min(Number(input.value), limit);
      input.value = String(block.scope);
      paint();
      const shown = list.querySelector(`[data-key="${key}"] .value.scope .v`);
      if (shown) shown.textContent = rangeText(block.scope);
    });
    input.addEventListener("change", () => changed());
    paint();
    return el("div", { class: "question" },
      el("div", { class: "q scope-q" }, el("span", {}, SCOPE_QUESTIONS[block.kind], built), readout),
      slider);
  }

  function inputChoice(block, index, key, name) {
    const checked = block.inputs.includes(name);
    const from = producerOf(name, index);
    const producer = kinds[state.producers[name]].name;
    const text = from >= 0 ? givenName(name, from) : INPUT_LABELS[name];
    const note = from >= 0 ? (name === "test" ? "통과한 개수와 틀린 테스트 이름" : "") : `앞에 ${producer} 작업을 넣으면 넘길 수 있습니다.`;
    return el(
      "label",
      { class: `input${from >= 0 ? "" : " off"}${checked && from < 0 ? " bad" : ""}` },
      el("input", {
        type: "checkbox",
        checked,
        disabled: from < 0 && !checked, // 이미 고른 것은 풀 수 있게 둔다
        "data-focus": `${key}:input:${name}`,
        onchange: (event) => {
          const inputs = event.target.checked ? [...block.inputs, name] : block.inputs.filter((item) => item !== name);
          update(index, { inputs: state.inputs[block.kind].filter((item) => inputs.includes(item)) });
        },
      }),
      el("span", { class: "name", text }),
      note ? el("small", { text: note }) : null,
    );
  }

  // ------------------------------------------------------------ 메뉴 닫기

  // 메뉴 밖을 누르면 닫는다. 다시 그리지 않고 메뉴만 떼어 내서, 누른 곳의 동작이 그대로 일어나게 한다.
  document.addEventListener("pointerdown", (event) => {
    if (!menuFor || event.target.closest?.(".menu-wrap")) return;
    menuFor = null;
    list.querySelector(".menu")?.remove();
    list.querySelectorAll('.handle[aria-expanded="true"]').forEach((button) => button.setAttribute("aria-expanded", "false"));
  });
  // Esc: 메뉴가 떠 있으면 메뉴를, 아니면 설정을 닫는다.
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (menuFor) {
      const key = menuFor;
      menuFor = null;
      render();
      focusLater(`${key}:handle`);
    } else if (open && keys.includes(open)) closeSettings(open);
  });

  // ------------------------------------------------------------ 끌어서 옮기기

  function clearMarks() {
    list.querySelectorAll(".drop-before, .drop-after").forEach((node) => node.classList.remove("drop-before", "drop-after"));
  }

  /** 끌고 있는 위치에서 놓을 자리(0 ~ 작업 수)와 그 표시. */
  function dropTarget(event) {
    const items = [...list.querySelectorAll("li.task")];
    for (const [index, item] of items.entries()) {
      const box = item.getBoundingClientRect();
      if (event.clientY < box.top + box.height / 2) return { position: index, item, where: "drop-before" };
    }
    return items.length ? { position: items.length, item: items.at(-1), where: "drop-after" } : null;
  }

  list.addEventListener("dragover", (event) => {
    if (dragFrom === null) return;
    event.preventDefault();
    clearMarks();
    const target = dropTarget(event);
    // 제자리에 놓는 경우에는 선을 그리지 않는다.
    if (target && target.position !== dragFrom && target.position !== dragFrom + 1) target.item.classList.add(target.where);
  });
  list.addEventListener("drop", (event) => {
    if (dragFrom === null) return;
    event.preventDefault();
    const target = dropTarget(event);
    clearMarks();
    if (!target) return;
    const from = dragFrom;
    dragFrom = null;
    move(from, target.position > from ? target.position - 1 : target.position);
  });

  // ------------------------------------------------------------ 알림, 저장, 아래 줄

  function say(text) {
    announce.textContent = "";
    requestAnimationFrame(() => (announce.textContent = text));
  }

  function focusLater(focusKey) {
    requestAnimationFrame(() => list.querySelector(`[data-focus="${CSS.escape(focusKey)}"]`)?.focus());
  }

  function showToast(text) {
    clearTimeout(toastTimer);
    toast.replaceChildren(el("span", { text }), el("button", { class: "link", onclick: undoRemove }, "되돌리기"));
    toast.hidden = false;
    toastTimer = setTimeout(hideToast, TOAST_MS);
  }

  function hideToast() {
    toast.hidden = true;
    removed = null;
  }

  function scheduleSave() {
    clearTimeout(saveTimer);
    if (sample) {
      saveText = SAMPLE_NOTE;
      renderMeta();
      return;
    }
    saveText = "저장 중…";
    renderMeta();
    saveTimer = setTimeout(save, SAVE_WAIT);
  }

  async function save() {
    try {
      const result = await api("/api/pipeline", { method: "PUT", body: { blocks } });
      serverCheck = { ok: result.ok, error: result.error };
      saveText = "저장됨";
    } catch (error) {
      saveText = `저장 실패: ${error.message}`;
    }
    renderMeta();
  }

  function renderMeta() {
    const bad = blocks.filter((_, index) => missingOf(index).length).length;
    runButton.disabled = !blocks.length || bad > 0 || !serverCheck.ok;
    runButton.title = runButton.disabled ? "고쳐야 할 작업이 있으면 실행할 수 없습니다." : "";
    const node = [document.createTextNode(`작업 ${blocks.length}개`)];
    if (bad) node.push(el("b", { class: "bad", text: ` · 고쳐야 할 작업 ${bad}개` }));
    // 작업이 하나도 없는 처음 화면에서는 "맞지 않는 구성"이라고 알리지 않는다(아직 아무것도 놓지 않았을 뿐이다).
    else if (!serverCheck.ok && blocks.length) node.push(el("b", { class: "bad", text: ` · ${serverCheck.error}` }));
    if (saveText) node.push(document.createTextNode(` · ${saveText}`));
    meta.replaceChildren(...node);
  }

  async function load(data) {
    blocks = data.blocks.map((block) => structuredClone(block));
    // 예전에 저장한 구성은 명세를 정수 N(1~N단계)으로 적었다. 러너도 그렇게 읽는다.
    for (const block of blocks) if (Number.isInteger(block.spec)) block.spec = upTo(block.spec);
    // 띄엄띄엄 고른 요구사항(예전 화면)은 가장 낮은 단계~가장 높은 단계로 읽는다(슬라이더는 이어진 범위만 고른다).
    for (const block of blocks) if (Array.isArray(block.spec) && block.spec.length) block.spec = span(Math.min(...block.spec), Math.max(...block.spec));
    keys = blocks.map(newKey);
    open = null;
    menuFor = null;
    roleShown.clear();
    inserting = null;
    serverCheck = { ok: data.ok, error: data.error };
    saveText = data.saved ? "저장됨" : "";
    render();
  }

  // ------------------------------------------------------------ 실행 전 확인: 구성 요약도

  const runButton = $("#design-run");
  const dialog = el("dialog", { class: "summary-dialog", "aria-labelledby": "summary-title" });
  document.body.append(dialog);
  // 창 바깥(어두운 바탕)을 누르면 닫는다.
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  runButton.addEventListener("click", () => {
    dialog.replaceChildren(summaryView());
    dialog.showModal();
  });

  /**
   * 한 장 요약도: 작업마다 한 줄. 단계마다 막대 두 줄로 나눠 보인다(참고 시안의 생각만 가져옴).
   *   위 줄 = 제공한 요구사항, 아래 줄 = 맡긴 범위(테스트는 테스트 범위). 맨 아래는 최종 채점.
   */
  function summaryView() {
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
    const rows = blocks.map((block, index) => {
      const model = models[block.model];
      const test = block.kind === "T";
      return el("div", { class: `sum-row k-${block.kind}` },
        el("span", { class: "sum-info" },
          el("span", { class: "sum-name" },
            el("span", { class: "sum-num", text: twoDigits(index + 1) }),
            el("span", { class: "sum-letter", text: block.kind }),
            el("b", { text: kinds[block.kind].name }),
            test ? null : el("span", { class: "sum-model", text: `${model ? shortName(model.name) : block.model} · ${effortName(block.effort)}` }))),
        ...lanes((step) => !test && block.spec.includes(step), (step) => step <= block.scope));
    });
    const final = el("div", { class: "sum-row sum-final" },
      el("span", { class: "sum-info" },
        el("span", { class: "sum-name" }, el("b", { text: "최종 채점" }))),
      ...lanes(() => false, () => true));
    const key = (cls, text) => el("span", { class: "sum-key" }, el("i", { class: `lane ${cls} on` }), text);
    return el("div", { class: "summary" },
      el("div", { class: "sum-top" },
        el("h2", { id: "summary-title", text: "이 구성으로 실행할까요?" }),
        el("p", { text: `작업 ${blocks.length}개가 위에서부터 차례로 실행되고, 마지막에 ${rangeText(total)} 요구사항 전체를 채점합니다.` }),
        el("p", { class: "sum-counts" }, el("span", { text: kindsLine }), modelsLine ? el("span", { text: modelsLine }) : null)),
      el("div", { class: "sum-legend" }, key("spec", "위 줄: 제공한 요구사항"),
        el("span", { class: "sum-key" }, el("span", { class: "sum-swatches" }, KIND_ORDER.map((kind) => el("i", { class: `lane work on k-${kind}` }))), "아래 줄: 작업 범위")),
      el("div", { class: "sum-table" }, head, ...rows, final),
      el("div", { class: "sum-actions" },
        el("button", { type: "button", class: "ghost", onclick: () => dialog.close() }, "돌아가서 고치기"),
        el("button", {
          type: "button",
          class: "primary",
          disabled: Boolean(sample),
          title: sample ? "튜토리얼에서는 실행하지 않습니다. 작업 설계 화면에서 실행합니다." : "",
          onclick: async (event) => {
            event.target.disabled = true;
            event.target.textContent = "준비 중…";
            try {
              await onRun(structuredClone(blocks));
              dialog.close();
            } catch (error) {
              alert(error.message);
              event.target.disabled = false;
              event.target.textContent = "실행";
            }
          },
        }, "실행")));
  }

  $("#design-reset").addEventListener("click", async () => {
    if (sample) {
      hideToast();
      await showSample(sample);
      say("처음 상태로 되돌렸습니다.");
      return;
    }
    if (!confirm("지금까지 짠 구성을 버리고 처음 구성으로 되돌릴까요?")) return;
    hideToast();
    await load(await api("/api/pipeline/reset", { method: "POST", body: {} }));
    say("처음 구성으로 되돌렸습니다.");
  });

  /** 튜토리얼: 주어진 구성을 띄운다(빈 구성도 된다). 여기서 바꾼 것은 저장하지 않는다. */
  async function showSample(blocks) {
    sample = blocks;
    clearTimeout(saveTimer);
    await load({ blocks, ok: true, error: "", saved: false });
    saveText = SAMPLE_NOTE;
    renderMeta();
  }

  return {
    /** 내 작업 구성을 보여 준다. 예시 구성을 보고 왔으면 서버에서 다시 읽는다. */
    async show() {
      if (!loaded || sample) {
        sample = null;
        await load(await api("/api/pipeline"));
        loaded = true;
      }
    },
    showSample,
    /** 데모가 쓴다: 목록에서 고른 구성을 통째로 놓고 저장한다(데모 서버는 방문자의 메모리에만 둔다). */
    async replace(next) {
      sample = null;
      loaded = true;
      clearTimeout(saveTimer);
      hideToast();
      await load({ blocks: next, ok: true, error: "", saved: false });
      await save();
    },
    /** 튜토리얼이 쓴다: index번째 작업의 세부 설정을 펼친다. 열린 메뉴와 작업 고르기 칸은 닫는다. */
    showSettings(index) {
      const next = keys[index] ?? null;
      if (open === next && menuFor === null && inserting === null) return;
      open = next;
      menuFor = null;
      inserting = null;
      render();
    },
    /** 튜토리얼이 쓴다: position번째 자리(없으면 맨 아래 "+ 작업 추가")의 작업 고르기 칸을 연다. 펼쳐진 설정과 메뉴는 닫는다. */
    showChooser(position = blocks.length) {
      if (inserting === position && open === null && menuFor === null) return;
      inserting = position;
      open = null;
      menuFor = null;
      render();
    },
    /** 튜토리얼이 쓴다: 펼쳐진 세부 설정, 손잡이 메뉴, 작업 고르기 칸을 닫는다. */
    closePanels() {
      if (open === null && menuFor === null && inserting === null) return;
      open = null;
      menuFor = null;
      inserting = null;
      render();
    },
  };
}
