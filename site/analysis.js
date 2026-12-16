// 결과 화면의 로그 분석: 끝난 실행의 기록을 Codex가 읽고, 수강생의 질문에 답한다(runner/log_analysis.py).
// 결과 본문의 오른쪽 칸(누적 비교) 자리에 대화 칸을 띄운다. 위의 주요 지표와 왼쪽의 "이번 실행"을 보면서 물을 수 있다.
// 질문을 보내면 서버는 바로 돌아오고, 답은 0.7초마다 물어서 받는다(실행 화면이 진행을 받는 것과 같은 방식).
// Codex가 멈추거나 종료되어도 이 칸만 실패로 보이고, 사이트의 나머지는 그대로 동작한다.
// 지침은 서버가 Codex에 따로 넘긴다(prompts/log-analysis.md). 이 칸에는 수강생의 질문과 Codex의 답만 보인다.
// 대화는 서버가 실행마다 순번을 붙여 저장한다. "이전 대화 불러오기"로 저장해 둔 대화 하나를 지금 대화에 넣을 수 있다:
// 그 대화의 질문과 답의 글이 메시지 하나로 Codex에 전해지고, 이 칸에는 "불러왔습니다" 한 줄로 접혀 보인다.

import { renderMarkdown } from "./markdown.js";
import { $, api, duration, el } from "./util.js";

const POLL_MS = 700;
// 처음 열었을 때 보여 주는 질문의 예. 누르면 그대로 보낸다.
const EXAMPLES = [
  "시간이 가장 오래 걸린 작업과 그 이유를 알려 주세요.",
  "최종 채점에서 틀린 테스트는 어떤 기능과 관련됩니까?",
  "계획 문서의 내용이 구현에 어떻게 반영되었는지 알려 주세요.",
];
const INTRO = [
  "이 실행의 기록을 Codex가 읽고 질문에 답변합니다. 작업 설계, 작업별 요청문과 Codex의 수행 기록, 산출물, 테스트 결과, 최종 코드를 참고합니다.",
  "히든 테스트의 입력과 기대 출력은 제공되지 않습니다.",
];
// 시작할 때의 확인에서 이 PC의 Codex로는 대화 칸을 쓸 수 없다고 나온 경우에 보여 주는 안내. 실습은 그대로 진행한다.
const UNAVAILABLE = "이 PC의 Codex에서는 로그 분석 대화를 사용할 수 없습니다. 실습은 그대로 진행하실 수 있습니다.";
const UPDATE_HINT = "대화 칸을 사용하시려면 Codex CLI를 최신 버전으로 업데이트한 뒤 start.bat을 다시 실행해 주세요.";
const effortName = (effort) => effort.charAt(0).toUpperCase() + effort.slice(1);

/** 대화의 메시지 하나를 그린다. open은 펼쳐 둔 접힌 칸의 번호들이다. */
function message(item, index, open) {
  if (item.role === "user" && item.imported) {
    // 불러온 대화: 한 줄로 알리고, 넣은 글은 접어 둔다.
    return el("div", { class: "chat-msg imported" },
      el("p", { text: `${item.imported.label}를 불러왔습니다. (질문 ${item.imported.questions}개)` }),
      el("details", { class: "fold", "data-index": index, open: open.has(String(index)) }, el("summary", { text: "불러온 내용 보기" }), el("pre", { text: item.text })));
  }
  if (item.role === "user") return el("div", { class: "chat-msg user", text: item.text });
  const node = el("div", { class: "chat-msg codex" });
  if (item.text) node.append(renderMarkdown(item.text));
  if (item.commands.length) {
    node.append(el("details", { class: "fold", "data-index": index, open: open.has(String(index)) },
      el("summary", { text: `실행한 명령 ${item.commands.length}개` }),
      el("ul", { class: "chat-commands" }, item.commands.map((command) =>
        el("li", { class: command.exit_code ? "failed" : "" }, el("code", { text: command.command }), command.exit_code ? el("small", { text: `종료 코드 ${command.exit_code}` }) : null)))));
  }
  if (!item.done) node.append(el("p", { class: "chat-wait", text: item.running ? "기록을 읽고 있습니다." : item.text ? "답변을 작성하고 있습니다." : "답변을 준비하고 있습니다." }));
  if (item.error) node.append(el("p", { class: "chat-error", text: item.error }));
  return node;
}

// 튜토리얼이 쓴다: 미리 받아 둔 대화(tutorial-record.js)를 대화 칸에 그대로 보여 준다(사용자 지시 2026-12-16).
// 결과 화면이 사전 실행 기록을 보여 주는 것과 같은 방식이다: 서버에 묻지 않고 Codex도 띄우지 않는다.
// 안내하는 동안에는 뒤의 화면을 누를 수 없어(tour.js) 질문은 보낼 수 없다. 로그 분석이 없는 데모 사이트에서도 보인다.
let recordMeta = null; // 고정 대화를 보여 주기 전의 머리글(모델 표시). 보여 주는 중이 아니면 null

export function showRecord({ model, effort, messages }) {
  if (recordMeta === null) recordMeta = $("#analysis-meta").textContent;
  $("#analysis-meta").textContent = `${model} · ${effortName(effort)}`;
  $("#analysis-saved").hidden = true;
  $("#analysis-status").textContent = "";
  $("#analysis-status").classList.remove("bad");
  $("#analysis-log").replaceChildren(...messages.map((item, index) => message(item, index, new Set())));
  $("#analysis").hidden = false;
  $("#analysis-log").scrollTop = 0;
  $("#analysis-open").setAttribute("aria-expanded", "true");
}

/** 고정 대화를 치운다. 보여 주는 중이 아니면 아무것도 하지 않는다. */
export function hideRecord() {
  if (recordMeta === null) return;
  $("#analysis").hidden = true;
  $("#analysis-open").setAttribute("aria-expanded", "false");
  $("#analysis-log").replaceChildren();
  $("#analysis-meta").textContent = recordMeta;
  recordMeta = null;
}

export function createAnalysis(state) {
  const box = $("#analysis");
  const log = $("#analysis-log");
  const status = $("#analysis-status");
  const input = $("#analysis-input");
  const send = $("#analysis-send");
  const opener = $("#analysis-open");
  const loader = $("#analysis-load");
  const saved = $("#analysis-saved");
  let runId = null;
  let timer = null;
  let asking = false; // 요청을 보내고 서버의 응답을 기다리는 중
  let shot = { state: "none", error: "", messages: [] };
  let drawn = "";

  $("#analysis-meta").textContent = `${state.analysis.model} · ${effortName(state.analysis.effort)}`;

  const address = () => `/api/runs/${runId}/analysis`;
  /** 답을 쓰고 있는 중인가(준비 중에 보낸 질문도 포함한다). */
  const waiting = () => shot.messages.some((message) => message.role === "assistant" && !message.done);
  const canSend = () => !asking && !waiting() && shot.state !== "failed";

  function draw() {
    // 대화: 바뀐 때만 다시 그린다. 펼쳐 둔 명령 목록과 스크롤 위치는 지킨다.
    const key = JSON.stringify(shot.messages.map((item) => [item.role, item.text, item.commands?.length, item.done, item.error, item.running ? 1 : 0, item.imported?.label]));
    if (key !== drawn) {
      drawn = key;
      const open = new Set([...log.querySelectorAll("details[open]")].map((node) => node.dataset.index));
      const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
      if (shot.messages.length) log.replaceChildren(...shot.messages.map((item, index) => message(item, index, open)));
      else {
        log.replaceChildren(el("div", { class: "chat-intro" },
          INTRO.map((text) => el("p", { text })),
          el("p", { class: "chat-examples-title", text: "질문 예시" }),
          el("div", { class: "chat-examples" }, EXAMPLES.map((text) => el("button", { type: "button", text, onclick: () => ask(text) })))));
      }
      if (atBottom) log.scrollTop = log.scrollHeight;
    }
    // 아래 줄: 지금 상태
    const answer = shot.messages.find((item) => item.role === "assistant" && !item.done);
    status.classList.toggle("bad", shot.state === "failed");
    if (shot.state === "failed") status.textContent = `${shot.error} ‘새 대화’를 눌러 다시 시작해 주세요.`;
    else if (shot.state === "starting") status.textContent = "Codex를 준비하고 있습니다.";
    else if (answer) status.textContent = `답변을 작성하고 있습니다. (${duration(answer.seconds)})`;
    else status.textContent = "";
    controls();
  }

  /** 보낼 수 있는 때에만 전송 버튼과 질문 예시를 켠다. */
  function controls() {
    send.disabled = !canSend();
    for (const button of log.querySelectorAll(".chat-examples button")) button.disabled = !canSend();
    for (const button of saved.querySelectorAll("button")) button.disabled = !canSend();
  }

  function schedule() {
    clearTimeout(timer);
    if (box.hidden || !runId) return;
    if (shot.state === "starting" || waiting()) timer = setTimeout(poll, POLL_MS);
  }

  async function poll() {
    if (box.hidden || !runId) return;
    const id = runId;
    try {
      const next = await api(address());
      if (id !== runId) return;
      shot = next;
    } catch (error) {
      shot = { ...shot, state: "failed", error: error.message };
    }
    draw();
    schedule();
  }

  /** 서버에 요청하고 그 결과로 화면을 맞춘다. text가 없으면 대화만 연다(Codex를 미리 띄운다). */
  async function request(path, body) {
    asking = true;
    draw();
    const id = runId;
    try {
      const next = await api(path, { method: "POST", body });
      if (id === runId && next.messages) shot = next;
      return true;
    } catch (error) {
      if (id === runId) {
        status.classList.add("bad");
        status.textContent = error.message;
      }
      return false;
    } finally {
      asking = false;
      if (id === runId) {
        controls();
        schedule();
      }
    }
  }

  async function ask(text) {
    text = text.trim();
    if (!text || !canSend()) return;
    if (await request(address(), { text })) {
      input.value = "";
      draw();
      log.scrollTop = log.scrollHeight;
    }
    input.focus();
  }

  /** 저장해 둔 대화의 목록을 펼치거나 접는다. 하나를 누르면 지금 대화에 넣는다. */
  function hideSaved() {
    saved.hidden = true;
    loader.setAttribute("aria-expanded", "false");
  }

  async function toggleSaved() {
    if (!saved.hidden) return hideSaved();
    saved.hidden = false;
    loader.setAttribute("aria-expanded", "true");
    saved.replaceChildren(el("p", { class: "chat-saved-note", text: "저장된 대화를 확인하고 있습니다." }));
    try {
      const { sessions } = await api("/api/analysis/sessions");
      if (!sessions.length) {
        saved.replaceChildren(el("p", { class: "chat-saved-note", text: "저장된 대화가 없습니다. 질문을 한 번 이상 한 대화는 자동으로 저장됩니다." }));
        return;
      }
      saved.replaceChildren(
        el("p", { class: "chat-saved-note", text: "불러올 대화를 선택해 주세요. 선택한 대화의 질문과 답변이 지금 대화에 전달됩니다." }),
        ...sessions.map((item) => el("button", { type: "button", onclick: () => load(item) },
          el("b", { text: item.label }), el("small", { text: `질문 ${item.questions}개` }), el("span", { text: item.first }))));
      controls();
    } catch (error) {
      saved.replaceChildren(el("p", { class: "chat-saved-note bad", text: error.message }));
    }
  }

  async function load(item) {
    if (!canSend()) return;
    hideSaved();
    if (await request(`${address()}/import`, { run: item.run, number: item.number })) {
      draw();
      log.scrollTop = log.scrollHeight;
    }
    input.focus();
  }

  /** 대화 칸을 쓸 수 없는 PC: 이유와, 대신 할 수 있는 것(Codex 업데이트, cmd 창)을 보여 준다. Codex는 띄우지 않는다. */
  function showUnavailable(id) {
    box.hidden = false;
    opener.setAttribute("aria-expanded", "true");
    for (const control of [input, send, loader, $("#analysis-new")]) control.disabled = true;
    status.textContent = "";
    log.replaceChildren(el("div", { class: "chat-intro" },
      el("p", { text: UNAVAILABLE }),
      state.analysis.chat_problem ? el("p", { class: "chat-problem", text: state.analysis.chat_problem }) : null,
      state.analysis.window ? el("p", { text: "로그 분석은 새 창에서 Codex를 열어 이용하실 수 있습니다." }) : null,
      state.analysis.window ? el("div", { class: "chat-examples" }, el("button", {
        type: "button",
        text: "cmd 창에서 Codex 열기",
        onclick: () => api(`/api/runs/${id}/analysis/window`, { method: "POST", body: {} }).catch((error) => alert(error.message)),
      })) : null,
      el("p", { text: UPDATE_HINT })));
  }

  /** 이 실행의 분석 대화를 연다. 같은 실행의 대화가 열려 있으면 이어서 쓴다. */
  async function open(id) {
    if (!state.analysis.chat) return showUnavailable(id);
    if (runId !== id) {
      runId = id;
      shot = { state: "none", error: "", messages: [] };
      drawn = "";
    }
    box.hidden = false;
    opener.setAttribute("aria-expanded", "true");
    drawn = ""; // 튜토리얼이 이 칸에 고정 대화를 그렸다가 지웠을 수 있어, 열 때는 늘 다시 그린다
    draw();
    input.focus();
    if (await request(address(), {})) draw();
  }

  function hide() {
    box.hidden = true;
    opener.setAttribute("aria-expanded", "false");
    hideSaved();
    clearTimeout(timer);
  }

  /** 대화를 끝내고(Codex도 끝난다) 같은 실행으로 새로 연다. */
  async function restart() {
    if (!runId || asking) return;
    hideSaved();
    clearTimeout(timer);
    await request(`${address()}/close`, {});
    shot = { state: "none", error: "", messages: [] };
    drawn = "";
    draw();
    if (await request(address(), {})) draw();
    input.focus();
  }

  $("#analysis-form").addEventListener("submit", (event) => {
    event.preventDefault();
    ask(input.value);
  });
  // Enter로 보내고, Shift+Enter로 줄을 바꾼다. 한글을 조합하는 중의 Enter는 보내지 않는다.
  input.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    ask(input.value);
  });
  $("#analysis-new").addEventListener("click", restart);
  loader.addEventListener("click", toggleSaved);
  $("#analysis-close").addEventListener("click", hide);

  return { open, hide };
}
