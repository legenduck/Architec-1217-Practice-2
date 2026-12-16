// 페이지를 넘기며 진행한다: 소개 → 튜토리얼 → 작업 설계 → (실행 버튼) → 실행 → 결과.
// 주소의 # 뒤가 지금 페이지다.  #/intro  #/tutorial  #/design  #/run/<실행>  #/result/<실행>
// 리더보드(#/board)는 이 순서에 들지 않는다. 위쪽 띠의 오른쪽 버튼으로 언제든 드나든다(board.js).
// 튜토리얼은 작업 설계 화면과 같은 화면이다. 빈 구성에서 시작하고(저장하지 않는다), 그 위에 안내를 띄운다(tour.js).
// 짜임은 실습 1의 app.js를 따른다(실행: 1초마다 서버에 묻고, 사이사이 250ms마다 시계를 돌린다).

import { createAnalysis, hideRecord, showRecord } from "./analysis.js";
import { createBoard } from "./board.js";
import { createDesign } from "./design.js";
import { createLive } from "./live.js";
import { renderMarkdown } from "./markdown.js";
import { createResults } from "./results.js";
import { createTour } from "./tour.js";
import { TUTORIAL_ANALYSIS, TUTORIAL_RECORD } from "./tutorial-record.js";
import { $, api, duration, el, rich } from "./util.js";

const PAGES = [
  ["intro", "소개"],
  ["tutorial", "튜토리얼"],
  ["design", "작업 설계"],
  ["run", "실행"],
  ["result", "결과"],
];
const POLL_MS = 1000;

const view = {
  state: null,
  page: "intro",
  runId: null, // 실행 화면에 보여 줄 실행(주소의 것, 없으면 마지막 실행)
  running: null, // 지금 도는 실행의 ID
  drawnRun: null, // 실행 화면에 지금 그려져 있는 실행
  clock: null, // 경과 시간을 이어 세기 위한 기준 { at, elapsed }
  timer: null,
};
let design = null;
let live = null;
let results = null;
let board = null;
let analysis = null; // 결과 화면의 로그 분석 대화 칸. 데모에는 없다


// 튜토리얼 페이지의 안내. 튜토리얼 페이지에 들어오면 시작하고, 그 페이지의 "튜토리얼 다시 보기"로 다시 볼 수 있다.
// 사용자 지시(2026-12-09): 화면을 새로 만들지 않는다. 빈 작업 설계 화면에서 시작하고, 그 위에 팝업을 띄워 하나씩 안내한다.
// 팝업은 사용자와 하나씩 만든다. 첫 팝업은 콘티의 "시작 안내"다: 무엇을 하는 페이지인지, 무엇을 익히는지,
// 마치면 무엇을 하는지, 다시 볼 수 있다는 것(말은 그대로 옮기지 않아도 된다고 했다).
// 안내를 닫으면(끝까지 봤거나 X) 튜토리얼이 빌려 쓴 결과 화면에서 작업 설계 화면으로 돌아온다.
// 튜토리얼을 끝까지 보면(마지막 팝업의 "다음") 작업 설계 페이지로 가서 마무리 팝업을 띄운다.
let startAfterTutorial = false;
const tour = createTour({
  onEnd: () => view.page === "tutorial" && showTutorialDesign(),
  onFinish: () => {
    if (view.page !== "tutorial") return;
    startAfterTutorial = true;
    location.hash = "#/design";
  },
});

/** 튜토리얼 페이지에서 작업 설계 화면을 보인다. */
function showTutorialDesign() {
  hideRecord(); // 로그 분석 팝업이 열어 둔 고정 대화를 치운다
  $("#page-result").hidden = true;
  $("#page-design").hidden = false;
}

/**
 * 튜토리얼 페이지에서 결과 화면에 사전 실행 기록을 그려 보인다. 기록은 사이트에 넣어 둔 고정 데이터다(tutorial-record.js):
 * 실제로 돌린 단독 실행 둘(Luna, Sol)이고, 왼쪽에는 Luna 실행을 자세히, 오른쪽에는 두 실행의 비교를 보인다.
 */
function showTutorialResult() {
  const { runs, detail } = TUTORIAL_RECORD;
  const run = detail.summary;
  hideRecord(); // 로그 분석 팝업에서 "이전"으로 돌아왔을 때
  $("#page-design").hidden = true;
  $("#page-result").hidden = false;
  $("#result-head").replaceChildren(el("div", { class: "inner" },
    el("h1", { text: "결과" }),
    el("span", { class: "badge wait", text: "사전 실행 기록" }),
    el("p", { class: "does", text: `${run.name} 맡겨 미리 실행한 결과입니다.` })));
  results.renderDetail(detail, { link: false });
  results.renderCompare(runs, run.id, { selectable: false });
  // 로그 분석 버튼: 다음 팝업이 짚는다. 사전 실행 기록이라 눌러도 열리지 않는다(안내하는 동안에는 화면을 누를 수 없다).
  Object.assign($("#analysis-open"), { hidden: false, disabled: false, title: "", onclick: null });
  $("#result-actions").replaceChildren(el("span", { class: "grow" }), el("button", { class: "primary", disabled: true, text: "작업 설계 다시 고치기" }));
}

/**
 * 그림: 개발자들이 일을 나눠 맡기는 두 가지 모습(사용자 지시 2026-12-09).
 *   왼쪽  큰 모델로 계획하고(Plan 모드), 작은 모델로 구현한다. 모델의 크기는 상자의 크기로 보인다.
 *   오른쪽 계획 → 구현 → 리뷰를 서로 다른 벤더의 모델에 맡긴다(A사, B사, C사. 실제 이름은 쓰지 않는다).
 * 위에는 작업(색과 글자는 작업 설계 카드와 같다), 가운데는 그 일을 맡은 모델, 화살표 위에는 넘어가는 것(plan.md, 코드)을 둔다.
 * 한 갈래는 세로 세 줄(작업, 모델, 덧붙임)의 격자이고, 모델과 화살표가 가운데 줄에서 한 줄로 이어진다.
 */
function waysFigure() {
  const node = (kind, name, size, model, extra = "") => [
    el("span", { class: `fig-label k-${kind}` }, el("i", { text: kind }), name),
    el("span", { class: `fig-box ${size}`, text: model }),
    el("small", { class: "fig-note", text: extra }),
  ];
  const arrow = (kind, file) => [el("span"), el("span", { class: `fig-arrow k-${kind}` }, el("b", { text: file })), el("span")];
  const way = (title, columns, ...parts) => el("div", { class: "fig-way" }, el("b", { class: "fig-way-title", text: title }), el("div", { class: `fig-flow ${columns}` }, parts.flat()));
  return el("div", { class: "fig-ways" },
    way("계획은 큰 모델로, 구현은 작은 모델로", "two", node("P", "계획", "big", "큰 모델", "Plan 모드"), arrow("P", "plan.md"), node("I", "구현", "small", "작은 모델")),
    way("계획 · 구현 · 리뷰를 서로 다른 벤더의 모델로", "three", node("P", "계획", "v-a", "A사 모델"), arrow("P", "plan.md"), node("I", "구현", "v-b", "B사 모델"), arrow("I", "코드"), node("R", "리뷰", "v-c", "C사 모델")));
}

/** 그림: 변환 한 줄의 예. 과제 1단계 요구사항에 있는 규칙이다. */
const exampleFigure = () => el("code", { class: "fig-code", text: "\\section{Title}  →  ## Title" });

// 요구사항 다섯 단계마다 한 줄: 그 단계에서 어떤 기능을 추가하는지. 구현 세부(키워드, 고칠 곳)는 적지 않는다(사용자 지시).
const STAGE_LINES = [
  "문서의 본문을 골라, 제목과 강조, 수식을 Markdown으로 바꾸는 기본 변환 기능을 만듭니다.",
  "번호 목록과 글머리표 목록을 바꾸는 기능을 추가합니다.",
  "문서 앞에서 정의한 줄임 명령을 풀어 쓰고, 그림과 배치용 틀을 바꾸는 기능을 추가합니다.",
  "정의, 정리, 풀이 같은 구역을 출력 방식에 맞는 상자로 바꾸는 기능을 추가합니다.",
  "번호가 붙는 연습 문제와 구역의 제목, 단순한 번호 목록 방식을 추가합니다.",
];

/** 그림: 요구사항 다섯 단계를 위에서 아래로. 단계 이름은 소개 페이지의 단계 제목과 같다. */
function stagesFigure() {
  return el("ol", { class: "fig-stages" }, STAGES.map(([title], offset) =>
    el("li", {}, el("b", { text: String(offset + 1) }), el("div", {}, el("strong", { text: title.split(": ")[1] }), el("span", { text: STAGE_LINES[offset] })))));
}

// 모델 하나에 과제 전체를 맡긴 사전 실행 결과: [모델, 최종 채점 통과 수, 환산 비용(USD)].
// 2026-12-15에 실제로 한 번씩 돌린 값이다(구현 하나에 1~5단계 전부, medium). 한 번의 결과라 다시 돌리면 달라질 수 있다.
// 비용이 낮은 것부터 놓는다.
const SOLO_TOTAL = 270;
const SOLO_RUNS = [["Luna", 124, 0.01], ["Terra", 192, 0.06], ["Sol", 216, 0.22]];

/**
 * 그림: 모델 하나에 전부 맡겼을 때의 통과 수와 비용을 모델마다 한 줄로.
 * 통과 막대는 만점까지가 길이이고(회색 길 위에 초록: 결과 화면의 채점 막대와 같은 배색), 비용 막대는 가장 비싼 실행이 끝까지 찬다.
 * 싼 모델은 통과 막대가 비고, 다 통과한 모델은 비용 막대가 길어지는 것이 한눈에 보이게 한다.
 */
function soloFigure() {
  const most = Math.max(...SOLO_RUNS.map(([, , cost]) => cost));
  return el("div", { class: "fig-solo" },
    el("div", { class: "fig-solo-row head" }, el("span"), el("span", { text: `최종 채점 통과 (${SOLO_TOTAL}개 중)` }), el("span"), el("span", { text: "환산 비용" }), el("span")),
    SOLO_RUNS.map(([name, passed, cost]) =>
      el("div", { class: `fig-solo-row${passed === SOLO_TOTAL ? " full" : ""}` },
        el("b", { class: "fig-solo-name", text: name }),
        el("span", { class: "fig-bar pass" }, el("i", { style: { width: `${(passed / SOLO_TOTAL) * 100}%` } })),
        el("span", { class: "fig-solo-num" }, el("b", { text: `${passed} / ${SOLO_TOTAL}` }), el("small", { text: passed === SOLO_TOTAL ? "전부 통과" : `${SOLO_TOTAL - passed}개 실패` })),
        el("span", { class: "fig-bar cost" }, el("i", { style: { width: `${(cost / most) * 100}%` } })),
        el("b", { class: "fig-solo-cost", text: `$${cost.toFixed(2)}` }))),
    el("small", { class: "fig-solo-note", text: "이번 실습의 과제를 모델 하나에 전부 맡겨 본 결과입니다." }));
}

const TOUR = [
  {
    title: "실습 2 튜토리얼",
    text: [
      "이 페이지는 실습 2의 튜토리얼입니다. 이 화면에서 구성 하나를 같이 만들어 보면서, 사용법과 설정마다 고민할 점을 살펴봅니다.",
      ["어떤 모델에게 일을 맡길지", "어떤 정보를 전달할지", "결과를 어떻게 비교할지"],
      "튜토리얼을 마치면 강의에서 배운 내용과 여러분의 개발 경험을 바탕으로 직접 설계합니다. 안내는 오른쪽 위 ‘튜토리얼 다시 보기’로 언제든 다시 볼 수 있습니다.",
    ],
    actions: [
      { text: "실습으로 바로 가기", run: () => (location.hash = "#/design") },
      { text: "튜토리얼 시작", primary: true },
    ],
  },
  // 콘티의 장면 1: 실무에서 나눠 맡기는 경험에서 시작해, 이 실습이 그 선택을 구성하는 것임을 잇고, 과제와 역할, 강의 연결을 말한다.
  // 글만으로는 읽지 않는다(사용자 지시): 나눠 맡기는 방식과 요구사항 다섯 단계는 그림으로 보여 주고, 팝업을 넓힌다.
  // 도입 한 줄은 사용자가 확정했다(2026-12-09). 수강생은 현업 개발자이고 우리는 강사다: 실무를 가르치듯 말하지 않고
  // 그분들이 하시는 방식을 짚는다. Plan 모드, 큰 모델·작은 모델, 벤더 바꾸기는 글로 풀지 않고 그림이 보여 준다.
  // 그림 아래는 왜 그렇게 나누는지와 이 실습이 그 배치를 구성하는 것임을 잇는 두 문장뿐이다(과제, 다섯 단계, 역할은 사용자 지시로 이 팝업에서 뺐다).
  {
    title: "복잡한 개발 과제, 어떻게 맡기시나요?",
    width: 880,
    text: [
      "바로 구현부터 시작하시나요? 개발자분들은 이렇게 일을 나눠서 진행하시기도 합니다.",
      waysFigure,
      "작업마다 난이도와 특성이 다르니, 그에 맞는 모델과 추론 강도를 배치하는 것입니다. 이 실습에서는 그 배치를 **작업의 순서와 작업마다 고르는 모델**로 직접 구성합니다.",
    ],
  },
  // 앞 팝업의 끝("이 실습에서는 그 배치를 … 직접 구성합니다")을 이어받아, 그 배치로 무엇을 맡기는지 말한다.
  // 도구의 이름(l2m)은 쓰지 않고 무엇인지만 말한다. 다섯 단계는 세로로 놓고 단계마다 한 줄씩 적는다(사용자 지시).
  {
    title: "그럼 이 실습에서는 무엇을 맡기나요?",
    width: 760,
    text: [
      "이번에 구현할 것은 **문서 변환 도구**입니다.",
      "LaTeX로 쓴 문서를 Markdown 문서로 바꿔 주는 명령줄 도구이죠.",
      exampleFigure,
      "요구사항은 **다섯 단계**입니다. 단계마다 기능이 하나씩 더해지고, 그때마다 앞에서 만든 코드를 넓히거나 고쳐야 합니다.",
      stagesFigure,
      "코드는 Codex가 작성합니다. 여러분은 **어떤 모델에게, 어떤 정보를 주고, 어디까지 맡길지** 결정합니다.",
    ],
  },
  // 앞 팝업의 끝("어떤 모델에게 … 결정합니다")을 이어받는다: 그럼 싼 모델에 전부 맡기면 되지 않나?
  // 전하려는 것(사용자 지시): 효율을 위해 싼 모델을 쓰고 싶지만, 과제가 어려우면 모델의 능력 때문에 잘 안 된다.
  // 그 기록은 다른 것이 아니라 이번 실습의 과제를 돌려 본 것이다(그림 설명에서 밝힌다). 그러니 이제 우리도 이번 실습에서
  // 일에 맞는 모델에 계획·구현·리뷰·테스트를 배정하는 과정을 해야 한다는 것으로 맺는다("그래서 이 실습에서는"으로 넘기지 않는다).
  {
    title: "그럼 저렴한 모델에 전부 맡기면 될까요?",
    width: 760,
    text: [
      "효율을 생각하면 가장 저렴한 모델에 전부 맡기고 싶어집니다.",
      soloFigure,
      "과제가 어려우면 저렴한 모델은 **능력이 모자라 끝까지 해내지 못합니다**. 반대로 가장 좋은 모델에 전부 맡기면 다 통과하지만 **비용이 크게 뜁니다**.",
      "그러니 이번 실습에서는 우리도 계획, 구현, 리뷰, 테스트를 각각 그 일에 맞는 모델에 배정해야 합니다.",
    ],
  },
  // 여기서부터 실제 화면을 짚는다. 앞 팝업의 끝("… 배정해야 합니다")을 이어받아, 그 배정을 하는 곳을 가리킨다.
  // 수강생이 밝힌 버튼을 직접 눌러야 넘어간다(사용자 결정).
  {
    target: "#pipeline .slot.last .add-block",
    press: true,
    title: "배정은 이 화면에서 합니다",
    text: "작업을 위에서부터 하나씩 놓고, 작업마다 모델을 고릅니다. 밝게 표시된 **+ 작업 추가**를 눌러 첫 작업을 넣어 보세요.",
    before: () => design.showSample([]), // "이전"으로 돌아왔을 때도 빈 화면에서 다시 누르게 한다
  },
  // 첫 작업은 구현(사용자 결정): 구현 하나만 둔 구성이 앞에서 본 "모델 하나에 전부 맡긴" 기록과 같다.
  // 여기서 시작해 다음에 구현 앞에 계획을 넣는다(콘티의 장면 3). 네 종류의 설명은 화면의 고르는 칸에 이미 있다.
  {
    target: "#pipeline .chooser",
    press: "#pipeline .chooser .chooser-item.k-I",
    title: "먼저 구현 하나만 놓아 봅시다",
    text: "작업은 계획, 구현, 리뷰, 테스트 네 가지입니다. **구현**을 눌러 보세요. 구현 하나만 두면, 앞에서 본 기록처럼 모델 하나에 전부 맡기는 구성이 됩니다.",
  },
  // 콘티의 장면 3 "구현 전에 계획을 맡겨봅시다". 구현 위의 +는 직접 누르게 하지 않는다(사용자 지시: 팝업을 줄인다):
  // 먼저 구성을 밝히고 그 +에 물결을 잠깐 비춘 뒤, 작업 고르기 칸을 저절로 열어 계획을 직접 누르게 한다.
  // 왜 계획을 두는지를 적는다(사용자 지시): 앞의 기록에서 바로 구현부터 맡기면 다 통과하지 못했다는 것을 받고,
  // 계획의 장점은 이 과제가 어려운 이유(뒤 단계가 앞의 코드를 고친다)에 닿게 쓴다. 계획을 넣은 기록은 아직 없어 "줄일 수 있다"로 쓴다.
  {
    lead: { target: "#pipeline", flash: "#pipeline .slot:not(.last) .add-between", then: () => design.showChooser(0) },
    target: "#pipeline .chooser",
    press: "#pipeline .chooser .chooser-item.k-P",
    title: "구현 전에 계획을 맡겨 봅시다",
    width: 430,
    text: [
      "앞에서 봤듯이, 저렴한 모델에 바로 구현부터 맡기면 다 통과하지 못했습니다.",
      "구현 전에 계획을 세우면 다섯 단계 전체를 먼저 보고 구조를 잡은 뒤 구현하게 됩니다. 그러면 뒤 단계에서 앞의 코드를 뜯어고치는 일을 줄일 수 있습니다.",
      "작업 사이의 **+**를 누르면 그 자리에 작업을 넣을 수 있습니다. 열린 칸에서 **계획**을 눌러 보세요.",
    ],
    before: () => design.closePanels(),
  },
  // 계획을 넣으면 그 설정이 카드 오른쪽에 펼쳐진다. 콘티의 "계획에 쓸 모델과 추론 강도를 고른다":
  // 두 칸을 함께 밝히고, 두 곳을 모두 누르면 넘어간다(사용자 지시: 모델과 추론 강도를 한 팝업으로).
  // 새 작업의 기본은 Luna · Medium이고, 계획 예시에서는 한 단계씩 위(Terra, High)를 누른다(사용자 결정: Sol을 누르게 하면 다들 Sol을 쓴다).
  {
    target: '#pipeline .settings .question:has(.models), #pipeline .settings .question:has([data-focus*=":effort:"])',
    press: ['#pipeline .settings .models .model[data-focus$=":model:gpt-6.1-terra"]', '#pipeline .settings [data-focus$=":effort:high"]'],
    title: "계획의 모델과 추론 강도를 정합니다",
    width: 400,
    before: () => design.showSettings(0),
    text: [
      "카드 오른쪽에 뜬 것이 이 작업의 설정입니다. 모델과 추론 강도는 작업마다 따로 고릅니다. 추론 강도를 높이면 더 오래 생각하고, 그만큼 token을 더 씁니다.",
      "계획은 전체 구조를 잡는 일이니 구현보다 한 단계씩 올려 봅니다. **GPT-6.1-Terra**와 **High**를 눌러 보세요.",
    ],
  },
  // 추가 프롬프트는 누를 것 없이 소개만 하고, "다음" 버튼을 강조한다(사용자 지시).
  {
    target: "#pipeline li.task.k-P .prompt-box",
    glow: true,
    title: "지시는 추가 프롬프트에 적습니다",
    text: "계획이 무슨 일을 하는지는 기본 역할로 정해져 있습니다(카드의 ‘기본 역할 지침 보기’). 어떻게 계획할지처럼 이 작업에만 주는 지시는 여기에 적습니다. 비워 두어도 됩니다.",
    before: () => design.showSettings(0),
  },
  // 앞 작업이 만든 plan.md를 넘기도록 직접 체크하게 한다(콘티의 장면 5, 사용자 지시로 범위 설정은 건너뜀).
  // 구현의 설정은 직접 열게 하지 않는다: 구현 카드의 조정 버튼을 잠깐 비춘 뒤 저절로 연다(사용자 지시).
  {
    lead: { target: "#pipeline li.task.k-I", flash: "#pipeline li.task.k-I .adjust", then: () => design.showSettings(1) },
    target: "#pipeline li.task.k-I .settings .question:has(.inputs)",
    press: '#pipeline li.task.k-I .settings .inputs label:has([data-focus$=":input:plan"])',
    title: "계획을 구현에 넘겨 봅시다",
    width: 400,
    text: [
      "작업은 저마다 새 대화로 시작합니다.",
      "카드 오른쪽 위 버튼을 누르면 그 작업의 설정이 열립니다. 열린 설정에서 **plan.md v1**을 체크해 보세요.",
    ],
    before: () => design.closePanels(),
  },
  // 아직 써 보지 않은 리뷰와 테스트를 소개한다. 누르지 않고 "다음"으로 넘긴다(사용자 지시).
  // 작업 고르기 칸은 "+ 작업 추가"를 잠깐 비춘 뒤 저절로 연다(사용자 지시).
  {
    lead: { target: "#pipeline", flash: "#pipeline .slot.last .add-block", then: () => design.showChooser() },
    target: "#pipeline .chooser",
    look: ["#pipeline .chooser .chooser-item.k-R", "#pipeline .chooser .chooser-item.k-T"],
    glow: true,
    title: "구현한 결과는 리뷰와 테스트로 확인합니다",
    width: 400,
    text: "작업은 두 가지가 더 있습니다. **리뷰**는 코드를 요구사항과 비교해 문제를 review.md에 적고, **테스트**는 모델 없이 테스트를 돌려 통과한 개수와 틀린 테스트의 이름을 알려 줍니다. 둘 다 코드를 고치지는 않으니, 고치려면 그 뒤에 구현을 다시 둡니다.",
    before: () => {
      showTutorialDesign(); // 결과창 팝업에서 "이전"으로 돌아왔을 때
      design.closePanels();
    },
  },
  // 결과창을 한 번 보여 준다(사용자 지시: 과정 창은 보여 주지 않는다). 실제로 돌린 단독 실행의 기록을 실제 결과 화면에 그려 놓고,
  // 볼 곳 세 군데(최종 채점, 환산 비용, 실행끼리의 비교)에 회색 테두리를 두른다. 화면 전체가 대상이라 말풍선은 왼쪽 아래에 둔다.
  {
    target: "#page-result .result-body",
    look: ["#result-top .gauge:nth-child(1)", "#result-top .gauge:nth-child(3)", "#compare .card"],
    corner: "bottom-left",
    glow: true,
    title: "실행하면 이런 결과가 나옵니다",
    width: 420,
    text: [
      "구성을 실행하면 진행 화면이 뜨고, 끝나면 이 결과 화면으로 넘어옵니다.",
      "위에서 **최종 채점**과 **환산 비용**을, 오른쪽에서 **다른 구성과의 비교**를 봅니다. 통과 수는 지키면서 비용이 낮은 구성을 찾는 것이 목표입니다.",
    ],
    before: () => showTutorialResult(),
  },
  // 로그 분석을 소개한다(사용자 지시 2026-12-16): 이런 버튼이 있고 누르면 이런 것이 열린다는 것만, 캡처처럼 보여 준다.
  // 결과창 팝업과 같은 방식이다: 실제로 대화하지 않고, 같은 Luna 실행의 기록에 미리 물어서 받아 둔 대화(tutorial-record.js)를 칸에 그린다.
  // 버튼을 잠깐 비춘 뒤 대화 칸을 저절로 열고, 버튼과 칸에 회색 테두리를 두른다. 말풍선은 앞 팝업과 같은 자리(왼쪽 아래)에 둔다:
  // 칸의 옆에 두면 버튼을 가린다. 문구는 사용자와 정했다.
  {
    lead: { target: "#page-result .result-body", flash: "#analysis-open", then: () => showRecord(TUTORIAL_ANALYSIS) },
    target: "#page-result .result-body",
    look: ["#analysis-open", "#analysis"],
    corner: "bottom-left",
    glow: true,
    title: "로그 분석을 도와줄 에이전트를 부를 수 있습니다",
    width: 420,
    text: [
      "**Codex로 로그 분석해 보기**를 누르면 이 실행의 로그 분석을 도와줄 에이전트가 이 칸에 열립니다.",
      "실패한 지점이나 시간이 오래 걸린 작업 등을 질문해 볼 수 있습니다. 다음 구성을 고칠 때 참고해 보세요.",
    ],
  },
];

function parseRoute() {
  const [page, runId] = location.hash.replace(/^#\/?/, "").split("/");
  if (page === "run") return { page, runId: runId || view.running || view.runId };
  if (page === "result") return { page, runId: runId || view.runId };
  if (page === "board") return { page: view.state?.demo ? "intro" : "board" }; // 데모에는 리더보드가 없다
  return { page: PAGES.some(([key]) => key === page) ? page : "intro" };
}

async function render() {
  const route = parseRoute();
  if ((route.page === "run" || route.page === "result") && !route.runId) return void (location.hash = "#/design");
  // 돌고 있는 실행은 아직 결과가 없다: 실행 화면으로 간다.
  if (route.page === "result" && route.runId === view.running) return void (location.hash = `#/run/${route.runId}`);
  tour.stop(); // 화면을 옮기면 안내도 닫는다
  view.page = route.page;
  // 튜토리얼은 작업 설계 화면(#page-design)을 같이 쓴다.
  const sectionOf = (key) => (key === "tutorial" ? "design" : key);
  for (const [key] of PAGES) if (key !== "tutorial") $(`#page-${key}`).hidden = key !== sectionOf(view.page);
  $("#page-board").hidden = view.page !== "board";
  $("#bar-board").classList.toggle("on", view.page === "board");
  board?.hide(); // 리더보드를 떠나면 새로 고침을 멈춘다
  analysis?.hide(); // 화면을 옮기면 로그 분석 칸도 닫는다(대화는 서버에 남아 있어, 다시 열면 이어진다)
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  renderTrail();
  try {
    if (view.page === "intro") renderIntro();
    else if (view.page === "tutorial") {
      renderDesignFrame(true);
      await design.showSample([]); // 빈 구성에서 시작한다
      tour.start(TOUR);
    } else if (view.page === "design") {
      renderDesignFrame(false);
      await design.show();
      if (startAfterTutorial) {
        startAfterTutorial = false;
        $("#design-scroll").scrollTop = 0; // 튜토리얼에서 내려 둔 스크롤을 맨 위로
        tour.start(START_TOUR);
      }
    } else if (view.page === "run") await renderRun(route.runId);
    else if (view.page === "board") await board.show();
    else await renderResult(route.runId);
  } catch (error) {
    alert(error.message);
  }
}

// 튜토리얼을 마치고 작업 설계 페이지에 왔을 때 띄우는 마무리 팝업(콘티의 장면 8, 사용자 지시 2026-12-09).
// 방금 구성은 예시일 뿐이라는 것, 무엇을 정할 수 있는지, 목표, 그리고 첫 실행을 앞둔 질문 하나. "시작하기"를 누르면 닫힌다.
const START_TOUR = [
  {
    title: "이제 여러분의 개발 방식으로 구성해 보세요",
    width: 560,
    text: [
      "방금 만든 구성은 화면을 익히기 위한 예시이고, 정답이 아닙니다.",
      "이 과제는 기능을 넓혀 가면서 앞에서 만든 기능도 지켜야 합니다. 어떻게 나누고 어떤 모델에 맡기느냐에 따라 결과와 비용이 달라집니다.",
      ["계획에 더 투자하기", "구현을 여러 번으로 나누기", "리뷰와 테스트를 넣을 자리 정하기", "작업을 줄여 한 번에 맡기기"],
      "강의에서 배운 기법과 여러분의 개발 경험을 살려, 테스트를 모두 통과하면서 비용은 낮은 구성을 찾아보세요.",
      "**첫 실행에서는 무엇을 바꾸고, 어떤 효과를 기대하시나요?**",
    ],
    actions: [{ text: "시작하기", primary: true }],
  },
];

/** 튜토리얼을 처음부터 다시: 만들던 구성을 비우고 첫 팝업부터 보여 준다. */
async function restartTour() {
  await design.showSample([]);
  tour.start(TOUR);
}

/** 작업 설계 화면의 머리와 아래 버튼. 튜토리얼도 같은 모양이고, 오른쪽 위 버튼과 "이전"이 가는 곳만 다르다. */
function renderDesignFrame(tutorial) {
  $("#design-head").replaceChildren(
    el("h1", { text: "어떻게 개발을 맡길까요?" }),
    el("p", { text: "작업은 위에서 아래로 차례로 실행됩니다. 카드 오른쪽 위 버튼으로 설정을 바꿉니다." }),
    el("button", { type: "button", class: "text-button tour-open", onclick: () => (tutorial ? restartTour() : (location.hash = "#/tutorial")) }, tutorial ? "튜토리얼 다시 보기" : "튜토리얼 보기"),
  );
  $("#design-back").onclick = () => (location.hash = tutorial ? "#/intro" : "#/tutorial");
  renderDemoPresets(tutorial);
  $("#page-design").classList.toggle("tutorial", tutorial); // 튜토리얼에서는 작업 사이의 + 를 늘 보이게 한다(style.css)
}

/** 데모: 구성 하나를 한 줄 글로. 예) 계획(Terra, High) → 구현(Luna, 1~3단계, 추가 프롬프트) → 테스트(1~3단계) → 구현(Luna) */
function presetLabel(blocks) {
  const { kinds, models, defaults, checkpoints } = view.state;
  const short = Object.fromEntries(models.map((model) => [model.id, model.name.split("-").pop()]));
  return blocks.map((block) => {
    const notes = [];
    if (block.kind !== "T") {
      notes.push(short[block.model] || block.model);
      if (block.effort !== defaults.effort) notes.push(block.effort.charAt(0).toUpperCase() + block.effort.slice(1));
    }
    if (block.scope < checkpoints) notes.push(block.scope === 1 ? "1단계" : `1~${block.scope}단계`);
    if (block.prompt) notes.push("추가 프롬프트");
    return `${kinds[block.kind].name}${notes.length ? `(${notes.join(", ")})` : ""}`;
  }).join(" → ");
}

/**
 * 데모: 작업 설계 화면의 머리 아래에 "실행할 수 있는 구성" 목록을 둔다. 데모는 Codex를 실행하지 않고 미리 돌려 둔 기록을
 * 다시 보여 주므로, 기록이 있는 구성만 실행된다. 고르면 그 구성이 그대로 놓이고 목록은 접힌다.
 * 구성을 고쳐 볼 수는 있지만, 기록이 없는 구성이 되면 아래 줄에 이유가 나오고 실행 버튼이 꺼진다(서버의 확인 결과).
 */
function renderDemoPresets(tutorial) {
  $("#demo-presets")?.remove();
  const demo = view.state.demo;
  if (!demo || tutorial) return;
  const box = el("details", { class: "demo-presets", id: "demo-presets", open: true },
    el("summary", {}, "데모에서 실행할 수 있는 구성", el("small", { text: `${demo.presets.length}개 · 하나를 고르면 아래에 그대로 놓입니다` })),
    el("p", { class: "demo-notice", text: `${demo.notice} 아래 구성은 실제 Codex로 한 번씩 실행해 둔 것이고, 실행을 누르면 그 기록을 ${demo.speed}배속으로 다시 보여 줍니다.` }),
    el("ol", {}, demo.presets.map((preset) =>
      el("li", {}, el("button", {
        type: "button",
        class: "demo-preset",
        onclick: async () => {
          await design.replace(structuredClone(preset.blocks));
          box.open = false;
        },
      }, presetLabel(preset.blocks))))));
  $("#design-head").after(box);
}

window.addEventListener("hashchange", render);

function renderTrail() {
  const items = [];
  PAGES.forEach(([key, name], index) => {
    if (key === "run" && !view.runId) return; // 실행한 적이 없으면 실행 화면도 없다
    if (key === "result" && (!view.runId || view.runId === view.running)) return; // 끝난 실행이 있어야 결과가 있다
    if (index) items.push(el("span", { class: "sep", text: "›" }));
    const href = key === "run" ? `#/run/${view.running || view.runId}` : key === "result" ? `#/result/${view.runId}` : `#/${key}`;
    items.push(el("a", { href, class: view.page === key ? "on" : "" }, name, key === "run" && view.running ? el("span", { class: "mark live", text: "실행 중" }) : null));
  });
  $("#trail").replaceChildren(...items);
  renderBarStatus();
}

/** 지금까지의 경과 시간(초). 서버에 묻는 사이에는 시계로 이어 센다. 데모는 기록을 배속으로 다시 보여 주므로 그만큼 빨리 흐른다. */
const clockNow = () => view.clock.elapsed + ((Date.now() - view.clock.at) / 1000) * (view.state.demo?.speed || 1);

function renderBarStatus() {
  const node = $("#bar-status");
  node.hidden = !view.running || view.page === "run";
  if (node.hidden) return;
  const elapsed = view.clock ? clockNow() : 0;
  node.textContent = `실행 중, ${duration(elapsed)}`;
  node.href = `#/run/${view.running}`;
}

// ---------------------------------------------------------------- 3. 실행

async function startRun(blocks) {
  const { id } = await api("/api/runs", { method: "POST", body: { blocks } });
  view.running = id;
  view.runId = id;
  view.clock = { at: Date.now(), elapsed: 0 };
  startPolling();
  location.hash = `#/run/${id}`;
}

async function renderRun(id) {
  view.runId = id;
  const isLive = id === view.running;
  $("#run-head").replaceChildren(el("div", { class: "inner" },
    el("h1", { text: "실행" }),
    el("p", { class: "does", text: "작업을 위에서부터 차례로 실행하고, 마지막에 1~5단계 전체를 채점합니다." }),
    view.state.demo && isLive
      ? el("p", { class: "demo-notice", text: `리플레이 중입니다. 실제로 테스트한 결과를 ${view.state.demo.speed}배속으로 다시 보여 주고 있습니다.` })
      : null));
  $("#stop").hidden = !isLive;
  // 끝나도 저절로 넘어가지 않는다. 실행 화면을 더 살펴볼 수 있게 두고, 버튼을 눌러야 결과로 간다(실습 1과 같다).
  $("#to-result").hidden = isLive;
  $("#to-result").onclick = () => (location.hash = `#/result/${id}`);
  if (view.drawnRun !== id || !isLive) {
    live.reset();
    view.drawnRun = id;
    const detail = await api(`/api/runs/${id}`);
    live.update(detail);
    showRunStatus(isLive ? null : detail.summary);
  }
}

$("#stop").addEventListener("click", async () => {
  $("#run-status").textContent = "중단하는 중입니다…";
  await api("/api/stop", { method: "POST", body: {} }).catch((error) => alert(error.message));
});

function startPolling() {
  clearInterval(view.timer);
  view.timer = setInterval(poll, POLL_MS);
}

let polling = false;
async function poll() {
  if (!view.running || polling) return;
  polling = true;
  const id = view.running;
  try {
    const watching = view.page === "run" && view.drawnRun === id;
    const detail = await api(`/api/runs/${id}?after=${watching ? live.stepCount() : 1000000}`);
    if (detail.elapsed != null) view.clock = { at: Date.now(), elapsed: detail.elapsed };
    if (watching) live.update(detail);
    if (!detail.running) finish(id, detail);
  } catch (error) {
    $("#run-status").textContent = error.message;
  } finally {
    polling = false;
  }
}

/** 실행 화면 아래 줄의 글. summary가 없으면 아직 실행 중이다. */
function showRunStatus(summary) {
  const node = $("#run-status");
  if (!summary) node.textContent = "파이프라인이 실행 중입니다.";
  else {
    const grade = summary.final_grade;
    const score = grade && grade.status !== "error" ? ` 최종 채점 ${grade.passed} / ${grade.total} 통과.` : "";
    node.textContent = `${summary.status_message}${score} (${duration(summary.elapsed_seconds)})`;
  }
}

function finish(id, detail) {
  clearInterval(view.timer);
  view.running = null;
  renderTrail();
  if (view.page === "result") renderResultActions(view.runId); // 실행이 끝났으니 로그 분석 버튼을 다시 켠다
  if (view.page === "run" && view.drawnRun === id) {
    $("#run-head .demo-notice")?.remove(); // 리플레이가 끝났으니 안내도 내린다
    $("#stop").hidden = true;
    $("#to-result").hidden = false;
    showRunStatus(detail.summary);
  }
}

// ---------------------------------------------------------------- 4. 결과

/** 내려받기 그림: 아래로 향한 화살표와 받침. */
function downloadIcon() {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(NS, "path");
  path.setAttribute("d", "M10 3v9m0 0-3.6-3.6M10 12l3.6-3.6M4 15.5h12");
  svg.append(path);
  return svg;
}

async function renderResult(id) {
  view.runId = id;
  const detail = await api(`/api/runs/${id}`);
  const blocks = detail.pipeline.length;
  $("#result-head").replaceChildren(el("div", { class: "inner" },
    el("h1", { text: "결과" }),
    // "전체 로그 파일 다운로드" 단추는 화면에서 가렸다(사용자 지시 2026-12-17). 서버의 /api/logs/download와
    // 단추의 모양(downloadIcon, .head-download)은 그대로 둔다.
    el("p", { class: "does", text: `작업 ${blocks}개를 실행하고 1~5단계 전체를 채점한 결과입니다.` })));
  results.renderDetail(detail);
  results.renderCompare((await api("/api/runs")).runs, id);
  renderResultActions(id);
}

/** 결과 화면의 아래 줄과 로그 분석 버튼. 로그 분석은 파이프라인이 돌지 않을 때만 쓸 수 있다(사용자 결정 2026-12-16). */
function renderResultActions(id) {
  $("#result-actions").replaceChildren(
    // 결과의 앞 페이지는 그 실행의 실행 화면이다.
    el("button", { class: "ghost", text: "이전 페이지", onclick: () => (location.hash = `#/run/${id}`) }),
    el("span", { class: "grow" }),
    el("button", { class: "primary", text: "작업 설계 다시 고치기", onclick: () => (location.hash = "#/design") }),
  );
  // "이번 실행" 제목 오른쪽의 로그 분석 버튼. 데모에는 로그 분석이 없어서(analysis가 없다) 숨긴 채로 둔다.
  const opener = $("#analysis-open");
  opener.hidden = !analysis;
  opener.disabled = Boolean(view.running);
  opener.title = view.running ? "파이프라인이 실행 중일 때는 사용할 수 없습니다. 실행이 완료된 후에 이용해 주세요." : "이 실행의 기록을 Codex가 읽고 질문에 답변합니다.";
  opener.onclick = () => analysis.open(id);
}

// 상단 바 오른쪽의 "누적 예상 크레딧"(사용자 지시 2026-12-16): 이 PC의 실습에서 모델을 부른 사용량을 모두 더해 크레딧으로 보인다.
// 파이프라인 실행의 작업들(끝내지 못한 것과 지금 돌고 있는 것 포함)과 로그 분석 채팅을 서버가 더한다. cmd 창의 Codex는 세지 않는다.
// 실행이 돌거나 채팅을 하는 동안에도 오르므로 몇 초마다 다시 묻는다. 데모는 모델을 부르지 않아 보이지 않는다.
const CREDIT_POLL_MS = 5000;
async function refreshCredit() {
  const node = $("#bar-credit");
  if (!view.state || view.state.demo) return void (node.hidden = true);
  try {
    const { credits } = await api("/api/usage");
    if (credits === null || credits === undefined) return void (node.hidden = true);
    $("#bar-credit-value").textContent = credits.toLocaleString("ko-KR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    node.hidden = false;
  } catch {
    // 못 받았으면 앞의 값을 그대로 둔다.
  }
}
setInterval(refreshCredit, CREDIT_POLL_MS);

// 서버에 묻는 사이사이에도 시계는 흐르게 한다.
setInterval(() => {
  if (!view.running || !view.clock) return;
  renderBarStatus();
  if (view.page === "run" && view.drawnRun === view.running) live.tick(clockNow());
}, 250);

// ---------------------------------------------------------------- 1. 소개

// 소개 페이지의 글(사용자가 준 글, 2026-12-09). 위에서부터 차례로 그린다. 글 안의 **…**는 굵게, __…__는 밑줄.
//   ["h2" | "h3" | "p" | "small", 글]   ["ul", [글, …]]   ["dl", [[이름, 글], …]]   ["stages"] = 요구사항 다섯 단계 보기
// 화면에 보이는 말은 작업 설계 화면과 맞춘다: 요구사항(명세), 단계(checkpoint), 제공 요구사항, 작업 범위.
// "진행"은 지금 만든 화면과 조금 다르게 적혀 있다(사전 실행 결과 화면은 아직 없다). 사용자가 일단 이렇게 두고 나중에 고치기로 했다.
const INTRO = [
  ["p", "Coding Agent에게 개발을 맡기는 방법은 여러 가지입니다. 한 모델에게 처음부터 끝까지 맡길 수도 있고, **계획·구현·리뷰·테스트로 나누어** 작업마다 다른 모델을 사용할 수도 있습니다."],
  ["p", "복잡한 개발 과제에서는 어떤 모델을 사용할지뿐 아니라, 어떤 정보를 제공하고, 작업을 어떻게 나누며, 결과를 언제 검증할지도 중요합니다."],
  ["p", "이 실습에서는 앞서 배운 내용을 실제 개발 과정에 적용하여, **같은 개발 과제를 정확하게 완성하면서 전체 비용은 줄이는 AI 협업 개발 파이프라인**을 직접 설계해 봅니다."],

  ["h2", "학습 목표"],
  ["ul", [
    "**설계**: 계획·구현·리뷰·테스트 작업을 조합하고, 작업마다 모델과 추론 강도, 작업 범위, 제공할 요구사항, 정보 전달 방식을 결정한다.",
    "**관찰**: 작업마다 Codex가 어떤 정보를 받아 무엇을 수행하는지, token과 비용이 얼마나 발생하는지 확인한다.",
    "**판단**: 정확도와 비용을 함께 비교하여 과제에 적합한 모델 배치와 파이프라인을 판단한다.",
  ]],

  ["h2", "강의와의 연결"],
  ["p", "앞서 배운 네 가지 주제를 실제 개발 파이프라인 설계에 적용합니다."],
  ["ul", [
    "**Lecture 1. 입력 Context 최적화**: 어떤 정보를 Agent에게 제공할 것인가?",
    "**Lecture 2. 누적 Context 관리**: 이전 작업에서 어떤 결과를 다음 작업에 전달할 것인가?",
    "**Lecture 3. 효율적인 Agent Orchestration과 운영 설계**: 작업을 어떻게 나누고, 어떤 모델에 맡길 것인가?",
    "**Lecture 4. AI 개발 결과물의 평가 설계**: 구성한 파이프라인이 실제로 더 효율적인지 어떻게 증명할 것인가?",
  ]],
  ["p", "__앞서 배운 기법을 개별적으로 적용하는 것을 넘어, 이를 조합해 자신의 개발 업무에 적합한 AI 협업 방식을 설계해 봅니다.__"],

  ["h2", "시나리오"],
  ["p", "여러분의 팀은 LaTeX 문서를 Markdown 문서로 바꾸는 명령줄 도구 **l2m**을 만들어야 합니다. **코드 작성은 Codex가 수행**합니다."],
  ["p", "요구사항은 다섯 단계로 나뉘어 있습니다. 뒤 단계로 갈수록 앞에서 만든 기능을 확장하거나 변경합니다. 따라서 초기 설계와 구현 방식에 따라 후속 작업의 난이도와 기존 기능의 안정성이 달라질 수 있습니다."],
  ["p", "여러분이 할 일은 Codex에게 일을 어떻게 나눠 맡길지 설계하는 것입니다."],
  ["p", "어떤 작업에 고성능 모델을 사용할지, 계획과 리뷰를 어디에 배치할지, 요구사항을 언제 얼마나 제공할지, 이전 작업의 결과 중 무엇을 다음 작업에 전달할지를 결정합니다."],
  ["stages"],
  ["p", "전체 요구사항은 처음부터 확인할 수 있습니다. 다만 Codex에게 어느 단계의 요구사항을 제공할지는 작업마다 직접 결정합니다."],

  ["h2", "작업 네 가지"],
  ["p", "파이프라인은 네 종류의 작업을 위에서부터 차례로 이어 만듭니다. 같은 작업을 여러 번 추가하거나 생략할 수도 있습니다."],
  ["dl", [
    ["계획 (P)", "요구사항과 현재 코드를 분석하고, 구현 또는 수정 계획을 plan.md에 작성합니다. 코드는 수정하지 않습니다."],
    ["구현 (I)", "계획과 요구사항을 바탕으로 코드를 작성하거나 수정합니다. 이전 단계에서 구현한 코드도 필요하면 수정할 수 있습니다. 작업한 내용은 메시지.md에 남깁니다."],
    ["리뷰 (R)", "현재 코드를 요구사항과 비교하여 문제와 판단 근거를 review.md에 작성합니다. 코드는 수정하지 않습니다."],
    ["테스트 (T)", "Codex 없이 테스트 러너가 지정한 단계까지의 히든 테스트를 실행합니다. 통과한 개수와 틀린 테스트의 이름을 다음 작업에 전달합니다."],
  ]],

  ["h2", "작업 설계"],
  ["p", "작업을 추가하고 순서를 정한 뒤, 각 작업의 설정을 직접 결정합니다."],
  ["p", "계획·구현·리뷰 작업에서는 다음 항목을 설정합니다."],
  ["ul", [
    "**모델과 추론 강도**: GPT-6.2-Sol, GPT-6.1-Terra, GPT-6-Luna 중 선택",
    "**제공 요구사항**: Codex에게 어느 단계의 요구사항을 제공할지",
    "**작업 범위**: 계획·리뷰할 단계 또는 구현을 완료할 목표 단계",
    "**이전 산출물 전달**: 앞 작업에서 생성한 plan.md, review.md, 테스트 결과 중 무엇을 전달할지",
    "**추가 프롬프트**: 해당 작업을 어떻게 수행할지 구체적으로 지시",
  ]],
  ["p", "테스트 작업에서는 모델 대신 테스트할 단계 범위를 선택합니다."],
  ["p", "모든 작업은 새로운 대화로 시작합니다. 이전 대화는 이어지지 않으며, 현재 코드와 선택한 산출물만 다음 작업에 전달됩니다."],

  ["h2", "진행"],
  ["h3", "1. 사전 실행 결과 살펴보기"],
  ["p", "미리 실행해 둔 여러 파이프라인의 구성과 결과를 확인합니다."],
  ["ul", [
    "하나의 모델로 전체 과제를 구현한 구성",
    "고성능 모델로 계획하고 저렴한 모델로 구현한 구성",
    "계획·구현·리뷰·테스트를 나누어 수행한 구성",
    "그 밖의 대표적인 모델 배치 구성",
  ]],
  ["p", "각 구성의 정확도, 예상 비용, 실행 시간을 비교하고, 작업을 나누거나 모델을 다르게 배치한 것이 실제로 도움이 되었는지 살펴봅니다."],
  ["p", "사전 실행 결과는 직접 설계할 때 참고할 수 있으며, 특정 구성이 정답인 것은 아닙니다."],
  ["h3", "2. 직접 설계하기"],
  ["p", "이제 여러분이 직접 파이프라인을 구성합니다."],
  ["p", "작업을 추가하고 순서를 정한 뒤, 각 작업에 적합한 모델과 추론 강도를 배치합니다."],
  ["p", "제공할 요구사항과 작업 범위를 조절하고, 앞선 작업의 결과 중 필요한 것만 다음 작업에 전달합니다."],
  ["p", "계획과 리뷰를 추가하거나, 중간 테스트를 실행하거나, 하나의 모델로 모든 작업을 처리하는 것도 가능합니다."],
  ["p", "설계를 실행하고 결과를 확인한 뒤, 구성을 수정하여 다시 실행해 봅니다."],
  ["h3", "3. 결과 비교하기"],
  ["p", "최종적으로 자신이 설계한 파이프라인과 사전 실행 결과를 비교합니다."],
  ["p", "어떤 작업에 고성능 모델을 사용했는지, 어떤 정보를 전달하거나 생략했는지, 중간 평가가 실제로 도움이 되었는지 살펴봅니다."],
  ["p", "정확도를 유지하면서 비용을 줄인 방법이 무엇인지 판단합니다."],

  ["h2", "평가 기준"],
  ["p", "결과는 두 가지로 평가합니다."],
  ["h3", "정확도"],
  ["p", "파이프라인이 끝난 뒤, 1~5단계 전체의 히든 테스트 270개 중 몇 개를 통과했는지로 평가합니다."],
  ["p", "중간 테스트(T)는 지정한 단계까지의 테스트를 실행하며, 최종 채점은 모든 작업이 끝난 뒤 동일한 기준으로 진행합니다."],
  ["h3", "비용"],
  ["p", "각 작업에서 사용한 입력·캐시 재사용 입력·출력 token을 해당 모델의 요금으로 환산해 합산한 예상 비용입니다."],
  ["p", "모델별 OpenAI API 표준 요금을 적용합니다. 실제 API 청구액이 아니라 서로 다른 파이프라인의 경제성을 비교하기 위한 환산 비용입니다."],
  ["p", "실행 시간도 함께 확인할 수 있습니다."],
  // 리더보드 점수: 식과 가중치는 적지 않고 무엇이 더 무거운지만 말로 푼다(사용자 확정 2026-12-17). 정확한 식은 리더보드 화면에 나온다.
  ["h3", "리더보드 점수"],
  ["p", "리더보드의 순위는 정확도와 비용, 실행 시간을 종합한 점수로 결정합니다."],
  ["ul", [
    "**정확도가 점수의 바탕입니다.** 최종 채점의 통과율에서 출발하며, 점수는 통과율을 넘을 수 없습니다.",
    "**비용은 감점으로 반영합니다.** 환산 비용이 클수록 점수가 낮아집니다. 정확도가 비슷하다면 비용이 낮은 파이프라인이 앞섭니다.",
    "**실행 시간은 가장 작은 비중으로 반영합니다.** 실행 시간은 PC 환경에 따라 달라질 수 있으므로, 소요 시간이 길수록 점수가 조금 낮아지는 정도로만 반영합니다.",
  ]],
  ["p", "비용과 시간은 점수를 낮추기만 합니다. 따라서 높은 점수를 받으려면 먼저 과제를 정확하게 완성해야 합니다."],
  ["p", "목표는 **정확도를 유지하면서 전체 비용을 줄이는 것**입니다. 비용을 아끼느라 정확도를 잃으면 의미가 없습니다."],
  ["small", "모든 실행은 같은 과제, 같은 시작 파일, 같은 전체 요구사항, 같은 최종 채점 기준으로 진행합니다. 달라지는 것은 Codex에게 제공하는 정보와 작업 범위, 모델 배치와 파이프라인 구성입니다."],
];
// 요구사항 다섯 단계의 요약: 그 단계에서 무엇을 더하고, 앞 단계와 어떻게 이어지는지. 과제의 요구사항 원문(tasks/l2m)에서 간추렸다.
// 전문은 서버(/api/spec)에서 받아 그 아래에 단계마다 펼쳐 보여 준다.
const STAGES = [
  ["1단계: 기본 변환 구현하기", "LaTeX 파일 하나를 읽어 Markdown 파일로 씁니다. 주석을 지우고 본문만 고른 뒤, 수식 블록을 $$ 블록으로, 제목(\\section 등)과 강조(\\emph, \\textbf)를 Markdown 표기로 바꿉니다. 간격을 띄우는 명령은 지우고 빈 줄을 정리합니다. 실행 옵션과 변환 순서의 뼈대가 여기서 정해져 뒤 단계의 바탕이 됩니다."],
  ["2단계: 목록 바꾸기", "번호 목록(enumerate)과 글머리표 목록(itemize)을 Markdown 목록으로 바꿉니다. 시작 번호를 정하는 옵션, 번호 목록 안의 번호 목록, 두 목록이 서로 안에 들어간 경우의 규칙이 있습니다. 1단계의 변환은 목록 안의 글에도 그대로 적용됩니다."],
  ["3단계: 매크로 펼치기와 틀 벗기기", "문서 앞부분에서 정의한 인자 없는 매크로를 본문에서 펼칩니다. 그림(\\includegraphics)은 Markdown 이미지로 바꾸고, 배치용 틀(multicols, minipage, \\parbox)은 벗겨서 내용만 남깁니다. 펼치고 벗긴 결과에도 앞 단계의 규칙이 모두 적용되어야 합니다."],
  ["4단계: 구역을 상자로 바꾸기", "정의, 정리, 예시 같은 구역과 풀이(solution)를 출력 방식에 따라 다르게 바꿉니다. 실행 옵션으로 Docusaurus 방식, MkDocs 방식, 옵션 없는 기본 방식을 고르고, 방식마다 상자의 머리줄과 안쪽 글의 모양이 다릅니다. 구역 안의 구역도 처리하고, 모르는 구역은 그대로 둡니다. 앞 단계의 변환이 상자 안에서도 동작해야 합니다."],
  ["5단계: 연습 문제와 제목 더하기", "연습 문제(exercice) 구역에 문서 전체에서 1부터 번호를 붙이고, 제목과 배점을 머리줄에 넣습니다. 정리 같은 구역에도 제목을 붙일 수 있게 하고, 번호 목록을 단순한 모양으로 내는 실행 옵션을 더합니다. 세 출력 방식과 목록 규칙이 모두 얽혀서, 앞 단계에서 만든 거의 모든 부분에 걸칩니다."],
];

/** 요구사항 다섯 단계 보기: 단계별 요약과, 단계마다 펼쳐 보는 전문. 전문은 처음 펼칠 때 받아 온다. */
function stagesBox() {
  const full = el("div", { class: "spec-full" });
  const box = el("details", {}, el("summary", { text: "요구사항 다섯 단계 보기" }), el("ul", { class: "stage-list" }, STAGES.map(([title, text]) => el("li", {}, el("strong", { text: title }), el("p", { text })))), full);
  let loaded = false;
  box.addEventListener("toggle", async () => {
    if (!box.open || loaded) return;
    loaded = true;
    try {
      const { stages } = await api("/api/spec");
      full.replaceChildren(...stages.map((stage) => el("details", {}, el("summary", { text: `${stage.stage}단계 요구사항 전문` }), renderMarkdown(stage.text))));
    } catch (error) {
      loaded = false;
      full.replaceChildren(el("p", { class: "small", text: error.message }));
    }
  });
  return box;
}

function renderIntro() {
  const article = $("#intro");
  if (!article.children.length) {
    article.append(
      el("h1", { text: view.state.practice.title }),
      ...(view.state.demo?.notice ? [el("p", { class: "demo-notice", text: view.state.demo.notice })] : []),
      ...INTRO.map(([kind, content]) => {
        if (kind === "ul") return el("ul", {}, content.map((text) => el("li", {}, rich(text))));
        if (kind === "dl") return el("dl", {}, content.flatMap(([name, text]) => [el("dt", { text: name }), el("dd", { text })]));
        if (kind === "stages") return stagesBox();
        if (kind === "small") return el("p", { class: "small" }, rich(content));
        return el(kind, {}, rich(content));
      }),
    );
  }
  $("#intro-actions").replaceChildren(
    el("span", { class: "grow" }),
    el("button", {
      class: "primary",
      text: "다음",
      onclick: () => (location.hash = "#/tutorial"),
    }),
  );
}

// ---------------------------------------------------------------- 시작

async function init() {
  try {
    view.state = await api("/api/state");
  } catch (error) {
    document.body.replaceChildren(el("p", { style: { padding: "24px" }, text: error.message }));
    return;
  }
  design = createDesign(view.state, { onRun: startRun });
  live = createLive(view.state);
  results = createResults(view.state, { onSelect: (id) => (location.hash = `#/result/${id}`) });
  board = createBoard();
  analysis = view.state.analysis ? createAnalysis(view.state) : null;
  $("#bar-board").hidden = Boolean(view.state.demo); // 데모에는 리더보드가 없다
  refreshCredit();
  $("#board-back").onclick = () => (location.hash = "#/design");
  const { runs, running } = await api("/api/runs");
  view.runId = running || runs.at(-1)?.id || null;
  if (running) {
    view.running = running;
    view.clock = { at: Date.now(), elapsed: 0 };
    startPolling();
  }
  await render();
}

init();
