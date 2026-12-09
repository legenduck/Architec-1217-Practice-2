// 튜토리얼: 실제 화면 위에서 한 군데씩 짚어 가며 설명한다.
// 화면 전체를 어둡게 하고 설명할 곳만 밝게 남긴 뒤, 그 옆에 말풍선(제목, 설명, 1 / N, 이전·다음, 닫기)을 띄운다.
// 사용자가 준 참고(2026-12-09): 실제 화면 위에 덧씌우는 안내, 대상만 밝히기, 꼬리 달린 말풍선, 몇 번째인지 표시,
// 다시 볼 수 있는 버튼. 그 가운데 방식만 가져오고 모양은 이 사이트의 것을 쓴다.
//
// 단계 하나: { target?: 선택자, title, text?, width?, actions?, press?, glow?, before?: () => void(그 단계 전에 화면을 맞추는 일) }
// target이 여러 요소에 맞으면(선택자를 쉼표로 이으면) 그것들을 한데 묶어 밝힌다.
// target이 없는 단계는 화면 전체를 어둡게 하고 팝업을 가운데에 띄운다(튜토리얼 소개처럼 화면을 짚지 않는 말).
// text는 글 하나이거나, 위에서부터 놓을 덩어리의 목록이다(글 = 문단, 글의 목록 = 항목 목록, 함수 = 그것이 만드는 그림).
// 문단 안의 **…**는 굵게 쓴다. width는 팝업의 너비(px)다: 글과 그림이 많은 단계는 넓힌다(사용자 지시: 너비는 고정이 아니다).
// actions: [{ text, primary?, run? }]를 주면 아래 줄(1 / N, 이전, 다음) 대신 그 버튼들을 둔다
// (run이 없는 버튼은 다음 단계로 넘어간다).
// target이 있는데 화면에 없으면 그 단계는 건너뛴다. 안내하는 동안 뒤의 화면은 누를 수 없다.
// press가 있는 단계는 수강생이 직접 눌러야 넘어간다(사용자 결정 2026-12-09). "다음" 버튼은 두지 않는다.
// press: true면 밝힌 곳 전체를, 선택자면 밝힌 곳 안의 그것만 누를 수 있다. 선택자의 목록이면 그것들을 모두(순서 없이) 눌러야
// 넘어간다. 아직 누르지 않은 곳만 뚫어 두고, 그 둘레에 바깥으로 퍼지는 파란 테두리를 두른다. 누를 요소에는 tour-press
// 클래스를 붙여, 작은 버튼은 화면 쪽 스타일에서 더 눈에 띄게 할 수 있다.
// look: 선택자의 목록. 누르는 곳은 아니지만 눈여겨볼 곳에 움직이지 않는 회색 테두리를 두른다.
// lead: { target, flash, then, ms? } 그 단계의 앞머리. 먼저 target을 밝히고 flash(선택자)에 물결 테두리를 잠깐 비춘 뒤,
//   then()을 불러 화면을 바꾸고(예: 고르는 칸 열기) 그 단계의 원래 target과 press로 넘어간다. 앞머리 동안에는 누를 수 없고,
//   말풍선도 띄우지 않는다(사용자 지시: 넘어가는 사이에는 말풍선을 넣지 않는다). 화면이 바뀐 뒤에 말풍선이 뜬다.
//   "여기를 누르면 이것이 열린다"를 직접 누르게 하지 않고 보여 줄 때 쓴다(사용자 지시 2026-12-09).
// corner: "bottom-left"면, 대상이 창을 거의 다 채워 말풍선을 옆에 둘 수 없을 때 대상의 왼쪽 아래 안쪽에 둔다(기본은 오른쪽 위).
// glow: true면 "다음" 버튼에 같은 물결을 둘러, 읽고 나서 누를 곳임을 알린다(누를 것이 없는 소개 단계에 쓴다).

import { el, rich } from "./util.js";

const PAD = 6; // 밝힌 곳의 여백
const GAP = 14; // 밝힌 곳과 말풍선 사이
const EDGE = 8; // 창 가장자리와의 최소 거리
const SVG = "http://www.w3.org/2000/svg";

function closeIcon() {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(SVG, "path");
  path.setAttribute("d", "M3.5 3.5l9 9M12.5 3.5l-9 9");
  svg.append(path);
  return svg;
}

const clamp = (value, low, high) => Math.min(Math.max(value, low), Math.max(low, high));

export function createTour({ onEnd, onFinish } = {}) {
  let steps = [];
  let at = -1;
  let layer = null;
  let block = null;
  let spot = null;
  let rings = null; // 누를 곳마다 두르는 테두리들이 들어가는 칸
  let pop = null;
  let frame = 0;
  let marked = []; // 지금 "누를 곳"으로 표시해 둔 요소들
  let pressedOnce = new Set(); // 이 단계에서 이미 누른 곳(선택자)
  let leading = false; // 지금 단계의 앞머리(lead)를 보여 주는 중인지
  let leadTimer = 0;

  const active = () => layer !== null;

  /** 누를 요소들에 표시(tour-press)를 붙인다. 앞에 붙였던 것은 뗀다. */
  function mark(nodes) {
    for (const node of marked) if (!nodes.includes(node)) node.classList.remove("tour-press");
    marked = nodes;
    for (const node of nodes) node.classList.add("tour-press");
  }

  function build() {
    spot = el("div", { class: "tour-spot" });
    pop = el("div", { class: "tour-pop" });
    block = el("div", { class: "tour-block" });
    rings = el("div", { class: "tour-rings" });
    layer = el("div", { class: "tour", role: "dialog", "aria-modal": "true", "aria-labelledby": "tour-title", "aria-describedby": "tour-text" },
      block, spot, rings, pop);
    document.body.append(layer);
    document.addEventListener("click", onPress, true);
    window.addEventListener("resize", schedule);
    window.addEventListener("scroll", schedule, true);
    document.addEventListener("keydown", onKey, true);
  }

  function stop() {
    if (!active()) return;
    cancelAnimationFrame(frame);
    window.removeEventListener("resize", schedule);
    window.removeEventListener("scroll", schedule, true);
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("click", onPress, true);
    clearTimeout(leadTimer);
    mark([]);
    layer.remove();
    layer = block = spot = rings = pop = null;
    at = -1;
    onEnd?.();
  }

  /** 직접 누르는 단계에서 눌러야 하는 곳의 선택자들. 그런 단계가 아니면 빈 목록. */
  const pressOf = (step) => (step?.press ? [step.press === true ? step.target : step.press].flat() : []);

  /**
   * 직접 누르는 단계에서 누를 곳을 눌렀다. 화면이 그 누름을 처리한 뒤에, 다 눌렀으면 다음 단계로 가고
   * 남았으면 남은 곳으로 테두리를 옮긴다.
   */
  function onPress(event) {
    if (leading) return;
    const selectors = pressOf(steps[at]);
    const hit = selectors.find((selector) => !pressedOnce.has(selector) && event.target.closest?.(selector));
    if (!hit) return;
    pressedOnce.add(hit);
    const done = selectors.every((selector) => pressedOnce.has(selector));
    setTimeout(() => active() && (done ? go(1) : place()), 0);
  }

  function onKey(event) {
    if (event.key === "Escape") stop();
    else if (event.key === "ArrowRight") {
      if (!steps[at]?.press) go(1); // 직접 누르는 단계는 화살표로 넘기지 않는다
    }
    else if (event.key === "ArrowLeft") go(-1);
    else if (event.key === "Tab") {
      // 말풍선 안의 버튼들 사이에서만 돈다.
      const buttons = [...pop.querySelectorAll("button:not([disabled])")];
      const index = buttons.indexOf(document.activeElement);
      buttons[(index + (event.shiftKey ? -1 : 1) + buttons.length) % buttons.length]?.focus();
    } else return;
    event.preventDefault();
    event.stopPropagation();
  }

  /** direction 쪽으로 다음 단계를 찾아 보여 준다. 대상이 없는 단계는 건너뛴다. 끝을 넘어가면 마친다. */
  function go(direction) {
    let next = at + direction;
    while (next >= 0 && next < steps.length) {
      steps[next].before?.();
      const shown = steps[next].lead?.target || steps[next].target; // 그 단계가 처음에 짚는 곳
      if (!shown || document.querySelector(shown)) break;
      next += direction;
    }
    if (next < 0) return;
    if (next >= steps.length) {
      // 마지막 단계의 버튼을 눌렀다: 닫고(onEnd), 끝까지 봤음을 알린다(onFinish).
      stop();
      onFinish?.();
      return;
    }
    at = next;
    draw();
  }

  function draw() {
    const step = steps[at];
    pressedOnce = new Set();
    clearTimeout(leadTimer);
    leading = Boolean(step.lead);
    let first;
    let foot;
    if (step.actions) {
      // 그 단계가 정한 버튼들. 강조한 버튼(없으면 마지막 버튼)에 먼저 초점을 둔다.
      const buttons = step.actions.map((action) =>
        el("button", { type: "button", class: action.primary ? "primary" : "ghost", onclick: () => (action.run ? action.run() : go(1)) }, action.text));
      first = buttons[step.actions.findIndex((action) => action.primary)] || buttons.at(-1);
      foot = el("div", { class: "tour-foot own" }, buttons);
    } else {
      const back = el("button", { type: "button", class: "ghost", disabled: at === 0, onclick: () => go(-1) }, "이전");
      first = step.press ? back : el("button", { type: "button", class: `primary${step.glow ? " glow" : ""}`, onclick: () => go(1) }, "다음");
      foot = el("div", { class: "tour-foot" }, el("span", { class: "tour-count", text: `${at + 1} / ${steps.length}` }), back, step.press ? null : first);
    }

    pop.replaceChildren(
      el("span", { class: "tour-tail" }),
      el("button", { type: "button", class: "tour-close", title: "닫기", "aria-label": "튜토리얼 닫기", onclick: stop }, closeIcon()),
      el("h2", { id: "tour-title", text: step.title }),
      el("div", { id: "tour-text" }, [step.text || ""].flat(1).map((block) => {
        if (typeof block === "function") return el("div", { class: "tour-fig" }, block());
        if (Array.isArray(block)) return el("ul", { class: "tour-list" }, block.map((item) => el("li", { text: item })));
        return el("p", {}, rich(block));
      })),
      foot);
    pop.style.width = step.width ? `${step.width}px` : "";
    // 대상이 창보다 길면(작업이 많은 목록) 맨 위부터 보이게 하고, 아니면 가운데로 가져온다.
    reveal();
    place();
    schedule(); // 화면이 바뀌는 중(설정 열림 등)일 수 있어 한 번 더 맞춘다
    first.focus({ preventScroll: true });
    if (leading) {
      // 앞머리: 잠깐 비춘 뒤 화면을 바꾸고, 그 단계의 원래 대상으로 넘어간다.
      leadTimer = setTimeout(() => {
        if (!active() || steps[at] !== step) return;
        step.lead.then();
        leading = false;
        reveal();
        place();
        first.focus({ preventScroll: true });
      }, step.lead.ms || 750);
    }
  }

  /** 지금 짚는 곳이 보이게 한다. 창보다 길면(작업이 많은 목록) 맨 위부터 보이게 하고, 아니면 가운데로 가져온다. */
  function reveal() {
    const selector = viewOf(steps[at]).target;
    const target = selector ? document.querySelector(selector) : null;
    target?.scrollIntoView({ block: target.getBoundingClientRect().height > window.innerHeight * 0.7 ? "start" : "center", inline: "nearest" });
  }

  /** 그 단계가 지금 보여 줄 것: 앞머리 중이면 앞머리의 대상과 비출 곳, 아니면 원래 대상과 누를 곳. */
  const viewOf = (step) =>
    (leading && step.lead
      ? { target: step.lead.target, press: [], look: [], flash: [step.lead.flash] }
      : { target: step.target, press: pressOf(step), look: step.look || [], flash: [] });

  function schedule() {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => active() && place());
  }

  /** 밝힐 곳과 말풍선의 자리를 정한다. 말풍선은 오른쪽 → 왼쪽 → 아래 → 위 순서로 들어가는 곳에 놓는다. */
  function place() {
    const step = steps[at];
    if (!step) return;
    const width = window.innerWidth;
    const height = window.innerHeight;
    const view = viewOf(step);
    pop.classList.toggle("wide", !view.target); // 화면을 짚지 않는 단계는 가운데 뜨는 넓은 팝업이다
    if (!view.target) {
      // 짚을 곳이 없는 단계: 밝힌 곳 없이 전체를 어둡게 하고 팝업을 가운데보다 조금 위에 둔다.
      Object.assign(spot.style, { left: `${width / 2}px`, top: `${height / 2}px`, width: "0px", height: "0px" });
      block.style.clipPath = "";
      rings.replaceChildren();
      mark([]);
      pop.hidden = false;
      pop.dataset.side = "over";
      Object.assign(pop.style, { left: `${(width - pop.offsetWidth) / 2}px`, top: `${Math.max(EDGE, (height - pop.offsetHeight) * 0.4)}px` });
      return;
    }
    const targets = [...document.querySelectorAll(view.target)];
    const target = targets[0];
    if (!target) return;
    // 대상이 여럿이면 모두를 감싸는 네모를 밝힌다.
    const rects = targets.map((node) => node.getBoundingClientRect());
    const rect = { left: Math.min(...rects.map((r) => r.left)), top: Math.min(...rects.map((r) => r.top)), right: Math.max(...rects.map((r) => r.right)), bottom: Math.max(...rects.map((r) => r.bottom)) };
    // 대상이 보이는 영역보다 크면 보이는 부분만 밝힌다. 스크롤되는 칸 안에 있으면 그 칸 밖(머리, 아래 줄)은 밝히지 않는다.
    const box = target.closest(".scroll")?.getBoundingClientRect() || { left: 0, top: 0, right: width, bottom: height };
    const left = clamp(rect.left - PAD, Math.max(EDGE, box.left), Math.min(width - EDGE, box.right));
    const top = clamp(rect.top - PAD, Math.max(EDGE, box.top), Math.min(height - EDGE, box.bottom));
    const right = clamp(rect.right + PAD, Math.max(EDGE, box.left), Math.min(width - EDGE, box.right));
    const bottom = clamp(rect.bottom + PAD, Math.max(EDGE, box.top), Math.min(height - EDGE, box.bottom));
    Object.assign(spot.style, { left: `${left}px`, top: `${top}px`, width: `${right - left}px`, height: `${bottom - top}px` });
    // 직접 누르는 단계: 화면을 막는 막에서 누를 곳만 뚫고, 그 둘레에 테두리를 두른다.
    // 아직 누르지 않은 곳들.
    const waiting = view.press.filter((selector) => !pressedOnce.has(selector)).map((selector) => document.querySelector(selector)).filter(Boolean);
    const flashed = view.flash.map((selector) => document.querySelector(selector)).filter(Boolean); // 앞머리에서 비추는 곳(누르지는 못한다)
    mark([...waiting, ...flashed]); // 표시를 먼저 붙인다(표시가 크기를 바꿀 수 있어, 그 뒤에 자리를 잰다)
    const holes = waiting.map((node) => (step.press === true ? { left, top, right, bottom } : node.getBoundingClientRect()));
    rings.replaceChildren(...holes.map((hole, index) =>
      el("div", {
        class: "tour-ring",
        style: {
          left: `${hole.left}px`, top: `${hole.top}px`, width: `${hole.right - hole.left}px`, height: `${hole.bottom - hole.top}px`,
          borderRadius: step.press === true ? "" : getComputedStyle(waiting[index]).borderRadius, // 동그란 버튼에는 동그란 테두리
        },
      })));
    // 앞머리에서 비추는 곳(파란 물결)과 눈여겨볼 곳(회색): 누르는 곳이 아니므로 뚫지 않고 테두리만 두른다.
    for (const [node, cls] of [...flashed.map((node) => [node, "tour-ring"]), ...view.look.map((selector) => [document.querySelector(selector), "tour-ring look"])]) {
      if (!node) continue;
      const box = node.getBoundingClientRect();
      rings.append(el("div", { class: cls, style: { left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px`, height: `${box.height}px`, borderRadius: getComputedStyle(node).borderRadius } }));
    }
    // 구멍마다 창 모서리(0 0)에서 갔다가 돌아오게 이어, 구멍 사이에 엉뚱한 면이 생기지 않게 한다.
    block.style.clipPath = holes.length
      ? `polygon(evenodd, 0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${holes.map((hole) => `${hole.left}px ${hole.top}px, ${hole.right}px ${hole.top}px, ${hole.right}px ${hole.bottom}px, ${hole.left}px ${hole.bottom}px, ${hole.left}px ${hole.top}px, 0 0`).join(", ")})`
      : "";

    pop.hidden = leading; // 앞머리 동안에는 말풍선을 띄우지 않는다
    if (leading) return;
    const popWidth = pop.offsetWidth;
    const popHeight = pop.offsetHeight;
    const fits = {
      right: right + GAP + popWidth <= width - EDGE,
      left: left - GAP - popWidth >= EDGE,
      bottom: bottom + GAP + popHeight <= height - EDGE,
      top: top - GAP - popHeight >= EDGE,
    };
    const side = ["right", "left", "bottom", "top"].find((name) => fits[name]) || "over";
    let x;
    let y;
    if (side === "right" || side === "left") {
      x = side === "right" ? right + GAP : left - GAP - popWidth;
      y = clamp(top, EDGE, height - popHeight - EDGE);
      pop.style.setProperty("--tail", `${clamp((top + bottom) / 2 - y - 7, 14, popHeight - 28)}px`);
    } else if (side === "bottom" || side === "top") {
      x = clamp((left + right) / 2 - popWidth / 2, EDGE, width - popWidth - EDGE);
      y = side === "bottom" ? bottom + GAP : top - GAP - popHeight;
      pop.style.setProperty("--tail", `${clamp((left + right) / 2 - x - 7, 14, popWidth - 28)}px`);
    } else {
      // 어느 쪽에도 자리가 없으면(대상이 창을 거의 다 채울 때) 창 오른쪽 위에 붙여 대상을 조금만 가린다(꼬리 없음).
      x = step.corner === "bottom-left" ? left + 16 : width - popWidth - EDGE;
      y = step.corner === "bottom-left" ? clamp(bottom - popHeight - 16, EDGE, height - popHeight - EDGE) : clamp(top + 16, EDGE, height - popHeight - EDGE);
    }
    pop.dataset.side = side;
    Object.assign(pop.style, { left: `${x}px`, top: `${y}px` });
  }

  return {
    /** 처음 단계부터 시작한다. */
    start(list) {
      stop();
      steps = list;
      build();
      at = -1;
      go(1);
    },
    stop,
    active,
  };
}
