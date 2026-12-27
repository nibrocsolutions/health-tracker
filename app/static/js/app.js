const FEELINGS = [
  ["great", "Great"],
  ["good", "Good"],
  ["okay", "Okay"],
  ["low", "Low"],
  ["rough", "Rough"],
];

const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const WEEKDAYS_SHORT = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

const state = {
  people: [],
  personId: null,
  tab: "calendar",
  date: "",
  day: null,
  marks: {},
  progress: null,
  advent: null,
  race: null,
  journey: null,
  guest: null,
  guestDate: "",
  admin: null,
  sheet: null,
  confirm: null,
  error: "",
  notice: "",
  shareUrl: "",
  shareIds: [],
  shareRequest: 0,
  shareCopied: false,
  busy: false,
  scrollPending: false,
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function feelingLabel(value) {
  const match = FEELINGS.find((item) => item[0] === value);
  return match ? match[1] : "";
}

function kindLabel(value) {
  if (value === "weights") return "Weights";
  if (value === "cardio") return "Cardio";
  return value;
}

function isoFromParts(year, monthIndex, day) {
  return `${year}-${String(monthIndex + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

function isoFromDate(date) {
  return isoFromParts(date.getFullYear(), date.getMonth(), date.getDate());
}

function todayISO() {
  return isoFromDate(new Date());
}

function parseISODate(iso) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const date = new Date(year, month - 1, day);
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null;
  return date;
}

function shiftDay(iso, delta) {
  const date = parseISODate(iso) || new Date();
  date.setDate(date.getDate() + delta);
  return isoFromDate(date);
}

function shiftMonth(iso, delta) {
  const date = parseISODate(iso) || new Date();
  const target = new Date(date.getFullYear(), date.getMonth() + delta, 1);
  const last = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate();
  return isoFromParts(target.getFullYear(), target.getMonth(), Math.min(date.getDate(), last));
}

function monthCells(anchor) {
  const first = new Date(anchor.getFullYear(), anchor.getMonth(), 1);
  const start = new Date(first);
  start.setDate(1 - first.getDay());
  const cells = [];
  for (let index = 0; index < 42; index += 1) {
    const day = new Date(start);
    day.setDate(start.getDate() + index);
    cells.push(day);
  }
  return cells;
}

function localStamp(date) {
  const pad = (value) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function shortDate(iso) {
  const date = parseISODate(iso);
  if (!date) return iso;
  return `${WEEKDAYS_SHORT[date.getDay()]}, ${MONTHS[date.getMonth()].slice(0, 3)} ${date.getDate()}`;
}

function longDate(iso) {
  const date = parseISODate(iso);
  if (!date) return iso;
  return `${WEEKDAYS[date.getDay()]}, ${MONTHS[date.getMonth()]} ${date.getDate()}, ${date.getFullYear()}`;
}

function monthTitle(iso) {
  const date = parseISODate(iso);
  if (!date) return "";
  return `${MONTHS[date.getMonth()]} ${date.getFullYear()}`;
}

function me() {
  return state.people.find((person) => person.id === state.personId) || null;
}

function setPerson(id) {
  state.personId = id;
  state.shareUrl = "";
  localStorage.setItem("healthPersonId", String(id));
  document.cookie = `daily_person=${id}; Path=/; Max-Age=31536000; SameSite=Lax`;
}

function clearPerson() {
  state.personId = null;
  state.day = null;
  state.shareUrl = "";
  localStorage.removeItem("healthPersonId");
  document.cookie = "daily_person=; Path=/; Max-Age=0; SameSite=Lax";
}

function isAdmin() {
  return location.pathname === "/admin" || location.pathname === "/admin/";
}

function dayPath() {
  return `/api/days/${state.personId}/${state.date}`;
}

async function api(path, options = {}) {
  const opts = { method: options.method || "GET", headers: {} };
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeout || 12000);
  opts.signal = controller.signal;
  if (options.body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(options.body);
  }
  let response;
  try {
    response = await fetch(path, opts);
  } catch (err) {
    throw new Error("That didn't go through. Try again.");
  } finally {
    clearTimeout(timer);
  }
  if (!response.ok) {
    let detail = "Something went wrong.";
    try {
      const payload = await response.json();
      detail = payload.detail || detail;
      if (Array.isArray(detail)) {
        detail = detail.map((item) => item.msg || "").filter(Boolean).join(" ");
      }
    } catch (err) {
      detail = "Something went wrong.";
    }
    throw new Error(typeof detail === "string" ? detail : "Something went wrong.");
  }
  if (response.status === 204) return null;
  return response.json();
}

function setBusy(on) {
  state.busy = on;
  document.body.classList.toggle("busy", on);
}

function showNotice(message) {
  state.notice = message;
  state.error = "";
  let banner = document.querySelector("#app .banner.good");
  document.querySelectorAll("#app .banner.bad").forEach((node) => node.remove());
  if (!banner) {
    banner = document.createElement("p");
    banner.className = "banner good";
    const top = document.querySelector("#app .top");
    if (top) top.insertAdjacentElement("afterend", banner);
    else document.getElementById("app").prepend(banner);
  }
  banner.textContent = message;
}

function showError(message) {
  state.error = message;
  state.notice = "";
  document.querySelectorAll("#app .banner.good").forEach((node) => node.remove());
  let banner = document.querySelector("#app .banner.bad");
  if (!banner) {
    banner = document.createElement("p");
    banner.className = "banner bad";
    banner.setAttribute("role", "alert");
    const top = document.querySelector("#app .top");
    if (top) top.insertAdjacentElement("afterend", banner);
    else document.getElementById("app").prepend(banner);
  }
  banner.textContent = message;
}

function clearBanners() {
  state.error = "";
  state.notice = "";
  document.querySelectorAll("#app .banner").forEach((node) => node.remove());
}

function storedScalars(overrides = {}) {
  const day = state.day || {};
  return {
    feeling: day.feeling || "",
    notes: day.notes || "",
    weight_lb: day.weight_lb ?? null,
    systolic: day.systolic ?? null,
    diastolic: day.diastolic ?? null,
    pulse: day.pulse ?? null,
    water_glasses: day.water_glasses ?? null,
    sleep_hours: day.sleep_hours ?? null,
    ...overrides,
  };
}

function notesValue() {
  const notes = document.querySelector("#app [name=notes]");
  return notes ? notes.value : (state.day && state.day.notes) || "";
}

function readNumber(data, name) {
  const raw = String(data.get(name) ?? "").trim();
  if (!raw) return null;
  const value = Number(raw);
  if (!Number.isFinite(value)) throw new Error("Use numbers for weight and blood pressure.");
  return value;
}

function readWhole(data, name, label) {
  const value = readNumber(data, name);
  if (value == null) return null;
  if (!Number.isInteger(value)) throw new Error(`${label} should be a whole number.`);
  return value;
}

function glassLabel(count) {
  const glasses = Number(count) || 0;
  return glasses === 1 ? "1 glass" : `${glasses} glasses`;
}

function formatHours(count) {
  const hours = Math.round((Number(count) || 0) * 2) / 2;
  return Number.isInteger(hours) ? String(hours) : hours.toFixed(1);
}

function hourLabel(count) {
  const text = formatHours(count);
  return text === "1" ? "1 hour" : `${text} hours`;
}

function statusText(day) {
  if (!day || !day.id) return "";
  const parts = [];
  const meals = (day.meals || []).filter((meal) => meal.protein || meal.side).length;
  if (meals) parts.push(`${meals} of 6 meals`);
  const minutes = (day.workouts || []).reduce((sum, item) => sum + Number(item.minutes || 0), 0);
  if (minutes) parts.push(`${formatWorkoutMinutes(minutes)} min`);
  if (day.weight_lb != null) parts.push(`${day.weight_lb} lb`);
  if (day.systolic != null) parts.push(`${day.systolic}/${day.diastolic}`);
  if (day.water_glasses) parts.push(glassLabel(day.water_glasses));
  if (day.sleep_hours) parts.push(hourLabel(day.sleep_hours));
  if (day.feeling) parts.push(feelingLabel(day.feeling));
  if (!parts.length && day.notes) parts.push("Note saved");
  return parts.join(" · ");
}

function remember(day, what) {
  state.day = day;
  const status = document.getElementById("status");
  if (status) status.textContent = statusText(day);
  const intro = document.getElementById("intro");
  if (intro) intro.hidden = Boolean(day.id);
  if (what === "feeling") paintFeelings(day.feeling || "");
  if (what === "water" || what === "counts") paintWater(day.water_glasses || 0);
  if (what === "sleep") {
    const input = document.querySelector("#sleep [name=sleep_hours]");
    if (input) input.value = day.sleep_hours ? formatHours(day.sleep_hours) : "";
  }
  if (what === "notes" || what === "body") {
    const notes = document.querySelector("#app [name=notes]");
    if (notes && document.activeElement !== notes) notes.value = day.notes || "";
  }
  if (what === "body") {
    const fields = [
      ["weight_lb", day.weight_lb],
      ["systolic", day.systolic],
      ["diastolic", day.diastolic],
      ["pulse", day.pulse],
    ];
    fields.forEach(([name, value]) => {
      const input = document.querySelector(`#app [name="${name}"]`);
      if (input) input.value = value == null ? "" : String(value);
    });
  }
  if (what === "meals") {
    day.meals.forEach((meal) => {
      const row = document.querySelector(`.meal[data-slot="${meal.slot}"]`);
      if (!row) return;
      row.classList.toggle("filled", Boolean(meal.protein || meal.side));
      const protein = row.querySelector("[name^=protein]");
      const side = row.querySelector("[name^=side]");
      if (protein) protein.value = meal.protein;
      if (side) side.value = meal.side;
    });
  }
  if (what === "workouts") {
    const list = document.getElementById("workout-list");
    if (list) list.innerHTML = workoutItems(day);
    const note = document.querySelector("#workout-form [name=notes]");
    if (note) note.value = "";
  }
}

function paintFeelings(feeling) {
  document.querySelectorAll("[data-act=feeling]").forEach((button) => {
    const on = button.dataset.feeling === feeling;
    button.classList.toggle("on", on);
    button.setAttribute("aria-pressed", on ? "true" : "false");
  });
}

function paintWater(count) {
  const shown = Number(count) || 0;
  const value = document.querySelector("[data-water-count]");
  if (value) value.textContent = String(shown);
  const less = document.querySelector("[data-act=water][data-delta='-1']");
  const more = document.querySelector("[data-act=water][data-delta='1']");
  if (less) less.disabled = shown <= 0;
  if (more) more.disabled = shown >= 40;
}

function readShown(selector, fallback) {
  const node = document.querySelector(selector);
  if (!node) return Number(fallback) || 0;
  return Number(node.textContent) || 0;
}

async function load() {
  if (state.journey && !isAdmin()) {
    const today = encodeURIComponent(todayISO());
    const token = state.journey.token;
    state.guest = null;
    state.advent = null;
    if (token) state.guest = await api(`/api/journeys/${token}?today=${today}`);
    else state.advent = await api(`/api/advent?today=${today}`);
    return;
  }
  if (isAdmin()) {
    state.admin = await api("/api/admin/summary");
    state.people = state.admin.people.map((person) => ({ id: person.id, name: person.name }));
    if (state.personId && !state.people.some((person) => person.id === state.personId)) clearPerson();
    return;
  }
  state.people = await api("/api/people");
  if (state.personId && !state.people.some((person) => person.id === state.personId)) clearPerson();
  if (state.tab === "advent") {
    state.advent = await api(`/api/advent?today=${encodeURIComponent(todayISO())}`);
  }
  if (state.tab === "race") {
    state.race = await api(`/api/race?today=${encodeURIComponent(todayISO())}`);
  }
  if (!state.personId) {
    state.day = null;
    state.progress = null;
    return;
  }
  if (state.tab === "today" || state.tab === "calendar") {
    state.day = await api(dayPath());
  }
  if (state.tab === "calendar") {
    const cells = monthCells(parseISODate(state.date) || new Date());
    const start = isoFromDate(cells[0]);
    const end = isoFromDate(cells[cells.length - 1]);
    const calendar = await api(`/api/days?person_id=${state.personId}&start=${start}&end=${end}`);
    state.marks = {};
    calendar.days.forEach((day) => {
      state.marks[day.date] = day;
    });
  }
  if (state.tab === "progress") {
    state.progress = await api(`/api/progress?person_id=${state.personId}&today=${encodeURIComponent(todayISO())}`);
  }
}

async function refresh() {
  try {
    await load();
  } catch (err) {
    state.error = state.error || err.message || "That didn't go through. Try again.";
  }
  paint();
}

async function run(work) {
  if (state.busy) return;
  setBusy(true);
  clearBanners();
  let ok = false;
  try {
    await work();
    ok = true;
  } catch (err) {
    showError(err.message || "Something went wrong.");
  } finally {
    setBusy(false);
  }
  if (ok) await refresh();
}

function header() {
  const person = me();
  const title = person ? `Daily · ${person.name}` : "Daily";
  document.title = title;
  return `<header class="top">
    <button type="button" class="brand" data-act="go-today"><span class="mark" aria-hidden="true"></span> Daily</button>
    <button type="button" class="who" data-act="sheet" data-sheet="people">${esc(person ? person.name : "Who")}</button>
  </header>`;
}

function banners() {
  let html = "";
  if (state.error) html += `<p class="banner bad" role="alert">${esc(state.error)}</p>`;
  if (state.notice) html += `<p class="banner good">${esc(state.notice)}</p>`;
  return html;
}

function renderWelcome() {
  const picks = state.people.map((person) => (
    `<button type="button" class="secondary" data-act="pick-person" data-id="${person.id}">${esc(person.name)}</button>`
  )).join("");
  return `<section class="stack">
    <h1>Daily</h1>
    <p class="lede">A health log for each person. Six small meals, water, sleep, movement, and how the day feels. Weight and blood pressure only when you want them.</p>
    <button type="button" class="secondary" data-act="open-advent">Advent Adventure</button>
    <button type="button" class="secondary" data-act="open-race">Lo Tide 5K</button>
    ${picks ? `<div class="stack">${picks}</div>` : ""}
    <form class="card stack" data-act="welcome">
      <label class="field">Who is this log for?
        <input name="name" maxlength="40" required autocomplete="name" placeholder="Alex">
      </label>
      <button class="primary" type="submit">${picks ? "Add person" : "Start"}</button>
    </form>
  </section>`;
}

function renderToday() {
  const day = state.day;
  if (!day) {
    return `${header()}${banners()}<p class="muted">This day didn't load.</p><button type="button" class="secondary" data-act="reload">Try again</button>`;
  }
  const feelings = FEELINGS.map(([value, label]) => (
    `<button type="button" data-act="feeling" data-feeling="${value}" aria-pressed="${day.feeling === value ? "true" : "false"}" class="${day.feeling === value ? "on" : ""}">${label}</button>`
  )).join("");
  const meals = day.meals.map((meal) => {
    const filled = meal.protein || meal.side ? " filled" : "";
    return `<div class="meal${filled}" data-slot="${meal.slot}">
      <div class="meal-label">Meal ${meal.slot}</div>
      <div class="pair">
        <label class="field">Protein
          <input name="protein-${meal.slot}" maxlength="80" value="${esc(meal.protein)}" placeholder="eggs, yogurt, chicken" autocomplete="off">
        </label>
        <label class="field">Side
          <input name="side-${meal.slot}" maxlength="80" value="${esc(meal.side)}" placeholder="fruit or vegetable" autocomplete="off">
        </label>
      </div>
    </div>`;
  }).join("");
  const glasses = day.water_glasses || 0;
  const onToday = state.date === todayISO();
  return `${header()}
    ${banners()}
    <div class="daybar">
      <button type="button" data-act="shift-day" data-delta="-1" aria-label="Previous day">‹</button>
      <h1>${esc(shortDate(state.date))}</h1>
      <button type="button" data-act="shift-day" data-delta="1" aria-label="Next day">›</button>
    </div>
    ${onToday ? "" : `<div class="today-link"><button type="button" data-act="go-today">Jump to today</button></div>`}
    <p id="intro" class="lede"${day.id ? " hidden" : ""}>Six small meals, water, sleep, a little movement, and how this day feels.</p>
    <p id="status">${esc(statusText(day))}</p>
    <div class="chips" aria-label="Jump to a section">
      <button type="button" class="chip" data-act="jump" data-target="water">Water</button>
      <button type="button" class="chip" data-act="jump" data-target="sleep">Sleep</button>
      <button type="button" class="chip" data-act="jump" data-target="feeling">Feeling</button>
      <button type="button" class="chip" data-act="jump" data-target="meals">Meals</button>
      <button type="button" class="chip" data-act="jump" data-target="move">Move</button>
      <button type="button" class="chip" data-act="jump" data-target="body">Body</button>
    </div>
    <section class="card stack" id="water">
      <h2>Water</h2>
      <p class="muted">Glasses today. Tap plus for each one.</p>
      <div class="stepper" role="group" aria-label="Glasses of water">
        <button type="button" data-act="water" data-delta="-1" aria-label="One less glass" ${glasses <= 0 ? "disabled" : ""}>−</button>
        <span class="stepper-value" data-water-count>${glasses}</span>
        <button type="button" data-act="water" data-delta="1" aria-label="One more glass" ${glasses >= 40 ? "disabled" : ""}>+</button>
      </div>
    </section>
    <section class="card stack" id="sleep">
      <h2>Sleep</h2>
      <p class="muted">Hours slept. Half hours are fine, such as 7.5.</p>
      <form class="stack" data-act="save-sleep">
        <label class="field">Hours
          <input name="sleep_hours" inputmode="decimal" value="${day.sleep_hours ? formatHours(day.sleep_hours) : ""}" placeholder="hours" autocomplete="off">
        </label>
        <button class="primary" type="submit">Save sleep</button>
      </form>
    </section>
    <section class="card stack" id="feeling">
      <h2>How the day feels</h2>
      <div class="feels" role="group" aria-label="Feeling">${feelings}</div>
      <form class="stack" data-act="save-notes">
        <label class="field">Note
          <textarea id="notes" name="notes" maxlength="2000" placeholder="Sleep, energy, anything that stood out.">${esc(day.notes)}</textarea>
        </label>
        <button class="secondary" type="submit">Save note</button>
      </form>
    </section>
    <section class="card stack" id="meals">
      <h2>Meals</h2>
      <p class="muted">Six small meals. Each one is a protein and a whole-food side.</p>
      <form class="stack" data-act="save-meals">
        ${meals}
        <button class="primary" type="submit">Save meals</button>
      </form>
    </section>
    <section class="card stack" id="move">
      <h2>Movement</h2>
      <p class="muted">Thirty-minute sessions. Cardio, weights, or both. Or add a picture of a finished workout.</p>
      <div id="workout-list">${workoutItems(day)}</div>
      <input id="workout-photo" class="sr-only" type="file" accept="image/*">
      <button type="button" class="secondary" data-act="pick-workout-photo">Add a workout picture</button>
      <p class="muted">Daily reads the picture on this Pi and files it on the day and time it was taken. If the picture has no time, Daily uses when it was saved on this phone. The picture stays on the phone.</p>
      <button type="button" class="secondary" data-act="open-share">iPhone share sheet</button>
      <p class="muted">Share a workout picture from Photos or Fitness. Daily logs it for ${esc(me() ? me().name : "you")}.</p>
      <form id="workout-form" class="stack" data-act="add-workout">
        <label class="field">Kind
          <select name="kind">
            <option value="cardio">Cardio</option>
            <option value="weights">Weights</option>
          </select>
        </label>
        <label class="field">Minutes
          <input name="minutes" inputmode="numeric" value="30" required>
        </label>
        <label class="field">Note
          <input name="notes" maxlength="200" placeholder="Easy walk, or the lift" autocomplete="off">
        </label>
        <button class="primary" type="submit">Add session</button>
      </form>
    </section>
    <section class="card stack" id="body">
      <h2>Weight and blood pressure</h2>
      <p class="muted">Only on the days you want them.</p>
      <form class="stack" data-act="save-body">
        <label class="field">Weight (lb)
          <input name="weight_lb" inputmode="decimal" value="${day.weight_lb == null ? "" : esc(day.weight_lb)}" placeholder="pounds" autocomplete="off">
        </label>
        <div class="pair">
          <label class="field">Top number
            <input name="systolic" inputmode="numeric" value="${day.systolic == null ? "" : esc(day.systolic)}" placeholder="top" autocomplete="off">
          </label>
          <label class="field">Bottom number
            <input name="diastolic" inputmode="numeric" value="${day.diastolic == null ? "" : esc(day.diastolic)}" placeholder="bottom" autocomplete="off">
          </label>
        </div>
        <label class="field">Pulse, if you took it
          <input name="pulse" inputmode="numeric" value="${day.pulse == null ? "" : esc(day.pulse)}" placeholder="optional" autocomplete="off">
        </label>
        <button class="primary" type="submit">Save readings</button>
      </form>
    </section>`;
}

function formatMiles(value) {
  const miles = Number(value);
  if (!Number.isFinite(miles)) return "";
  return String(Math.round(miles * 100) / 100);
}

function formatClock(value) {
  const match = /^(\d{2}):(\d{2})$/.exec(value || "");
  if (!match) return "";
  let hour = Number(match[1]);
  const suffix = hour >= 12 ? "PM" : "AM";
  hour = hour % 12 || 12;
  return `${hour}:${match[2]} ${suffix}`;
}

function workoutTitle(workout) {
  return workout.activity || kindLabel(workout.kind);
}

function workoutMeta(workout) {
  const parts = [];
  if (workout.minutes) parts.push(`${formatWorkoutMinutes(workout.minutes)} min`);
  if (workout.distance_mi != null) parts.push(`${formatMiles(workout.distance_mi)} mi`);
  if (workout.pace) parts.push(workout.pace);
  if (workout.calories) parts.push(`${workout.calories} cal`);
  if (workout.taken_at) parts.push(formatClock(workout.taken_at));
  return parts.join(" · ");
}

function workoutItems(day) {
  if (!day.workouts.length) return `<p class="empty">No session yet.</p>`;
  return day.workouts.map((workout) => {
    const meta = workoutMeta(workout);
    return `<div class="rowline">
      <div>
        <strong>${esc(workoutTitle(workout))}</strong>
        ${meta ? `<div class="muted">${esc(meta)}</div>` : ""}
        ${workout.notes ? `<div>${esc(workout.notes)}</div>` : ""}
      </div>
      <button type="button" class="danger" data-act="ask-delete-workout" data-id="${workout.id}">Remove</button>
    </div>`;
  }).join("");
}

function dayDots(mark) {
  if (!mark) return `<span class="cal-dots"></span>`;
  const logged = mark.meals || mark.workouts || mark.water_glasses || mark.sleep_hours || mark.weight_lb != null || mark.systolic != null || mark.feeling || mark.has_notes;
  if (!logged) return `<span class="cal-dots"></span>`;
  const tone = mark.feeling ? ` tone-${mark.feeling}` : " tone-none";
  return `<span class="cal-dots"><i class="dot${tone}"></i></span>`;
}

function dayAria(date, mark) {
  const parts = [`${date.getDate()} ${MONTHS[date.getMonth()]}`];
  if (!mark) return `${parts[0]}, nothing logged`;
  if (mark.meals) parts.push(mark.meals === 1 ? "1 meal" : `${mark.meals} meals`);
  if (mark.workouts) parts.push(mark.workouts === 1 ? "1 workout" : `${mark.workouts} workouts`);
  if (mark.water_glasses) parts.push(glassLabel(mark.water_glasses));
  if (mark.sleep_hours) parts.push(hourLabel(mark.sleep_hours));
  if (mark.weight_lb != null) parts.push("weight");
  if (mark.systolic != null) parts.push("blood pressure");
  if (mark.feeling) parts.push(mark.feeling);
  return parts.join(", ");
}

function renderCalendar() {
  const selected = parseISODate(state.date) || new Date();
  const cells = monthCells(selected);
  const dow = WEEKDAYS_SHORT.map((name) => `<div class="cal-dow">${name}</div>`).join("");
  const grid = cells.map((day) => {
    const key = isoFromDate(day);
    const mark = state.marks[key];
    const outside = day.getMonth() === selected.getMonth() ? "" : " is-outside";
    const today = key === todayISO() ? " is-today" : "";
    const current = key === state.date ? " is-selected" : "";
    return `<button type="button" class="cal-day${outside}${today}${current}" data-act="pick-day" data-date="${key}" aria-pressed="${current ? "true" : "false"}" aria-label="${esc(dayAria(day, mark))}"><span class="cal-num">${day.getDate()}</span>${dayDots(mark)}</button>`;
  }).join("");
  return `${header()}
    ${banners()}
    <section class="stack">
      <div class="cal-toolbar">
        <h1>${esc(monthTitle(state.date))}</h1>
        <div class="cal-nav">
          <button type="button" data-act="shift-month" data-delta="-1">Previous</button>
          <button type="button" data-act="go-today">Today</button>
          <button type="button" data-act="shift-month" data-delta="1">Next</button>
        </div>
      </div>
      <p class="cal-legend">
        <span><i class="dot tone-great"></i> Great</span>
        <span><i class="dot tone-good"></i> Good</span>
        <span><i class="dot tone-okay"></i> Okay</span>
        <span><i class="dot tone-low"></i> Low</span>
        <span><i class="dot tone-rough"></i> Rough</span>
      </p>
      <p class="muted cal-note">A dot takes the color of that day's feeling.</p>
      <div class="cal-grid">${dow}${grid}</div>
      ${renderDayPanel()}
    </section>`;
}

function renderDayPanel() {
  const day = state.day;
  const heading = longDate(state.date);
  if (!day || day.date !== state.date) {
    return `<section class="card day-panel"><h2>${esc(heading)}</h2><p class="muted">This day didn't load.</p></section>`;
  }
  const bits = [];
  day.meals.forEach((meal) => {
    if (!meal.protein && !meal.side) return;
    const food = [meal.protein, meal.side].filter(Boolean).join(" · ");
    bits.push(`<p><span class="muted">Meal ${meal.slot}</span><br><strong>${esc(food)}</strong></p>`);
  });
  day.workouts.forEach((workout) => {
    const title = workoutTitle(workout);
    const meta = workoutMeta(workout);
    const note = workout.notes ? `<br>${esc(workout.notes)}` : "";
    const kind = title === kindLabel(workout.kind) ? "" : `<span class="muted">${esc(kindLabel(workout.kind))}</span><br>`;
    bits.push(`<p>${kind}<strong>${esc(title)}</strong>${meta ? ` · ${esc(meta)}` : ""}${note}</p>`);
  });
  if (day.water_glasses) bits.push(`<p><span class="muted">Water</span><br><strong>${esc(glassLabel(day.water_glasses))}</strong></p>`);
  if (day.sleep_hours) bits.push(`<p><span class="muted">Sleep</span><br><strong>${esc(hourLabel(day.sleep_hours))}</strong></p>`);
  if (day.weight_lb != null) bits.push(`<p><span class="muted">Weight</span><br><strong>${day.weight_lb} lb</strong></p>`);
  if (day.systolic != null) {
    const pulse = day.pulse ? ` · pulse ${day.pulse}` : "";
    bits.push(`<p><span class="muted">Blood pressure</span><br><strong>${day.systolic}/${day.diastolic}</strong>${esc(pulse)}</p>`);
  }
  if (day.feeling || day.notes) {
    const label = day.feeling ? feelingLabel(day.feeling) : "Note";
    bits.push(`<p><span class="muted">${esc(label)}</span>${day.notes ? `<br>${esc(day.notes)}` : ""}</p>`);
  }
  const body = bits.length ? bits.join("") : `<p class="empty">Nothing logged this day.</p>`;
  const verb = state.date === todayISO() ? "Log today" : "Log this day";
  return `<section class="card day-panel">
    <h2>${esc(heading)}</h2>
    ${body}
    <button type="button" class="primary" data-act="log-day">${verb}</button>
  </section>`;
}

function renderProgress() {
  const progress = state.progress;
  if (!progress) {
    return `${header()}${banners()}<p class="muted">Progress didn't load.</p><button type="button" class="secondary" data-act="reload">Try again</button>`;
  }
  const week = progress.week;
  const move = week.cardio_minutes + week.weights_minutes;
  const labels = ["S", "M", "T", "W", "T", "F", "S"];
  const feelings = week.feelings.map((item, index) => {
    const feel = item.feeling ? ` feel-${item.feeling}` : "";
    const on = item.date === todayISO() ? " on" : "";
    const name = item.feeling ? feelingLabel(item.feeling) : "No feeling";
    return `<button type="button" class="feel-day${on}" data-act="open-day" data-date="${item.date}" aria-label="${esc(longDate(item.date))}, ${esc(name)}">
      <span>${labels[index]}</span>
      <strong class="${feel.trim()}">${Number(item.date.slice(-2))}</strong>
      <i class="mini-feel tone-${item.feeling || "none"}"></i>
    </button>`;
  }).join("");
  const weights = progress.weights;
  let weightBlock = `<p class="empty">No weight yet. Add it on a day you step on the scale.</p>`;
  if (weights.length === 1) {
    weightBlock = `<button type="button" class="secondary reading" data-act="open-day" data-date="${weights[0].date}"><strong>${weights[0].weight_lb} lb</strong><br><span class="muted">${esc(shortDate(weights[0].date))}</span></button>`;
  } else if (weights.length > 1) {
    const nums = weights.map((row) => row.weight_lb);
    const min = Math.min(...nums);
    const max = Math.max(...nums);
    const span = max - min || 1;
    const bars = [...weights].reverse().map((row) => {
      const height = 28 + ((row.weight_lb - min) / span) * 72;
      return `<button type="button" data-act="open-day" data-date="${row.date}" aria-label="${row.weight_lb} pounds on ${esc(shortDate(row.date))}">
        <i style="height:${height}%"></i>
        <small>${esc(String(row.date).slice(5))}</small>
      </button>`;
    }).join("");
    const newest = weights[0];
    const older = weights[1];
    const diff = Math.round((newest.weight_lb - older.weight_lb) * 10) / 10;
    const delta = diff === 0 ? "same as the one before" : diff > 0 ? `up ${diff} from the one before` : `down ${Math.abs(diff)} from the one before`;
    weightBlock = `<p><strong>${newest.weight_lb} lb</strong> <span class="muted">${esc(delta)}</span></p><div class="trend">${bars}</div>`;
  }
  const pressures = progress.pressures.length
    ? progress.pressures.map((row) => {
      const pulse = row.pulse ? ` · pulse ${row.pulse}` : "";
      return `<button type="button" class="secondary reading" data-act="open-day" data-date="${row.date}"><strong>${row.systolic}/${row.diastolic}</strong>${esc(pulse)}<br><span class="muted">${esc(shortDate(row.date))}</span></button>`;
    }).join("")
    : `<p class="empty">No blood pressure yet.</p>`;
  return `${header()}
    ${banners()}
    <h1>Progress</h1>
    <p class="lede">${esc(shortDate(week.start))} – ${esc(shortDate(week.end))}. ${week.days_logged} day${week.days_logged === 1 ? "" : "s"} with something logged.</p>
    <section class="stats">
      <article class="card stat"><b>${week.meals}</b><span>of 42 meals</span></article>
      <article class="card stat"><b>${formatWorkoutMinutes(move) || "0"}</b><span>move minutes</span></article>
      <article class="card stat"><b>${formatWorkoutMinutes(week.cardio_minutes) || "0"}</b><span>cardio minutes</span></article>
      <article class="card stat"><b>${formatWorkoutMinutes(week.weights_minutes) || "0"}</b><span>weights minutes</span></article>
      <article class="card stat"><b>${week.water_glasses || 0}</b><span>glasses of water</span></article>
      <article class="card stat"><b>${formatHours(week.sleep_hours || 0)}</b><span>hours of sleep</span></article>
    </section>
    <section class="card stack">
      <h2>How the week felt</h2>
      <p class="muted">A dot takes the color of that day's feeling. Tap a day to open it.</p>
      <div class="week-feel">${feelings}</div>
    </section>
    <section class="card stack">
      <h2>Weight</h2>
      ${weightBlock}
    </section>
    <section class="card stack">
      <h2>Blood pressure</h2>
      ${pressures}
    </section>`;
}

const ADVENT_VERSE = "And Joseph also went up from Galilee, out of the city of Nazareth into Judea, to the city of David, which is called Bethlehem: because he was of the house and family of David, to be enrolled with Mary his espoused wife, who was with child.";

const ADVENT_STARS = [
  [7, 16, 2], [16, 8, 1.5], [28, 22, 1.5], [40, 10, 2], [54, 18, 1],
  [66, 7, 1.5], [78, 20, 2], [90, 11, 1.5], [22, 36, 1], [48, 32, 1.5], [84, 34, 1],
];

function starSvg(className) {
  return `<svg class="${className}" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 1.2 14.7 8.1 22 8.7 16.5 13.3 18.3 20.6 12 16.7 5.7 20.6 7.5 13.3 2 8.7 9.3 8.1Z"/></svg>`;
}

function adventPercent(miles, goal) {
  const total = Number(goal) || 0;
  if (!total) return 0;
  return Math.max(0, Math.min(100, (Number(miles) / total) * 100));
}

function adventMeta(walk) {
  const parts = [];
  if (walk.miles) parts.push(`${formatMiles(walk.miles)} mi`);
  if (walk.minutes) parts.push(`${formatWorkoutMinutes(walk.minutes)} min`);
  if (walk.pace) parts.push(walk.pace);
  if (walk.calories) parts.push(`${walk.calories} cal`);
  if (walk.taken_at) parts.push(formatClock(walk.taken_at));
  return parts.join(" · ");
}

function nativitySvg() {
  return `<svg class="nativity-art" viewBox="0 0 140 158" aria-hidden="true">
    <path fill="#f8e7a8" d="M70 1.5 74.6 13.2 87 14.2 77.4 22.2 80.4 34.4 70 27.6 59.6 34.4 62.6 22.2 53 14.2 65.4 13.2Z"/>
    <path fill="rgba(248,231,168,0.16)" d="M70 16 112 64 28 64Z"/>
    <path fill="none" stroke="#e4c56a" stroke-width="2.4" stroke-linejoin="round" d="M16 66 70 30 124 66"/>
    <path fill="none" stroke="#c4a15a" stroke-width="2" d="M30 66v54M110 66v54M30 120h80"/>
    <ellipse cx="70" cy="112" rx="24" ry="8" fill="rgba(243,210,140,0.28)"/>
    <path fill="#6a4324" d="M46 104h48l7 16H39Z"/>
    <path fill="#f7f1e4" d="M56 98h28a9 9 0 0 1 0 18H56a9 9 0 0 1 0-18Z"/>
    <circle cx="70" cy="102" r="9" fill="none" stroke="#f3e2a6" stroke-width="1.2"/>
    <circle cx="38" cy="96" r="12" fill="none" stroke="#f3e2a6" stroke-width="1.2"/>
    <path fill="#1d4e89" d="M24 108c-1 16 4 24 14 24s16-8 15-24c-6 4-18 4-29 0Z"/>
    <circle cx="38" cy="100" r="6.5" fill="#f3d7b5"/>
    <path fill="#163e70" d="M31 94c1-9 13-9 14 0 0 3-1 5-2 6H33c-1-1-2-3-2-6Z"/>
    <circle cx="104" cy="78" r="12" fill="none" stroke="#f3e2a6" stroke-width="1.2"/>
    <path fill="#8a5a32" d="M90 86c-1 22 3 34 14 34s15-12 14-34c-7 5-21 5-28 0Z"/>
    <circle cx="104" cy="80" r="6.5" fill="#f3d7b5"/>
    <path stroke="#e4c56a" stroke-width="2" stroke-linecap="round" d="M116 70v52"/>
  </svg>`;
}

function roadStatus(info) {
  const miles = formatMiles(info.miles) || "0";
  const leaders = info.leaders || [];
  if (info.reached) return "Rob and Jenny have walked Mary and Joseph's road to Bethlehem.";
  if (!info.miles) return "Each walk from December 1 through December 24 carries Mary and Joseph toward Bethlehem.";
  const left = `${formatMiles(info.miles_left)} miles still lie between them and Bethlehem.`;
  if (leaders.length > 1) return `${left} ${leaders.join(" and ")} each have ${miles} miles, so the road counts that once.`;
  if (leaders.length === 1) return `${left} The road uses ${leaders[0]}'s miles. Rob and Jenny are not added together.`;
  return left;
}

function renderAdvent() {
  const info = state.advent;
  if (!info) {
    return `${header()}${banners()}<p class="muted">The road didn't load.</p><button type="button" class="secondary" data-act="reload">Try again</button>`;
  }
  const pct = adventPercent(info.miles, info.goal_miles);
  const here = pct.toFixed(2);
  const stars = ADVENT_STARS.map(([x, y, size]) => (
    `<i style="left:${x}%;top:${y}%;width:${size}px;height:${size}px"></i>`
  )).join("");
  const status = roadStatus(info);
  const leaders = new Set(info.leaders || []);
  const tally = info.minutes || info.days_on_road
    ? `<p class="night-tally">${info.minutes} minutes · ${info.days_on_road} day${info.days_on_road === 1 ? "" : "s"} on the road</p>`
    : "";
  const people = info.people.map((person) => {
    if (!person.found) {
      return `<article class="companion"><h2>${esc(person.name)}</h2><p>Not on this Daily yet.</p></article>`;
    }
    const detail = person.walks
      ? `${person.walks} session${person.walks === 1 ? "" : "s"} · ${person.minutes} min`
      : "No movement in these days yet.";
    const leads = leaders.has(person.name);
    return `<article class="companion${leads ? " leads" : ""}">
      <h2>${esc(person.name)}</h2>
      ${leads ? `<p class="leads-note">On the road</p>` : ""}
      <b>${formatMiles(person.miles) || "0"}</b>
      <span>miles</span>
      <p>${esc(detail)}</p>
    </article>`;
  }).join("");
  const doors = info.days.map((day) => {
    const classes = ["door"];
    if (day.miles) classes.push("walked");
    else if (day.minutes) classes.push("moved");
    if (day.today) classes.push("today");
    if (day.future) classes.push("ahead");
    const mark = day.miles ? formatMiles(day.miles) : day.minutes ? `${formatWorkoutMinutes(day.minutes)}m` : "";
    const label = `${longDate(day.date)}${day.today ? ", today" : ""}${mark ? `, ${mark}` : day.future ? ", still ahead" : ""}`;
    const tag = day.walks.length ? "button" : "div";
    const act = day.walks.length ? ` type="button" data-act="advent-day" data-date="${day.date}"` : "";
    return `<${tag} class="${classes.join(" ")}"${act} aria-label="${esc(label)}">
      <span class="door-num">${day.number}</span>
      ${mark ? `<span class="door-mi">${esc(mark)}</span>` : ""}
    </${tag}>`;
  }).join("");
  const stops = info.days.filter((day) => day.walks.length).map((day) => {
    const rows = day.walks.map((walk) => {
      const meta = adventMeta(walk);
      return `<li><strong>${esc(walk.person)}</strong> · ${esc(walk.activity)}${meta ? `<span>${esc(meta)}</span>` : ""}</li>`;
    }).join("");
    const byPerson = new Map();
    day.walks.forEach((walk) => {
      if (!walk.miles) return;
      byPerson.set(walk.person, (byPerson.get(walk.person) || 0) + Number(walk.miles));
    });
    const aside = byPerson.size
      ? [...byPerson].map(([name, miles]) => `${name} ${formatMiles(miles)}`).join(" · ")
      : day.minutes ? `${formatWorkoutMinutes(day.minutes)} min` : "";
    return `<article class="advent-stop" id="advent-${day.date}">
      <header><h3>${esc(shortDate(day.date))}</h3>${aside ? `<strong>${esc(aside)}</strong>` : ""}</header>
      <ul>${rows}</ul>
    </article>`;
  }).join("");
  const page = `${header()}
    ${banners()}
    <section class="advent">
      <p class="advent-kicker">December ${info.year}</p>
      <h1>Advent Adventure</h1>
      <p class="advent-verse">${ADVENT_VERSE} <cite>Luke 2:4–5</cite></p>
      <div class="night${info.reached ? " arrived" : ""}">
        <div class="sky" aria-hidden="true">${stars}</div>
        <div class="night-head">
          <div>
            <p class="night-place">Nazareth to Bethlehem</p>
            <p class="night-miles"><strong>${formatMiles(info.miles) || "0"}</strong><span>of ${info.goal_miles} miles</span></p>
            ${tally}
          </div>
          <div class="nativity" role="img" aria-label="Mary and Joseph with the child in the stable at Bethlehem">${nativitySvg()}</div>
        </div>
        <p class="night-left">${esc(status)}</p>
        <div class="pilgrim" role="img" aria-label="${formatMiles(info.miles) || "0"} of ${info.goal_miles} miles toward Bethlehem">
          <div class="pilgrim-road">
            <i class="pilgrim-fill" style="width:${here}%"></i>
            <i class="pilgrim-here" style="left:clamp(7px, ${here}%, calc(100% - 18px))"></i>
            ${starSvg("pilgrim-star")}
          </div>
          <div class="pilgrim-places"><span>Nazareth</span><span>Bethlehem</span></div>
        </div>
      </div>
      <div class="companions">${people}</div>
      <h2 class="doors-title">The twenty-four days</h2>
      <div class="doors">${doors}</div>
      <h2 class="doors-title">Along the way</h2>
      ${stops || `<p class="advent-empty">No movement on these days yet.</p>`}
      <p class="advent-note">The road uses the farther of Rob’s miles and Jenny’s miles, counted once. A session without a distance is still listed.</p>
    </section>`;
  document.title = "Advent Adventure · Daily";
  return page;
}

function journeyAddress() {
  const token = state.journey && state.journey.token;
  if (!token) return `${location.origin}/journey`;
  return `${location.origin}/journey/${token}`;
}

function guestRoadStatus(info) {
  const miles = formatMiles(info.miles) || "0";
  if (info.reached) return `${info.name} has walked Mary and Joseph's road to Bethlehem.`;
  if (!info.miles) return "Each walk from December 1 through December 24 carries Mary and Joseph toward Bethlehem.";
  return `${formatMiles(info.miles_left)} miles still lie between ${info.name} and Bethlehem. ${info.name} has walked ${miles} miles.`;
}

function renderJourneyPage() {
  const own = Boolean(state.journey && state.journey.token);
  const info = own ? state.guest : state.advent;
  if (!info) {
    return `${banners()}<p class="muted">The road didn't load.</p><button type="button" class="secondary" data-act="reload">Try again</button>`;
  }
  const pct = adventPercent(info.miles, info.goal_miles);
  const here = pct.toFixed(2);
  const stars = ADVENT_STARS.map(([x, y, size]) => (
    `<i style="left:${x}%;top:${y}%;width:${size}px;height:${size}px"></i>`
  )).join("");
  const status = own ? guestRoadStatus(info) : roadStatus(info);
  const leaders = new Set(info.leaders || []);
  const tally = info.minutes || info.days_on_road
    ? `<p class="night-tally">${info.minutes} minutes · ${info.days_on_road} day${info.days_on_road === 1 ? "" : "s"} on the road</p>`
    : "";
  const people = info.people.map((person) => {
    if (!person.found) {
      return `<article class="companion"><h2>${esc(person.name)}</h2><p>Not on this Daily yet.</p></article>`;
    }
    const detail = person.walks
      ? `${person.walks} ${own ? "day" : "session"}${person.walks === 1 ? "" : "s"} · ${person.minutes} min`
      : own ? "No miles in these days yet." : "No movement in these days yet.";
    const leads = leaders.has(person.name);
    return `<article class="companion${leads ? " leads" : ""}">
      <h2>${esc(person.name)}</h2>
      ${leads ? `<p class="leads-note">On the road</p>` : ""}
      <b>${formatMiles(person.miles) || "0"}</b>
      <span>miles</span>
      <p>${esc(detail)}</p>
    </article>`;
  }).join("");
  const doors = info.days.map((day) => {
    const classes = ["door"];
    if (day.miles) classes.push("walked");
    else if (day.minutes) classes.push("moved");
    if (day.today) classes.push("today");
    if (day.future) classes.push("ahead");
    const mark = day.miles ? formatMiles(day.miles) : day.minutes ? `${formatWorkoutMinutes(day.minutes)}m` : "";
    const label = `${longDate(day.date)}${day.today ? ", today" : ""}${mark ? `, ${mark}` : ""}`;
    if (!own) {
      const tag = day.walks.length ? "button" : "div";
      const act = day.walks.length ? ` type="button" data-act="advent-day" data-date="${day.date}"` : "";
      return `<${tag} class="${classes.join(" ")}"${act} aria-label="${esc(label)}">
        <span class="door-num">${day.number}</span>
        ${mark ? `<span class="door-mi">${esc(mark)}</span>` : ""}
      </${tag}>`;
    }
    return `<button type="button" class="${classes.join(" ")}" data-act="guest-day" data-date="${day.date}" aria-label="${esc(label || longDate(day.date))}, add miles">
      <span class="door-num">${day.number}</span>
      ${mark ? `<span class="door-mi">${esc(mark)}</span>` : ""}
    </button>`;
  }).join("");
  const stops = info.days.filter((day) => day.walks.length).map((day) => {
    const rows = day.walks.map((walk) => {
      const meta = adventMeta(walk);
      return `<li><strong>${esc(walk.person)}</strong> · ${esc(walk.activity)}${meta ? `<span>${esc(meta)}</span>` : ""}</li>`;
    }).join("");
    const byPerson = new Map();
    day.walks.forEach((walk) => {
      if (!walk.miles) return;
      byPerson.set(walk.person, (byPerson.get(walk.person) || 0) + Number(walk.miles));
    });
    const aside = byPerson.size
      ? [...byPerson].map(([name, miles]) => own ? `${formatMiles(miles)} mi` : `${name} ${formatMiles(miles)}`).join(" · ")
      : day.minutes ? `${formatWorkoutMinutes(day.minutes)} min` : "";
    return `<article class="advent-stop" id="advent-${day.date}">
      <header><h3>${esc(shortDate(day.date))}</h3>${aside ? `<strong>${esc(aside)}</strong>` : ""}</header>
      <ul>${rows}</ul>
    </article>`;
  }).join("");
  const start = own ? "" : `<section class="own-road card stack">
      <h2>Start your own journey</h2>
      <p>Walk December 1 through December 24. Your miles count toward Bethlehem, and they stay yours alone.</p>
      <form class="stack" data-act="start-journey">
        <label class="field">Your name
          <input name="name" maxlength="40" required autocomplete="name" placeholder="Alex">
        </label>
        <button class="primary" type="submit">Start your own journey</button>
      </form>
    </section>`;
  const back = own
    ? `<button type="button" class="journey-back" data-act="open-shared-journey">Rob and Jenny's road</button>`
    : "";
  const address = own ? `<label class="field own-address">Your address
      <span class="copyline">
        <input id="journey-url" readonly value="${esc(journeyAddress())}">
        <button type="button" class="secondary" data-act="copy-journey">Copy</button>
      </span>
    </label>
    <p class="advent-note">Anyone with this address can add miles to this road.</p>` : "";
  const note = own
    ? "Tap a day to add miles and minutes. The road uses your miles."
    : "The road uses the farther of Rob’s miles and Jenny’s miles, counted once. A session without a distance is still listed.";
  document.title = own ? `${info.name}'s Advent` : "Advent Adventure";
  return `${banners()}
    <section class="advent">
      ${back}
      <p class="advent-kicker">December ${info.year}</p>
      <h1>${own ? `${esc(info.name)}'s road` : "Advent Adventure"}</h1>
      <p class="advent-verse">${ADVENT_VERSE} <cite>Luke 2:4–5</cite></p>
      ${start}
      <div class="night${info.reached ? " arrived" : ""}">
        <div class="sky" aria-hidden="true">${stars}</div>
        <div class="night-head">
          <div>
            <p class="night-place">Nazareth to Bethlehem</p>
            <p class="night-miles"><strong>${formatMiles(info.miles) || "0"}</strong><span>of ${info.goal_miles} miles</span></p>
            ${tally}
          </div>
          <div class="nativity" role="img" aria-label="Mary and Joseph with the child in the stable at Bethlehem">${nativitySvg()}</div>
        </div>
        <p class="night-left">${esc(status)}</p>
        <div class="pilgrim" role="img" aria-label="${formatMiles(info.miles) || "0"} of ${info.goal_miles} miles toward Bethlehem">
          <div class="pilgrim-road">
            <i class="pilgrim-fill" style="width:${here}%"></i>
            <i class="pilgrim-here" style="left:clamp(7px, ${here}%, calc(100% - 18px))"></i>
            ${starSvg("pilgrim-star")}
          </div>
          <div class="pilgrim-places"><span>Nazareth</span><span>Bethlehem</span></div>
        </div>
      </div>
      <div class="companions${own ? " solo" : ""}">${people}</div>
      ${address}
      <h2 class="doors-title">The twenty-four days</h2>
      <div class="doors${own ? " editable" : ""}">${doors}</div>
      <h2 class="doors-title">Along the way</h2>
      ${stops || `<p class="advent-empty">No movement on these days yet.</p>`}
      <p class="advent-note">${note}</p>
    </section>`;
}

function renderGuestDaySheet() {
  const info = state.guest;
  const day = info && info.days.find((item) => item.date === state.guestDate);
  if (!day) return "";
  const miles = day.miles ? formatMiles(day.miles) : "";
  const minutes = day.minutes ? String(day.minutes) : "";
  const error = state.error ? `<p class="banner bad" role="alert">${esc(state.error)}</p>` : "";
  const clear = day.walks.length
    ? `<button type="button" class="danger" data-act="clear-guest-day" data-date="${esc(day.date)}">Clear this day</button>`
    : "";
  return `<div class="sheet-back">
    <div class="sheet stack" role="dialog" aria-modal="true" aria-label="${esc(longDate(day.date))}">
      <h2>${esc(longDate(day.date))}</h2>
      <p class="muted">Miles move the road. Minutes are kept with the day.</p>
      ${error}
      <form class="stack" data-act="save-guest-day">
        <input type="hidden" name="date" value="${esc(day.date)}">
        <label class="field">Miles
          <input id="guest-miles" name="miles" inputmode="decimal" autocomplete="off" placeholder="2.5" value="${esc(miles)}">
        </label>
        <label class="field">Minutes
          <input name="minutes" inputmode="numeric" autocomplete="off" placeholder="35" value="${esc(minutes)}">
        </label>
        <button class="primary" type="submit">Save this day</button>
      </form>
      ${clear}
      <button type="button" class="secondary" data-act="close-sheet">Close</button>
    </div>
  </div>`;
}

function formatPaceMark(value) {
  const pace = Number(value);
  if (!Number.isFinite(pace)) return "";
  return String(Math.round(pace * 100) / 100);
}

function raceCountdown(info) {
  if (info.race_day) return "Race day";
  if (info.finished) return "The race was March 13, 2027";
  if (info.days_left === 1) return "1 day to the start";
  return `${info.days_left} days to the start`;
}

function raceGoal(label, value, note, met) {
  return `<article class="race-goal${met ? " met" : ""}">
    <span>${esc(label)}</span>
    <b>${esc(value)}</b>
    <p>${esc(note)}</p>
  </article>`;
}

function renderRace() {
  const info = state.race;
  if (!info) {
    return `${header()}${banners()}<p class="muted">The race goal didn't load.</p><button type="button" class="secondary" data-act="reload">Try again</button>`;
  }
  const longest = Math.max(0, ...info.people.map((person) => Number(person.longest_miles) || 0));
  const reached = longest >= info.five_k_miles;
  const pct = Math.max(0, Math.min(100, (longest / info.five_k_miles) * 100));
  const anyFive = info.people.some((person) => person.reached_five_k);
  const bestTime = bestRaceMark(info.people, "best_minutes");
  const bestPace = bestRaceMark(info.people, "best_pace");
  const pacePerson = info.people.find((person) => person.best_pace === bestPace);
  const bestPaceLabel = bestPace == null
    ? ""
    : (pacePerson?.best_pace_label || `${formatPaceMark(bestPace)} /mi`);
  const timeValue = bestTime != null ? `${formatRaceMinutes(bestTime)} min` : "No 5K yet";
  const paceValue = bestPace != null ? bestPaceLabel : "No 5K yet";
  const people = `<article class="card race-person">
    <h2>Rob and Jenny</h2>
    <div class="race-marks">
      <div>
        <span>Longest</span>
        <b>${formatMiles(longest) || "0"}</b>
        <p>${reached ? "At least a 5K" : `${formatMiles(info.five_k_miles)} mi is a 5K`}</p>
      </div>
      <div>
        <span>Best time</span>
        <b>${esc(timeValue)}</b>
        <p>5K time</p>
      </div>
      <div>
        <span>Best pace</span>
        <b>${esc(paceValue)}</b>
        <p>5K pace</p>
      </div>
    </div>
    ${raceBoard(info.leaders)}
    <div class="race-bar" role="img" aria-label="Rob and Jenny ${formatMiles(longest) || "0"} of ${info.five_k_miles} miles">
      <i style="width:${pct.toFixed(1)}%"></i>
    </div>
  </article>`;
  const timeNote = "Best 5K time";
  const paceNote = "Best 5K pace";
  document.title = "Lo Tide 5K · Daily";
  return `${header()}
    ${banners()}
    <section class="race stack">
      <div class="race-brand">
        ${raceMark()}
        <div>
          <p class="race-kicker">Saturday, March 13, 2027 · Carolina Beach</p>
          <h1>Lo Tide 5K</h1>
        </div>
      </div>
      <p class="lede">Steve Haydu St. Patrick's Lo Tide Run. The 5K starts at 8:15 AM. Walk or run. The goal is to finish at least a 5K. The best time and pace come from the 5K workouts.</p>
      <p class="race-count">${esc(raceCountdown(info))}</p>
      <p class="race-links">
        <a href="https://runsignup.com/Race/NC/CarolinaBeach/LoTideRun" target="_blank" rel="noopener noreferrer">Race page</a>
        <a href="https://runsignup.com/Race/LoTideRun/Page/Course" target="_blank" rel="noopener noreferrer">Race map</a>
      </p>
      <div class="race-goals">
        ${raceGoal("Distance", "3.1 mi", "Finish at least a 5K", anyFive)}
        ${raceGoal("Time", timeValue, timeNote, bestTime != null)}
        ${raceGoal("Pace", paceValue, paceNote, bestPace != null)}
      </div>
      ${people}
      <h2 class="race-cal-title">Training days</h2>
      ${raceCalendar(info)}
      <h2 class="race-cal-title">Workouts</h2>
      ${raceStops(info) || `<p class="muted">No workouts on these days yet.</p>`}
      <p class="muted">Rob and Jenny train together. A workout of 3.1 miles or more counts as a 5K. Best time and pace are for 3.1 miles. A longer workout is converted to a 5K time and pace. Those workouts show the 5K split. The time and pace cards show the current best.</p>
    </section>`;
}

function raceBoard(leaders) {
  const rows = Array.isArray(leaders) ? leaders : [];
  if (!rows.length) return `<p class="muted race-board-empty">No 5K yet.</p>`;
  const body = rows.map((row, index) => {
    const when = row.taken_at ? `${shortDate(row.date)} · ${formatClock(row.taken_at)}` : shortDate(row.date);
    return `<tr>
      <td>${index + 1}</td>
      <td>${esc(formatRaceMinutes(row.five_k_minutes))} min</td>
      <td>${esc(row.five_k_pace_label || "")}</td>
      <td>${esc(when)}</td>
    </tr>`;
  }).join("");
  return `<table class="race-board">
    <caption>Top 3</caption>
    <thead><tr><th>#</th><th>Time</th><th>Pace</th><th>When</th></tr></thead>
    <tbody>${body}</tbody>
  </table>`;
}

function bestRaceMark(people, key) {
  const marks = people.map((person) => person[key]).filter((value) => value != null && Number.isFinite(Number(value)));
  if (!marks.length) return null;
  return Math.min(...marks.map(Number));
}

function formatRaceMinutes(value) {
  return formatWorkoutMinutes(value);
}

function formatWorkoutMinutes(value) {
  const minutes = Number(value);
  if (!Number.isFinite(minutes) || minutes <= 0) return "";
  if (Number.isInteger(minutes)) return String(minutes);
  const raw = String(minutes);
  if (raw.length <= 8 && !/[eE]/.test(raw)) return raw;
  const totalSeconds = minutes * 60;
  const wholeSeconds = Math.round(totalSeconds);
  if (Math.abs(totalSeconds - wholeSeconds) < 1e-4) {
    const whole = Math.trunc(wholeSeconds / 60);
    const seconds = Math.abs(wholeSeconds % 60);
    if (!seconds) return String(whole);
    return `${whole}:${String(seconds).padStart(2, "0")}`;
  }
  return raw;
}

function raceMark() {
  return `<svg class="race-mark" viewBox="0 0 88 88" aria-hidden="true">
    <circle cx="44" cy="44" r="41" fill="#fff" stroke="#008cbd" stroke-width="3"/>
    <path fill="#2f9947" d="M44 16c-2.2 6.2-7.4 8.4-7.4 13.2 0 3.2 2.4 5.2 5.2 5.2-3.8.4-7.6-1.6-8.8-5.2-1.6 4.2.2 8.6 4.2 10.2-4.4.2-7.8-2.6-8.6-6.4-2.2 4.6.4 9.6 5.2 10.6 3.2.6 6.2-1 7.6-3.6.2 3.6 2.4 6.2 5.6 6.2s5.4-2.6 5.6-6.2c1.4 2.6 4.4 4.2 7.6 3.6 4.8-1 7.4-6 5.2-10.6-.8 3.8-4.2 6.6-8.6 6.4 4-1.6 5.8-6 4.2-10.2-1.2 3.6-5 5.6-8.8 5.2 2.8 0 5.2-2 5.2-5.2C51.4 24.4 46.2 22.2 44 16z"/>
    <path fill="none" stroke="#008cbd" stroke-width="3" stroke-linecap="round" d="M18 58c8 6 16 6 26 0s18-6 26 0"/>
    <path fill="none" stroke="#4eb4dc" stroke-width="3" stroke-linecap="round" d="M20 66c8 5 16 5 24 0s16-5 24 0"/>
  </svg>`;
}

function raceDayMark(day) {
  const fiveKs = day.walks.filter((walk) => walk.five_k && walk.miles);
  const marked = fiveKs.length ? fiveKs : day.walks.filter((walk) => walk.miles);
  const miles = [...new Set(marked.map((walk) => formatMiles(walk.miles)))];
  if (miles.length) return miles.join("·");
  const minutes = day.walks.reduce((sum, walk) => sum + Number(walk.minutes || 0), 0);
  return minutes ? `${formatWorkoutMinutes(minutes)}m` : "";
}

function raceCalendar(info) {
  const months = [];
  info.days.forEach((day) => {
    const last = months[months.length - 1];
    if (!last || last.month !== day.month || last.year !== day.year) {
      months.push({ month: day.month, year: day.year, days: [day] });
    } else {
      last.days.push(day);
    }
  });
  return months.map((month) => {
    const doors = month.days.map((day) => {
      const classes = ["door"];
      const mark = raceDayMark(day);
      if (day.walks.some((walk) => walk.five_k)) classes.push("walked");
      else if (day.walks.length) classes.push("moved");
      if (day.today) classes.push("today");
      if (day.future) classes.push("ahead");
      if (day.race_day) classes.push("race-day");
      const label = `${longDate(day.date)}${day.today ? ", today" : ""}${mark ? `, ${mark}` : ""}`;
      const tag = day.walks.length ? "button" : "div";
      const act = day.walks.length ? ` type="button" data-act="race-day" data-date="${day.date}"` : "";
      return `<${tag} class="${classes.join(" ")}"${act} aria-label="${esc(label)}">
        <span class="door-num">${day.number}</span>
        ${mark ? `<span class="door-mi">${esc(mark)}</span>` : ""}
      </${tag}>`;
    }).join("");
    return `<h3 class="race-month">${MONTHS[month.month - 1]} ${month.year}</h3><div class="doors">${doors}</div>`;
  }).join("");
}

function raceWorkoutMeta(walk) {
  const parts = [];
  const base = adventMeta(walk);
  if (base) parts.push(base);
  if (walk.five_k_minutes) {
    const pace = walk.five_k_pace_label ? ` · ${walk.five_k_pace_label}` : "";
    parts.push(`5K split ${formatRaceMinutes(walk.five_k_minutes)} min${pace}`);
  }
  return parts.join(" · ");
}

function raceStops(info) {
  return info.days.filter((day) => day.walks.length).map((day) => {
    const rows = day.walks.map((walk) => {
      const meta = raceWorkoutMeta(walk);
      const name = walk.five_k ? "5K" : walk.activity;
      return `<li><strong>${esc(walk.person)}</strong> · ${esc(name)}${meta ? `<span>${esc(meta)}</span>` : ""}</li>`;
    }).join("");
    const fiveKs = day.walks.filter((walk) => walk.five_k && walk.miles);
    const aside = fiveKs.map((walk) => `${walk.person} ${formatMiles(walk.miles)}`).join(" · ");
    return `<article class="advent-stop" id="race-${day.date}">
      <header><h3>${esc(shortDate(day.date))}</h3>${aside ? `<strong>${esc(aside)}</strong>` : ""}</header>
      <ul>${rows}</ul>
    </article>`;
  }).join("");
}

function renderShareSheet() {
  const address = state.shareUrl
    ? `<label class="field">Address
        <span class="copyline">
          <input id="share-url" readonly value="${esc(state.shareUrl)}">
          <button type="button" class="secondary" data-act="copy-share">${state.shareCopied ? "Copied" : "Copy"}</button>
        </span>
      </label>`
    : `<p class="muted">Getting the address…</p>`;
  return `<div class="sheet-back">
    <div class="sheet stack" role="dialog" aria-modal="true" aria-label="iPhone share sheet">
      <h2>iPhone share sheet</h2>
      <p>iPhone will not put this web page in the share sheet. A Shortcut named Daily shows up there with your apps. Set it up once. After that, tap Share, then Daily, and the workout is logged.</p>
      <fieldset class="checks">
        <legend>Who gets this workout</legend>
        ${shareChoices()}
        <p class="muted">${esc(shareWho())}</p>
      </fieldset>
      <ol class="steps">
        <li>Open Shortcuts and tap +. Stay on the screen that says “Add actions from below to create a shortcut.”</li>
        <li>At the bottom of that screen, tap Info. It is the circled i, in the row with undo and the play button. Turn on Show in Share Sheet, and set it to receive Images and Files. A screenshot that has not been saved to Photos is still a picture. Tap the name at the top and rename it Daily.</li>
        <li>On a new shortcut, tap the search box under that sentence. On the Daily shortcut you already made, the search box is at the bottom of the actions. Type <code>handoff</code> and tap Continue Shortcut in App. If the search shows categories instead, tap Scripting, then Control Flow, then Continue Shortcut in App. Press and hold that action and drag it to the top. Sharing from Photos runs in a small space and closes before the picture is sent, so nothing reaches Daily. This action opens Shortcuts, where the picture can be sent.</li>
        <li>If Format Date is already in the shortcut, delete it. Delete the text field named <code>phone_time</code> too. A picture shared from the Fitness app, or a screenshot that has not been saved to Photos, is not a date. Format Date then stops the shortcut with Conversion Error, and the picture is never sent. Daily reads the date and time printed on the picture.</li>
        <li>Search for Get Contents of URL and tap it. Paste this address. If the shortcut already exists, replace the old address with this one.
          ${address}
          <p>Tap Show More, or the arrow on that action. Set Method to POST and Request Body to Form. Pressing play with no picture should show 422 in the Pi log. A 405 means Method is still GET, and the picture is never sent.</p>
          <p>Tap Add New Field. Choose File, name it <code>picture</code>, and set the value to Shortcut Input. That field is the picture from the share sheet, including one that has not been saved to Photos.</p>
        </li>
        <li>Search for Show Notification. Set the body to <code>Workout added to Daily.</code> Tap Done.</li>
        <li>This step is outside Shortcuts. Open the workout picture, tap the share icon, and tap Daily. If Daily is missing, scroll the apps and tap More.</li>
      </ol>
      <p class="muted">Daily reads the workout from the picture first, including a date or time printed on it. The picture is still added when a date is missing. Format Date is what turns a Fitness share into Conversion Error, so that action stays out of the shortcut.</p>
      <p class="muted">The picture is not kept. In the shortcut, the picture field has to be a File set to Shortcut Input. A screenshot that has not been saved to Photos is fine.</p>
      <button type="button" class="secondary" data-act="close-sheet">Close</button>
    </div>
  </div>`;
}

function shareChoices() {
  return state.people.map((person) => {
    const on = state.shareIds.includes(person.id);
    return `<label><input type="checkbox" data-act="share-person" data-id="${person.id}" ${on ? "checked" : ""}> ${esc(person.name)}</label>`;
  }).join("");
}

function shareWho() {
  const names = state.people.filter((person) => state.shareIds.includes(person.id)).map((person) => person.name);
  if (names.length > 1) {
    const last = names[names.length - 1];
    const listed = names.length === 2 ? `${names[0]} and ${last}` : `${names.slice(0, -1).join(", ")}, and ${last}`;
    return `${listed} each get this workout. Replace the address in the shortcut with the one below.`;
  }
  return names.length ? `${names[0]} gets this workout.` : "Pick at least one person.";
}

function loadShareUrl() {
  const request = ++state.shareRequest;
  const ids = state.shareIds.length ? state.shareIds : [state.personId];
  const query = ids.map((id) => `person_id=${encodeURIComponent(id)}`).join("&");
  api(`/api/share-link?${query}`).then((info) => {
    if (request !== state.shareRequest) return;
    state.shareUrl = info.url || `${location.origin}/share/${info.token}`;
    paintOverlay();
  }).catch((err) => {
    if (request !== state.shareRequest) return;
    state.sheet = null;
    showError(err.message || "That didn't go through.");
    paintOverlay();
  });
}

function renderSheet() {
  if (state.sheet === "guest-day") return renderGuestDaySheet();
  if (state.sheet === "share") return renderShareSheet();
  if (state.sheet !== "people") return "";
  const picks = state.people.map((person) => (
    `<button type="button" class="secondary" data-act="pick-person" data-id="${person.id}">${esc(person.name)}${person.id === state.personId ? " · this phone" : ""}</button>`
  )).join("");
  const mine = me();
  return `<div class="sheet-back">
    <div class="sheet stack" role="dialog" aria-modal="true" aria-label="People">
      <h2>People</h2>
      <p class="muted">Each person's days stay with their name. This phone remembers who you picked.</p>
      ${picks}
      <form class="stack" data-act="add-person">
        <input name="name" maxlength="40" placeholder="New person" required autocomplete="name">
        <button class="primary" type="submit">Add person</button>
      </form>
      ${mine ? `<form class="stack" data-act="rename">
        <input name="name" maxlength="40" value="${esc(mine.name)}" required>
        <button class="secondary" type="submit">Rename ${esc(mine.name)}</button>
      </form>
      <button type="button" class="danger" data-act="ask-delete-person" data-id="${mine.id}" data-name="${esc(mine.name)}">Remove ${esc(mine.name)}</button>` : ""}
      <a class="linkish" href="/admin">Admin</a>
      <button type="button" class="secondary" data-act="close-sheet">Close</button>
    </div>
  </div>`;
}

function renderConfirm() {
  const ask = state.confirm;
  if (!ask) return "";
  return `<div class="sheet-back">
    <div class="sheet stack confirm" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title">
      <h2 id="confirm-title">${esc(ask.title)}</h2>
      <p>${esc(ask.body)}</p>
      <button type="button" class="danger" data-act="confirm-yes">${esc(ask.yes)}</button>
      <button type="button" class="secondary" data-act="confirm-no">${esc(ask.no || "Keep it")}</button>
    </div>
  </div>`;
}

function renderAdmin() {
  const info = state.admin;
  const people = info ? info.people.map((person) => (
    `<div class="card stack">
      <strong>${esc(person.name)}</strong>
      <span class="muted">${person.days} day${person.days === 1 ? "" : "s"} logged</span>
      <button type="button" class="danger" data-act="ask-delete-person" data-id="${person.id}" data-name="${esc(person.name)}">Remove ${esc(person.name)}</button>
    </div>`
  )).join("") : "";
  const counts = info ? `${info.people.length} people · ${info.days} days · ${info.meals} meals · ${info.workouts} workouts` : "";
  return `${banners()}
    <section class="stack">
      <h1>Admin</h1>
      <p class="lede">Everything lives in one database. Export it before you replace it. Anyone on your Wi-Fi who opens this page can do that.</p>
      <p class="muted">${esc(counts)}</p>
      <button type="button" class="primary" data-act="export-backup">Export full backup</button>
      <form class="card stack" data-act="import-backup">
        <h2>Import</h2>
        <p>This replaces every person and every day with the file. Type REPLACE to confirm.</p>
        <label class="field">Backup file
          <input id="import-file" name="file" type="file" accept="application/json,.json" required>
        </label>
        <label class="field">Confirmation
          <input id="import-word" name="word" autocomplete="off" placeholder="REPLACE">
        </label>
        <button id="import-go" class="danger" type="submit" disabled>Replace all data</button>
      </form>
      <h2>People</h2>
      <p class="muted">Removing a person deletes their meals, workouts, readings, and notes.</p>
      ${people || `<p class="empty">No one yet.</p>`}
      <a class="linkish" href="/">Back to the log</a>
    </section>`;
}

function paintOverlay() {
  document.getElementById("overlay").innerHTML = renderSheet() + renderConfirm();
}

function paint() {
  const app = document.getElementById("app");
  const nav = document.getElementById("nav");
  document.body.classList.toggle("busy", state.busy);
  document.body.classList.toggle("advent", Boolean(state.journey) || (state.tab === "advent" && !isAdmin()));
  document.body.classList.toggle("race", state.tab === "race" && !isAdmin());
  document.querySelector('meta[name="theme-color"]').setAttribute("content", document.body.classList.contains("race") ? "#008a32" : document.body.classList.contains("advent") ? "#0e1524" : "#0f6e6b");
  if (state.journey && !isAdmin()) {
    nav.hidden = true;
    app.innerHTML = renderJourneyPage();
    if (state.scrollPending) {
      app.scrollTop = 0;
      state.scrollPending = false;
    }
    paintOverlay();
    return;
  }
  if (isAdmin()) {
    nav.hidden = true;
    app.innerHTML = renderAdmin();
    paintOverlay();
    return;
  }
  if (!state.personId && state.tab !== "advent" && state.tab !== "race") {
    nav.hidden = true;
    document.title = "Daily";
    app.innerHTML = banners() + renderWelcome();
    paintOverlay();
    return;
  }
  nav.hidden = false;
  nav.querySelectorAll("[data-tab]").forEach((button) => {
    const on = button.dataset.tab === state.tab;
    button.classList.toggle("on", on);
    if (on) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  const screens = { today: renderToday, calendar: renderCalendar, progress: renderProgress, advent: renderAdvent, race: renderRace };
  const draw = screens[state.tab] || renderToday;
  app.innerHTML = draw();
  if (state.scrollPending) {
    app.scrollTop = 0;
    state.scrollPending = false;
  }
  paintOverlay();
}

async function go(date, tab) {
  if (state.busy) return;
  if (date) state.date = date;
  if (tab) state.tab = tab;
  state.sheet = null;
  state.confirm = null;
  clearBanners();
  state.scrollPending = true;
  await refresh();
}

async function saveFeeling(feeling) {
  if (state.busy || !state.day) return;
  const previous = state.day.feeling || "";
  const next = previous === feeling ? "" : feeling;
  setBusy(true);
  clearBanners();
  try {
    const saved = await api(dayPath(), {
      method: "PUT",
      body: storedScalars({ feeling: next, notes: notesValue() }),
    });
    remember(saved, "feeling");
    showNotice(saved.feeling ? "Feeling saved." : "Feeling cleared.");
    const notes = document.querySelector("#app [name=notes]");
    if (notes && document.activeElement !== notes) notes.value = saved.notes || "";
  } catch (err) {
    paintFeelings(previous);
    if (state.day) state.day.feeling = previous;
    showError(err.message || "That didn't go through. Try again.");
  } finally {
    setBusy(false);
  }
}

let countGoal = null;
let countFlight = false;

function queueCounts() {
  countGoal = {
    water: readShown("[data-water-count]", state.day && state.day.water_glasses),
  };
  if (countFlight) return;
  flushCounts();
}

async function flushCounts() {
  countFlight = true;
  setBusy(true);
  clearBanners();
  try {
    let saved = state.day;
    while (countGoal) {
      const goal = countGoal;
      countGoal = null;
      saved = await api(dayPath(), {
        method: "PUT",
        body: storedScalars({
          water_glasses: goal.water || null,
          notes: notesValue(),
        }),
      });
      state.day = saved;
    }
    remember(saved, "counts");
    showNotice(saved.water_glasses ? "Water saved." : "Water cleared.");
  } catch (err) {
    countGoal = null;
    paintWater(state.day.water_glasses || 0);
    const status = document.getElementById("status");
    if (status) status.textContent = statusText(state.day);
    showError(err.message || "That didn't go through. Try again.");
  } finally {
    countFlight = false;
    setBusy(false);
  }
}

function saveWater(delta) {
  if (!state.day) return;
  if (state.busy && !countFlight) return;
  const shown = readShown("[data-water-count]", state.day.water_glasses);
  const next = Math.min(40, Math.max(0, shown + delta));
  if (next === shown) return;
  paintWater(next);
  queueCounts();
}

function readSleep(data) {
  const raw = String(data.get("sleep_hours") ?? "").trim();
  if (!raw) return null;
  const value = Number(raw);
  if (!Number.isFinite(value)) throw new Error("Hours should be a number.");
  return value;
}

async function saveSection(work, what) {
  if (state.busy) return;
  setBusy(true);
  clearBanners();
  try {
    const saved = await work();
    remember(saved, what);
    const savedLabel = {
      notes: "Note saved.",
      meals: "Meals saved.",
      body: "Readings saved.",
      workouts: "Session saved.",
      sleep: saved.sleep_hours ? "Sleep saved." : "Sleep cleared.",
    }[what];
    if (savedLabel) showNotice(savedLabel);
  } catch (err) {
    showError(err.message || "That didn't go through. Try again.");
  } finally {
    setBusy(false);
  }
}

function blankMeals() {
  return [1, 2, 3, 4, 5, 6].map((slot) => ({ slot, protein: "", side: "" }));
}

function readMeals(data) {
  return {
    meals: [1, 2, 3, 4, 5, 6].map((slot) => ({
      slot,
      protein: String(data.get(`protein-${slot}`) || ""),
      side: String(data.get(`side-${slot}`) || ""),
    })),
  };
}

function readGuestNumber(raw, message) {
  const text = String(raw ?? "").trim();
  if (!text) return null;
  const value = Number(text);
  if (!Number.isFinite(value)) throw new Error(message);
  return value;
}

async function startJourney(name) {
  if (state.busy) return;
  setBusy(true);
  clearBanners();
  try {
    const created = await api(`/api/journeys?today=${encodeURIComponent(todayISO())}`, {
      method: "POST",
      body: { name },
    });
    history.pushState({ journey: created.token }, "", `/journey/${created.token}`);
    state.journey = { token: created.token };
    state.guest = created;
    state.sheet = null;
    state.scrollPending = true;
    state.notice = `${created.name}'s road is ready. Tap a day to add miles.`;
    paint();
  } catch (err) {
    showError(err.message || "That didn't go through.");
  } finally {
    setBusy(false);
  }
}

async function saveGuestDay(loggedOn, miles, minutes) {
  if (state.busy || !state.journey || !state.journey.token) return;
  const top = document.getElementById("app")?.scrollTop || 0;
  setBusy(true);
  clearBanners();
  try {
    state.guest = await api(
      `/api/journeys/${state.journey.token}/${loggedOn}?today=${encodeURIComponent(todayISO())}`,
      { method: "PUT", body: { miles, minutes } },
    );
    state.sheet = null;
    state.error = "";
    state.notice = miles || minutes ? `${shortDate(loggedOn)} saved.` : `${shortDate(loggedOn)} cleared.`;
    paint();
    const scroller = document.getElementById("app");
    if (scroller) scroller.scrollTop = top;
  } catch (err) {
    state.error = err.message || "That didn't go through.";
    paintOverlay();
  } finally {
    setBusy(false);
  }
}

async function onSubmit(act, data) {
  if (act === "start-journey") {
    await startJourney(String(data.get("name") || ""));
    return;
  }
  if (act === "save-guest-day") {
    const miles = readGuestNumber(data.get("miles"), "Miles should be a number.");
    const minutes = readGuestNumber(data.get("minutes"), "Minutes should be a whole number.");
    if (minutes != null && !Number.isInteger(minutes)) throw new Error("Minutes should be a whole number.");
    await saveGuestDay(String(data.get("date") || ""), miles, minutes);
    return;
  }
  if (act === "welcome" || act === "add-person") {
    const created = await api("/api/people", { method: "POST", body: { name: String(data.get("name") || "") } });
    if (act === "welcome" || !state.personId) setPerson(created.id);
    state.sheet = act === "add-person" ? "people" : null;
    state.notice = act === "add-person" ? `${created.name} is on the tracker.` : "";
    return;
  }
  if (act === "rename") {
    const updated = await api(`/api/people/${state.personId}`, {
      method: "PATCH",
      body: { name: String(data.get("name") || "") },
    });
    setPerson(updated.id);
    state.sheet = null;
    state.notice = `Renamed to ${updated.name}.`;
    return;
  }
  if (act === "save-notes") {
    await saveSection(async () => api(dayPath(), {
      method: "PUT",
      body: storedScalars({ notes: String(data.get("notes") || "") }),
    }), "notes");
    return;
  }
  if (act === "save-meals") {
    await saveSection(async () => api(`${dayPath()}/meals`, { method: "PUT", body: readMeals(data) }), "meals");
    return;
  }
  if (act === "save-sleep") {
    await saveSection(async () => api(dayPath(), {
      method: "PUT",
      body: storedScalars({ sleep_hours: readSleep(data), notes: notesValue() }),
    }), "sleep");
    return;
  }
  if (act === "save-body") {
    await saveSection(async () => api(dayPath(), {
      method: "PUT",
      body: storedScalars({
        weight_lb: readNumber(data, "weight_lb"),
        systolic: readWhole(data, "systolic", "The top number"),
        diastolic: readWhole(data, "diastolic", "The bottom number"),
        pulse: readWhole(data, "pulse", "Pulse"),
        notes: notesValue(),
      }),
    }), "body");
    return;
  }
  if (act === "add-workout") {
    const minutes = readWhole(data, "minutes", "Minutes");
    await saveSection(async () => api(`${dayPath()}/workouts`, {
      method: "POST",
      body: {
        kind: String(data.get("kind") || "cardio"),
        minutes: minutes == null ? 30 : minutes,
        notes: String(data.get("notes") || ""),
      },
    }), "workouts");
    return;
  }
  if (act === "import-backup") {
    const file = data.get("file");
    if (!file || !file.text) throw new Error("Choose a backup file.");
    let payload;
    try {
      payload = JSON.parse(await file.text());
    } catch (err) {
      throw new Error("That file isn't JSON.");
    }
    const result = await api("/api/admin/import", { method: "POST", body: payload });
    state.notice = `Restored ${result.people} people and ${result.days} days.`;
  }
}

function askRemove(title, body, yes, act, data) {
  state.confirm = { title, body, yes, act, data, no: "Keep it" };
  state.sheet = null;
  paintOverlay();
}

async function confirmYes() {
  const ask = state.confirm;
  if (!ask) return;
  state.confirm = null;
  if (ask.act === "delete-person") {
    const id = Number(ask.data.id);
    await api(`/api/people/${id}`, { method: "DELETE" });
    if (state.personId === id) clearPerson();
    state.notice = `${ask.data.name} was removed.`;
    await refresh();
    return;
  }
  if (ask.act === "delete-workout") {
    const saved = await api(`/api/workouts/${ask.data.id}`, { method: "DELETE" });
    remember(saved, "workouts");
    paintOverlay();
  }
}

document.addEventListener("click", (event) => {
  if (event.target.classList && event.target.classList.contains("sheet-back")) {
    state.sheet = null;
    state.confirm = null;
    paintOverlay();
    return;
  }
  const tab = event.target.closest("#nav [data-tab]");
  if (tab) {
    const next = tab.dataset.tab;
    if (!state.personId && next !== "advent" && next !== "race") {
      state.tab = "calendar";
      if (adventPath() || racePath()) history.pushState({ tab: "calendar" }, "", "/");
      refresh();
      return;
    }
    const want = next === "advent" ? "/advent" : next === "race" ? "/5k" : "/";
    const here = adventPath() ? "/advent" : racePath() ? "/5k" : "/";
    if (here !== want) history.pushState({ tab: next }, "", want);
    go(null, next);
    return;
  }
  const button = event.target.closest("[data-act]");
  if (!button) return;
  const act = button.dataset.act;
  if (act === "share-person") return;
  if (act === "jump") {
    document.getElementById(button.dataset.target)?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  if (act === "feeling") {
    saveFeeling(button.dataset.feeling || "");
    return;
  }
  if (act === "water") {
    saveWater(Number(button.dataset.delta));
    return;
  }
  if (act === "open-share") {
    state.sheet = "share";
    state.confirm = null;
    state.shareCopied = false;
    state.shareIds = state.personId ? [state.personId] : [];
    state.shareUrl = "";
    paintOverlay();
    loadShareUrl();
    return;
  }
  if (act === "copy-share") {
    const input = document.getElementById("share-url");
    if (!input) return;
    input.focus();
    input.select();
    input.setSelectionRange(0, input.value.length);
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch (err) {
      copied = false;
    }
    const finish = (ok) => {
      state.shareCopied = ok;
      paintOverlay();
      if (!ok) showError("Select the address and copy it.");
    };
    if (copied || !navigator.clipboard) {
      finish(copied);
      return;
    }
    navigator.clipboard.writeText(input.value).then(() => finish(true)).catch(() => finish(false));
    return;
  }
  if (act === "sheet") {
    const name = button.dataset.sheet || "";
    state.sheet = state.sheet === name || !name ? null : name;
    state.confirm = null;
    paintOverlay();
    return;
  }
  if (act === "close-sheet" || act === "confirm-no") {
    state.sheet = null;
    state.confirm = null;
    paintOverlay();
    return;
  }
  if (act === "pick-person") {
    setPerson(Number(button.dataset.id));
    state.sheet = null;
    state.scrollPending = true;
    clearBanners();
    refresh();
    return;
  }
  if (act === "shift-day") {
    go(shiftDay(state.date, Number(button.dataset.delta)));
    return;
  }
  if (act === "shift-month") {
    go(shiftMonth(state.date, Number(button.dataset.delta)));
    return;
  }
  if (act === "pick-day") {
    state.date = button.dataset.date;
    state.sheet = null;
    state.confirm = null;
    clearBanners();
    refresh().then(() => {
      document.querySelector(".day-panel")?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    return;
  }
  if (act === "go-today") {
    const next = state.tab === "progress" || state.tab === "advent" || state.tab === "race" ? "today" : state.tab;
    if ((state.tab === "advent" && adventPath()) || (state.tab === "race" && racePath())) {
      history.pushState({ tab: next }, "", "/");
    }
    go(todayISO(), next);
    return;
  }
  if (act === "open-advent") {
    history.pushState({ tab: "advent" }, "", "/advent");
    go(state.date || todayISO(), "advent");
    return;
  }
  if (act === "open-race") {
    history.pushState({ tab: "race" }, "", "/5k");
    go(state.date || todayISO(), "race");
    return;
  }
  if (act === "open-shared-journey") {
    history.pushState({ journey: true }, "", "/journey");
    state.journey = { token: "" };
    state.sheet = null;
    state.scrollPending = true;
    clearBanners();
    refresh();
    return;
  }
  if (act === "guest-day") {
    state.sheet = "guest-day";
    state.guestDate = button.dataset.date;
    state.error = "";
    paintOverlay();
    document.getElementById("guest-miles")?.focus();
    return;
  }
  if (act === "clear-guest-day") {
    saveGuestDay(button.dataset.date, null, null);
    return;
  }
  if (act === "copy-journey") {
    const input = document.getElementById("journey-url");
    if (!input) return;
    input.focus();
    input.select();
    input.setSelectionRange(0, input.value.length);
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch (err) {
      copied = false;
    }
    const finish = (ok) => {
      button.textContent = ok ? "Copied" : "Copy";
      if (!ok) showError("Select the address and copy it.");
    };
    if (copied || !navigator.clipboard) {
      finish(copied);
      return;
    }
    navigator.clipboard.writeText(input.value).then(() => finish(true)).catch(() => finish(false));
    return;
  }
  if (act === "race-day" || act === "advent-day") {
    const prefix = act === "race-day" ? "race" : "advent";
    const stop = document.getElementById(`${prefix}-${button.dataset.date}`);
    const scroller = document.getElementById("app");
    if (stop && scroller) {
      const top = stop.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop - 8;
      scroller.scrollTo({ top, behavior: "smooth" });
    }
    return;
  }
  if (act === "log-day") {
    go(state.date, "today");
    return;
  }
  if (act === "open-day") {
    go(button.dataset.date, "today");
    return;
  }
  if (act === "reload") {
    refresh();
    return;
  }
  if (act === "pick-workout-photo") {
    document.getElementById("workout-photo")?.click();
    return;
  }
  if (act === "ask-delete-person") {
    askRemove(
      `Remove ${button.dataset.name}?`,
      "Their meals, workouts, weight, blood pressure, and notes are deleted with them.",
      "Remove",
      "delete-person",
      { id: button.dataset.id, name: button.dataset.name },
    );
    return;
  }
  if (act === "ask-delete-workout") {
    askRemove("Remove this session?", "The rest of the day stays.", "Remove", "delete-workout", { id: button.dataset.id });
    return;
  }
  if (act === "confirm-yes") {
    if (state.busy) return;
    setBusy(true);
    clearBanners();
    confirmYes().catch((err) => {
      showError(err.message || "Something went wrong.");
      paintOverlay();
    }).finally(() => setBusy(false));
    return;
  }
  if (act === "export-backup") {
    if (state.busy) return;
    setBusy(true);
    clearBanners();
    api("/api/admin/export").then((payload) => {
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "daily-backup.json";
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      state.notice = "Backup downloaded.";
      paint();
    }).catch((err) => {
      showError(err.message || "Something went wrong.");
    }).finally(() => setBusy(false));
  }
});

document.addEventListener("submit", (event) => {
  const form = event.target;
  if (!(form instanceof HTMLFormElement) || !form.dataset.act) return;
  event.preventDefault();
  const act = form.dataset.act;
  const data = new FormData(form);
  const pending = onSubmit(act, data);
  if (act === "save-notes" || act === "save-meals" || act === "save-body" || act === "save-sleep" || act === "add-workout") {
    pending.catch((err) => showError(err.message || "Something went wrong."));
    return;
  }
  if (act === "start-journey" || act === "save-guest-day") {
    pending.catch((err) => {
      if (act === "save-guest-day") {
        state.error = err.message || "That didn't go through.";
        paintOverlay();
        return;
      }
      showError(err.message || "That didn't go through.");
    });
    return;
  }
  run(() => pending);
});

async function addWorkoutPhoto(file) {
  if (state.busy || !state.personId) return;
  setBusy(true);
  clearBanners();
  try {
    const body = new FormData();
    body.append("picture", file);
    body.append("file_time", localStamp(new Date(file.lastModified || Date.now())));
    body.append("phone_time", localStamp(new Date()));
    const response = await fetch(`/api/people/${state.personId}/workout-photo`, { method: "POST", body });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      let detail = payload.detail || "That picture didn't go through.";
      if (Array.isArray(detail)) detail = detail.map((item) => item.msg || "").filter(Boolean).join(" ");
      throw new Error(typeof detail === "string" ? detail : "That picture didn't go through.");
    }
    state.date = payload.date;
    if (state.tab === "progress") state.tab = "today";
    const when = payload.taken_at ? ` at ${formatClock(payload.taken_at)}` : "";
    state.notice = `${payload.activity} added for ${shortDate(payload.date)}${when}.`;
    await refresh();
  } catch (err) {
    showError(err.message || "That picture didn't go through.");
  } finally {
    setBusy(false);
  }
}

document.addEventListener("change", (event) => {
  const input = event.target;
  if (input instanceof HTMLInputElement && input.dataset.act === "share-person") {
    const id = Number(input.dataset.id);
    const ids = new Set(state.shareIds);
    if (input.checked) ids.add(id);
    else ids.delete(id);
    if (!ids.size) {
      input.checked = true;
      return;
    }
    state.shareIds = [...ids];
    state.shareCopied = false;
    state.shareUrl = "";
    paintOverlay();
    loadShareUrl();
    return;
  }
  if (!(input instanceof HTMLInputElement) || input.id !== "workout-photo") return;
  const file = input.files && input.files[0];
  input.value = "";
  if (file) addWorkoutPhoto(file);
});

document.addEventListener("input", (event) => {
  if (event.target.id !== "import-word") return;
  const button = document.getElementById("import-go");
  if (button) button.disabled = event.target.value.trim() !== "REPLACE";
});

function adventPath() {
  return location.pathname === "/advent" || location.pathname === "/advent/";
}

function racePath() {
  return location.pathname === "/5k" || location.pathname === "/5k/";
}

function journeyRoute() {
  const path = location.pathname.replace(/\/+$/, "") || "/";
  if (path === "/journey") return { token: "" };
  const match = path.match(/^\/journey\/([A-Za-z0-9_-]+)$/);
  if (match) return { token: match[1] };
  return null;
}

state.date = todayISO();
state.journey = journeyRoute();
if (adventPath()) state.tab = "advent";
if (racePath()) state.tab = "race";
const askedDate = new URLSearchParams(location.search).get("date");
if (parseISODate(askedDate)) state.date = askedDate;
const savedPerson = Number(localStorage.getItem("healthPersonId") || "");
if (savedPerson) {
  state.personId = savedPerson;
  document.cookie = `daily_person=${savedPerson}; Path=/; Max-Age=31536000; SameSite=Lax`;
}
document.getElementById("app").innerHTML = `<p class="muted">Loading…</p>`;
window.addEventListener("popstate", () => {
  state.journey = journeyRoute();
  state.sheet = null;
  state.confirm = null;
  if (state.journey) {
    refresh();
    return;
  }
  go(null, adventPath() ? "advent" : racePath() ? "race" : "calendar");
});
refresh();
