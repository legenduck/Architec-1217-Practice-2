// 화면 조각들이 함께 쓰는 작은 도구.

export const $ = (selector, root = document) => root.querySelector(selector);

/** 요소를 만든다. 내용은 항상 글자로 넣는다(HTML로 해석하지 않는다). */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value == null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "style") Object.assign(node.style, value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

/** 화면 글의 강조 표시를 요소로 바꾼다: **굵게**, __밑줄__. 그 밖의 글자는 그대로 글자로 넣는다. */
export function rich(text) {
  const nodes = [];
  let last = 0;
  for (const match of String(text).matchAll(/\*\*([^*]+)\*\*|__([^_]+)__/g)) {
    if (match.index > last) nodes.push(text.slice(last, match.index));
    nodes.push(match[1] !== undefined ? el("strong", { text: match[1] }) : el("u", { text: match[2] }));
    last = match.index + match[0].length;
  }
  if (last < text.length) nodes.push(text.slice(last));
  return nodes;
}

export const num = (value) => (value == null ? "–" : Number(value).toLocaleString("ko-KR"));

export function duration(seconds) {
  if (seconds == null) return "–";
  const total = Math.round(seconds);
  const minutes = Math.floor(total / 60);
  return minutes ? `${minutes}분 ${total % 60}초` : `${total}초`;
}

export function percent(ratio) {
  const value = Math.round(ratio * 1000) / 10;
  return `${value > 0 ? "+" : ""}${value}%`;
}

/** 서버에 요청한다. 실패하면 서버가 준 이유를 담아 던진다. */
export async function api(path, { method = "GET", body } = {}) {
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new Error("실습 사이트 서버에 연결할 수 없습니다. 시작 창이 닫히지 않았는지 확인하세요.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `요청이 실패했습니다 (${response.status}).`);
  return data;
}

export const baseName = (path) => path.split("/").pop();
export const folderOf = (path) => (path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "");

// 계기판 지표의 설명. 지표 이름 옆 동그라미(i)에 마우스를 올리거나 키보드로 가면 보인다(실습 1과 같은 방식).
// 실행 화면과 결과 화면이 같은 이름의 지표에 같은 설명을 쓴다. 문장은 사용자 확정(2026-12-16).
export const GAUGE_HELP = {
  "최종 채점": "모든 작업이 완료된 후의 코드를 히든 테스트 270개로 채점한 결과입니다. 작업이 도중에 실패하여 중단된 경우에는 해당 시점까지의 코드로 채점합니다.",
  "누적 환산 비용": "토큰 사용량을 OpenAI API 요금으로 환산하였을 때의 비용입니다. 작업별로 선택한 모델의 요금을 기준으로 계산합니다.",
  "경과 시간": "첫 작업을 시작한 시점부터 최종 채점이 완료될 때까지 소요된 시간입니다.",
  "완료 작업": "전체 작업 중 완료된 작업의 수입니다. 작업은 위에서부터 순서대로 수행됩니다.",
  "모델 호출": "Codex가 모델을 호출한 횟수입니다. Codex는 모델의 응답에 따라 명령을 실행하고, 그 결과를 포함하여 모델을 다시 호출합니다.",
  "cache hit": "전체 입력 중 이전 호출과 동일하여 재사용된 입력의 비율입니다. 재사용된 입력에는 더 낮은 요금이 적용됩니다.",
};

let helpCount = 0;

/** 계기판 한 칸의 이름 줄과 설명 상자. 설명이 없는 지표는 이름만 돌려준다. */
export function gaugeLabel(label) {
  const help = GAUGE_HELP[label];
  const name = el("span", { class: "name", text: label });
  if (!help) return [el("div", { class: "k" }, name), null];
  const id = `gauge-help-${++helpCount}`;
  const icon = el("span", { class: "help", tabindex: "0", role: "button", "aria-label": `${label} 설명`, "aria-describedby": id, text: "i" });
  return [el("div", { class: "k" }, name, icon), el("div", { class: "tip", id, role: "tooltip", text: help })];
}
