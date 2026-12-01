const view = document.querySelector("#view");
const banner = document.querySelector("#banner");
const modeButtons = [...document.querySelectorAll("#modes button")];

let board = null;
let mode = "day";
let selected = null;
let serverAt = Date.now();
let fetchedAt = Date.now();
let idleTimer = 0;

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function clockText() {
  const current = new Date(serverAt + (Date.now() - fetchedAt));
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(current);
}

function findDay(date) {
  if (!board) return null;
  if (board.day.date === date) return board.day;
  const week = board.week.days.find((day) => day.date === date);
  if (week) return week;
  return board.month.cells.find((day) => day.date === date) || board.day;
}

function itemsHtml(items, withTime) {
  if (!items.length) return `<p class="quiet">没有</p>`;
  return `<div class="list">${items
    .map((item) => {
      const time = withTime && item.time ? `<time>${escapeHtml(item.time)}</time>` : "";
      return `<button class="item" type="button" data-id="${escapeHtml(item.id)}"><span>${escapeHtml(item.title)}</span>${time}</button>`;
    })
    .join("")}</div>`;
}

function renderDay() {
  const day = findDay(selected || board.day.date);
  const showAmbient = day.date === board.day.date;
  const quota = board.day.quota;
  const overdue = showAmbient ? board.day.overdue : { count: 0, items: [] };
  const overdueHtml =
    overdue.count > 0
      ? `<p class="overdue">逾期 ${overdue.count} 件</p>${itemsHtml(overdue.items, true)}`
      : "";
  view.innerHTML = `
    <div class="day">
      <div>
        <p class="clock" id="clock">${clockText()}</p>
        <p class="solar">${escapeHtml(day.date)} ${escapeHtml(day.weekday)}</p>
        <p class="lunar">${escapeHtml(day.lunar || "")} <span class="holiday">${escapeHtml(day.holiday || "")}</span></p>
        <p class="meta">${escapeHtml(showAmbient ? board.day.weather : "")}</p>
        <div class="quota">
          <span>本周已用<b>${escapeHtml(quota.used)}</b></span>
          <span>下次重置<b>${escapeHtml(quota.reset)}</b></span>
          <span>预付余额<b>${escapeHtml(quota.credit)}</b></span>
        </div>
        ${(day.pins || []).map((pin) => `<p>${escapeHtml(pin)}</p>`).join("")}
        ${overdueHtml}
      </div>
      <div class="columns">
        <section><h2>日程</h2>${itemsHtml(day.schedule || [], true)}</section>
        <section><h2>待办</h2>${itemsHtml(day.todos || [], false)}</section>
      </div>
    </div>`;
}

function renderWeek() {
  const heads = board.week.days
    .map((day) => `<span>${escapeHtml(day.weekday.slice(2))}</span>`)
    .join("");
  const cells = board.week.days
    .map((day) => {
      const lines = (day.items || [])
        .map((item) => `<li>${item.time ? escapeHtml(item.time) + " " : ""}${escapeHtml(item.title)}</li>`)
        .join("");
      const more = day.more ? `<li>还有 ${day.more} 件</li>` : "";
      return `<button type="button" class="cell ${day.kind} ${day.isToday ? "today" : ""}" data-date="${day.date}">
        <div class="num">${day.day}</div>
        <div class="sub">${escapeHtml(day.lunar || "")} ${escapeHtml(day.holiday || "")}</div>
        <ul>${lines}${more}</ul>
      </button>`;
    })
    .join("");
  view.innerHTML = `<div class="week"><div class="heads">${heads}</div><div class="week-grid">${cells}</div></div>`;
}

function renderMonth() {
  const heads = board.month.weekdays.map((name) => `<span>${name}</span>`).join("");
  const cells = board.month.cells
    .map((day) => {
      const pins = (day.pins || []).map((pin) => `<li>${escapeHtml(pin)}</li>`).join("");
      return `<button type="button" class="cell ${day.kind} ${day.isToday ? "today" : ""} ${day.inMonth ? "" : "out"}" data-date="${day.date}">
        <div class="num">${day.day}</div>
        <div class="sub">${escapeHtml(day.lunar || "")} ${escapeHtml(day.holiday || "")}</div>
        <ul>${pins}</ul>
      </button>`;
    })
    .join("");
  view.innerHTML = `<div class="month"><div class="heads">${heads}</div><div class="month-grid">${cells}</div></div>`;
}

function render() {
  if (!board) return;
  modeButtons.forEach((button) => button.classList.toggle("on", button.dataset.mode === mode));
  if (board.database && board.database !== "ok") {
    banner.hidden = false;
    banner.textContent = "数据库未连接，画面可能是上一次的内容";
  } else {
    banner.hidden = true;
  }
  if (mode === "week") renderWeek();
  else if (mode === "month") renderMonth();
  else renderDay();
}

async function load() {
  const response = await fetch("/api/board", { cache: "no-store" });
  board = await response.json();
  serverAt = Date.parse(board.now);
  fetchedAt = Date.now();
  if (!selected) selected = board.day.date;
  render();
}

async function complete(id) {
  if (!id) return;
  await fetch(`/api/tasks/${encodeURIComponent(id)}/done`, { method: "POST" });
  await load();
}

function setMode(next) {
  mode = next;
  if (next === "day" && board) selected = selected || board.day.date;
  render();
}

function poke() {
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => {
    if (!board) return;
    mode = "day";
    selected = board.day.date;
    render();
  }, 3 * 60 * 1000);
}

modeButtons.forEach((button) => {
  button.addEventListener("click", () => {
    poke();
    if (button.dataset.mode === "day" && board) selected = board.day.date;
    setMode(button.dataset.mode);
  });
});

view.addEventListener("click", (event) => {
  poke();
  const item = event.target.closest(".item");
  if (item) {
    complete(item.dataset.id);
    return;
  }
  const cell = event.target.closest("[data-date]");
  if (cell) {
    selected = cell.dataset.date;
    setMode("day");
  }
});

["pointerdown", "keydown"].forEach((name) => document.addEventListener(name, poke));

setInterval(() => {
  const clock = document.querySelector("#clock");
  if (clock) clock.textContent = clockText();
}, 1000);

load();
setInterval(load, 60000);
poke();
