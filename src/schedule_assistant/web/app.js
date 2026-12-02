const view = document.querySelector("#view");
const banner = document.querySelector("#banner");
const modeButtons = [...document.querySelectorAll("#modes button")];
const clockPark = document.querySelector("#clock-park");
const clock = document.querySelector("#clock");
const clockWait = document.querySelector("#clock-wait");

let board = null;
let mode = "day";
let selected = null;
let anchorMs = 0;
let anchorPerf = 0;
let shownDigits = "";
let reloadDate = "";
let loading = false;
let idleTimer = 0;

buildClock();

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function buildClock() {
  clock.replaceChildren();
  ["h", "h", ":", "m", "m", ":", "s", "s"].forEach((part) => {
    if (part === ":") {
      const colon = document.createElement("span");
      colon.className = "colon";
      colon.textContent = ":";
      clock.appendChild(colon);
      return;
    }
    const digit = document.createElement("span");
    digit.className = "digit";
    const frame = document.createElement("span");
    frame.className = "window";
    const strip = document.createElement("span");
    strip.className = "strip";
    const face = document.createElement("span");
    face.className = "face";
    face.textContent = "0";
    strip.appendChild(face);
    frame.appendChild(strip);
    digit.appendChild(frame);
    clock.appendChild(digit);
  });
}

function setDigit(digit, next) {
  const strip = digit.querySelector(".strip");
  const current = strip.querySelector(".face:last-child");
  if (!current || current.textContent === next) return;
  const incoming = document.createElement("span");
  incoming.className = "face";
  incoming.textContent = next;
  strip.appendChild(incoming);
  strip.style.transition = "none";
  strip.style.transform = "translateY(0)";
  void strip.offsetWidth;
  strip.style.transition = "transform 200ms ease";
  strip.style.transform = "translateY(-50%)";
  let finished = false;
  const finish = () => {
    if (finished) return;
    finished = true;
    strip.removeEventListener("transitionend", finish);
    if (current.parentNode === strip) current.remove();
    strip.style.transition = "none";
    strip.style.transform = "translateY(0)";
  };
  strip.addEventListener("transitionend", finish);
  setTimeout(finish, 240);
}

function beijingParts() {
  const current = new Date(anchorMs + (performance.now() - anchorPerf));
  const map = {};
  new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  })
    .formatToParts(current)
    .forEach((part) => {
      map[part.type] = part.value;
    });
  if (map.hour === "24") map.hour = "00";
  return map;
}

function beijingDate(parts) {
  return `${parts.year}-${parts.month}-${parts.day}`;
}

function parkClock() {
  clockPark.append(clock, clockWait);
}

function mountClock(synced) {
  const slot = document.querySelector("#clock-slot");
  if (!slot) return;
  slot.replaceWith(synced ? clock : clockWait);
}

function paintClock() {
  if (!board || !board.timeSynced || !board.now || mode !== "day" || !clock.isConnected || clock.parentElement === clockPark) {
    return;
  }
  const parts = beijingParts();
  const text = `${parts.hour}${parts.minute}${parts.second}`;
  if (text !== shownDigits) {
    shownDigits = text;
    const digits = clock.querySelectorAll(".digit");
    [...text].forEach((glyph, index) => setDigit(digits[index], glyph));
  }
  const date = beijingDate(parts);
  if (board.day && board.day.date && date !== board.day.date && date !== reloadDate && !loading) {
    reloadDate = date;
    load();
  }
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
        <div id="clock-slot"></div>
        <p class="solar">${escapeHtml(day.date)} ${escapeHtml(day.weekday)}</p>
        <p class="lunar">${escapeHtml(day.lunar || "")} <span class="holiday">${escapeHtml(day.holiday || "")}</span></p>
        <p class="meta">${escapeHtml(showAmbient ? board.day.weather : "")}</p>
        <div class="quota">
          <span>本周已用<b>${escapeHtml(quota.used)}</b></span>
          <span>下次重置<b>${escapeHtml(quota.reset)}</b></span>
          <span>本月额外用量<b>${escapeHtml(quota.extra)}</b></span>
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
  parkClock();
  modeButtons.forEach((button) => button.classList.toggle("on", button.dataset.mode === mode));
  if (board.database && board.database !== "ok") {
    banner.hidden = false;
    banner.textContent = "数据库未连接，画面可能是上一次的内容";
  } else {
    banner.hidden = true;
  }
  if (!board.day || !board.day.date) {
    view.innerHTML = `<div id="clock-slot"></div>`;
    mountClock(false);
    return;
  }
  if (mode === "week") renderWeek();
  else if (mode === "month") renderMonth();
  else {
    renderDay();
    mountClock(Boolean(board.timeSynced && board.now));
    paintClock();
  }
}

async function load() {
  if (loading) return;
  loading = true;
  try {
    const response = await fetch("/api/board", { cache: "no-store" });
    board = await response.json();
    if (board.timeSynced && board.now) {
      anchorMs = Date.parse(board.now);
      anchorPerf = performance.now();
      shownDigits = "";
      const parts = beijingParts();
      if (board.day && beijingDate(parts) === board.day.date) reloadDate = "";
    }
    if (!selected && board.day && board.day.date) selected = board.day.date;
    render();
  } finally {
    loading = false;
  }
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

setInterval(paintClock, 200);

load();
setInterval(load, 60000);
poke();
