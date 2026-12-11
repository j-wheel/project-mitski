"use strict";


const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
let prefix = ".";

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Mitski": "1" },
    body: JSON.stringify(body),
  };
  const r = await fetch(path, opts);
  if (r.status === 401) { location.reload(); throw new Error("logged out"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `${r.status}`);
  return data;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function ago(ts) {
  if (!ts) return "never";
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

function relative(ts) {
  const s = ts - Date.now() / 1000;
  if (s <= 0) return ago(ts);
  return s < 3600 ? `in ${Math.max(1, Math.round(s / 60))}m` : s < 86400 ? `in ${Math.round(s / 3600)}h` : `in ${Math.round(s / 86400)}d`;
}

function duration(sec) {
  const m = Math.floor(sec / 60), d = Math.floor(m / 1440), h = Math.floor(m / 60) % 24;
  if (d) return `${d}d ${h}h`;
  return h ? `${h}h ${String(m % 60).padStart(2, "0")}m` : `${m}m`;
}

function md(text) {
  return String(text ?? "").split("\n").map(line => {
    let small = false;
    if (line.startsWith("-# ")) { small = true; line = line.slice(3); }
    let html = esc(line)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
      .replace(/&lt;t:(\d+):[a-zA-Z]&gt;/g, (_, t) => relative(Number(t)))
      .replace(/&lt;@!?(\d+)&gt;/g, "@$1");
    return small ? `<span class="sub">${html}</span>` : html;
  }).join("\n");
}

function toast(text) {
  const el = $("#toast");
  el.textContent = text;
  el.classList.remove("hidden");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.add("hidden"), 5000);
}

async function run(text) {
  const { out } = await api("/api/command", { text });
  return (out || []).join("\n") || "(nothing said back)";
}


const sorts = {
  people: { key: "last_seen", dir: "desc" },
  jobs: { key: "total", dir: "desc" },
};
const resort = {};
const TEXT_COLUMNS = new Set(["name", "job", "mode"]);

function sortRows(rows, { key, dir }) {
  return [...rows].sort((a, b) => {
    const x = a[key], y = b[key];
    const c = typeof x === "string" || typeof y === "string"
      ? String(x ?? "").localeCompare(String(y ?? ""), undefined, { sensitivity: "base", numeric: true })
      : (Number(x) || 0) - (Number(y) || 0);
    return dir === "asc" ? c : -c;
  });
}

function markSort(table) {
  const { key, dir } = sorts[table];
  $$(`#${table} th[data-sort]`).forEach(th => {
    th.classList.toggle("sorted", th.dataset.sort === key);
    th.dataset.dir = th.dataset.sort === key ? dir : "";
  });
}

document.addEventListener("click", e => {
  const th = e.target.closest("th[data-sort]");
  if (!th) return;
  const table = th.closest("table").id, s = sorts[table];
  if (!s) return;
  if (s.key === th.dataset.sort) s.dir = s.dir === "asc" ? "desc" : "asc";
  else { s.key = th.dataset.sort; s.dir = TEXT_COLUMNS.has(s.key) ? "asc" : "desc"; }
  markSort(table);
  resort[table]();
});


const pages = {};
let current = "";
const GROUPS = {
  overview: [["overview", "Overview"]],
  console: [["activity", "Live log"], ["commands", "Commands"]],
  her: [["her", "Her day & mood"]],
  discord: [["discord", "Discord"], ["gate", ""]],
  people: [["people", "Everyone she knows"], ["memory", "Memory"], ["friends", "Friends & requests"]],
  insights: [["graph", "Relationships"], ["words", "Words"], ["chats", "Chat history"]],
  system: [["health", "Health & backups"], ["stats", "Model & GPU"]],
  settings: [["settings", "Settings"]],
};
const GROUP_OF = Object.fromEntries(Object.entries(GROUPS).flatMap(([g, views]) => views.map(([v]) => [v, g])));
const MOVED = {
  servers: rest => `discord${rest ? `/${rest}` : ""}`,
  browse: rest => `discord${rest ? `/${rest}` : ""}`,
  dms: rest => `discord/@me${rest ? `/${rest}` : ""}`,
};
const lastTab = {};

function renderTabs(group, page) {
  const bar = $(`.page-tabs[data-tabs="${group}"]`);
  if (!bar) return;
  bar.innerHTML = GROUPS[group].filter(([, label]) => label)
    .map(([v, label]) => `<a class="tab${v === page ? " on" : ""}" href="#${v}">${esc(label)}</a>`).join("");
}

function show(hash) {
  let [page, ...rest] = String(hash || "").split("/");
  if (MOVED[page]) { location.replace(`#${MOVED[page](rest.join("/"))}`); return; }
  if (!pages[page]) page = "overview";
  current = page;
  const group = GROUP_OF[page] || page;
  lastTab[group] = page;
  $$(".group").forEach(g => g.classList.toggle("hidden", g.id !== `group-${group}`));
  $$(".page").forEach(p => p.classList.toggle("hidden", p.id !== `page-${page}`));
  $$(".sidebar a").forEach(a => a.classList.toggle("active", a.dataset.group === group));
  renderTabs(group, page);
  document.body.classList.remove("nav-open");
  pages[page](decodeURIComponent(rest.join("/")));
}

$("#sidebar").addEventListener("click", e => {
  const a = e.target.closest("a[data-group]");
  const remembered = a && lastTab[a.dataset.group];
  if (remembered && remembered !== "gate" && location.hash.slice(1).split("/")[0] !== remembered) {
    e.preventDefault();
    location.hash = remembered;
  }
});

window.addEventListener("hashchange", () => show(location.hash.slice(1)));
$("#menu").addEventListener("click", () => document.body.classList.toggle("nav-open"));


let summary = null;

async function loadSummary() {
  try {
    summary = await api("/api/summary");
  } catch (e) {
    $("#dot").className = "dot off";
    $("#top-name").textContent = "can't reach her";
    return;
  }
  const s = summary;
  prefix = s.prefix || ".";
  $("#console-prefix").textContent = prefix;
  const state = s.stopping ? "shutting down" : s.paused ? "paused" : s.online ? "online" : "connecting";
  const cls = s.stopping ? "off" : s.paused ? "paused" : s.online ? "on" : "";
  for (const id of ["#dot", "#side-dot"]) $(id).className = `dot ${cls}`;
  $("#top-name").textContent = s.name;
  $("#top-up").textContent = `up ${duration(s.up)}`;
  $("#side-name").textContent = s.name;
  $("#side-state").textContent = s.session ? s.session : state;
  $("#side-doing").textContent = s.doing;
  if (current === "overview") { renderOverview(); loadQueue(); }
}

async function loadQueue() {
  let data;
  try { data = await api("/api/queue"); } catch { return; }
  $("#queue").innerHTML = data.waiting.map(w => `
    <a class="q-item" href="#discord/${w.guild_id || "@me"}/${w.channel_id}">
      <div class="q-who"><b>${esc(w.author)}</b> <span class="muted">${w.guild ? `${esc(w.guild)} · ` : ""}${w.dm ? "dms" : `#${esc(w.channel)}`} · ${ago(w.t)}</span>
      ${w.pace ? `<span class="badge pace" title="her reply pace there">${esc(w.pace)}</span>` : ""}${w.to_her ? '<span class="badge info">to her</span>' : ""}</div>
      <div class="q-text">${esc(w.text)}</div>
      <div class="q-eta muted">${esc(w.eta)}</div>
    </a>`).join("") || '<span class="muted">nothing waiting, she\'s caught up</span>';
}

function renderOverview() {
  const s = summary;
  if (!s) return;
  $("#b-replies").textContent = s.replies_24h;
  $("#b-replies-foot").textContent = `${s.replies} in the last ${s.replies + s.dropped} turns · ${s.dropped} let go`;
  $("#b-messages").textContent = s.messages_24h;
  $("#b-messages-foot").textContent = `${s.servers} servers · ${s.people} people she knows`;
  $("#b-gpu").textContent = `${Math.round(s.gpu_busy * 100)}%`;
  $("#b-gpu-foot").textContent = s.cache === null ? "prompt cache: no replies yet" : `prompt cache ${Math.round(s.cache * 100)}%`;
  $("#b-latency").textContent = s.p50 === null ? "–" : `${s.p50.toFixed(1)}s`;
  $("#b-latency-foot").textContent = s.p95 === null ? "no replies yet" : `p95 ${s.p95.toFixed(1)}s`;
  const m = s.model;
  const rows = [
    ["Status", s.session || (s.stopping ? "shutting down" : s.paused ? "paused" : "online")],
    ["Doing", s.doing],
    ["Mood", s.mood],
    ["Body", s.body || "–"],
    ["Uptime", duration(s.up)],
    ["Memory work waiting", s.downtime],
    ["Drift check", s.drift === null ? "–" : `${s.drift}/5`],
    ["Model", `${m.name || "her model"} · ${m.format} format · ${m.api}`],
    ["Server", `${m.url} · ${m.slots} slot(s)${m.ctx ? ` × ${m.ctx}` : ""}`],
    ["LoRAs", `${m.loras ? "style lora on" : "no style lora"} · ${m.turn_lora ? "turn lora on" : "no turn lora"}`],
    ["Background tasks", s.tasks],
  ];
  $("#now").innerHTML = rows.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
}


let timeline = [];

async function loadTimeline() {
  try { timeline = (await api("/api/timeline")).rows; } catch { return; }
  drawChart();
}

function drawChart() {
  const canvas = $("#chart");
  if (!canvas || !timeline.length || canvas.offsetWidth === 0) return;
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.offsetWidth, h = 220;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const g = canvas.getContext("2d");
  g.scale(dpr, dpr);
  const css = getComputedStyle(document.documentElement);
  const color = n => css.getPropertyValue(n).trim();
  const left = 34, bottom = 22, top = 8, right = 8;
  const plotW = w - left - right, plotH = h - top - bottom;
  const max = Math.max(4, ...timeline.map(r => Math.max(r.messages, r.replies)));
  const gpuMax = Math.max(60, ...timeline.map(r => r.gpu));
  g.clearRect(0, 0, w, h);
  g.font = "11px Segoe UI, Arial, sans-serif";
  g.fillStyle = color("--muted");
  g.strokeStyle = color("--border");
  g.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = top + plotH - (plotH * i) / 4;
    g.beginPath(); g.moveTo(left, y + .5); g.lineTo(w - right, y + .5); g.stroke();
    g.fillText(String(Math.round((max * i) / 4)), 2, y + 4);
  }
  const slot = plotW / timeline.length;
  timeline.forEach((r, i) => {
    const x = left + i * slot;
    const mh = (r.messages / max) * plotH, rh = (r.replies / max) * plotH;
    g.fillStyle = color("--green");
    g.fillRect(x + 1, top + plotH - mh, Math.max(1, slot - 2), mh);
    g.fillStyle = color("--aqua");
    g.fillRect(x + slot * .25, top + plotH - rh, Math.max(1, slot * .5), rh);
    const d = new Date(r.t * 1000);
    if (d.getMinutes() === 0 && d.getHours() % 3 === 0) {
      g.fillStyle = color("--muted");
      g.fillText(`${String(d.getHours()).padStart(2, "0")}:00`, x - 10, h - 6);
    }
  });
  g.strokeStyle = color("--yellow");
  g.lineWidth = 2;
  g.beginPath();
  timeline.forEach((r, i) => {
    const x = left + i * slot + slot / 2, y = top + plotH - (r.gpu / gpuMax) * plotH;
    i ? g.lineTo(x, y) : g.moveTo(x, y);
  });
  g.stroke();
}
window.addEventListener("resize", drawChart);


const LEVELS = { TRACE: 5, DEBUG: 10, INFO: 20, WARNING: 30, ERROR: 40, CRITICAL: 50 };
const MAX_ROWS = 2000;
let paused = false, held = [], logCount = 0;

function logRow(item) {
  const div = document.createElement("div");
  if (item.type === "reply") {
    div.className = "ln reply";
    div.innerHTML = `<span class="t">${new Date(item.t * 1000).toLocaleTimeString()}</span> <span class="nm">said back</span> ${md(item.text)}`;
    return div;
  }
  div.className = `ln ${item.level}`;
  div.dataset.level = item.level;
  div.dataset.text = `${item.name} ${item.msg}`.toLowerCase();
  const time = new Date(item.t * 1000).toLocaleTimeString();
  div.innerHTML = `<span class="t">${time}</span> <span class="lv">${item.level}</span> <span class="nm">${esc(item.name)}</span> ${esc(item.msg)}`;
  return div;
}

function visible(div) {
  if (!div.dataset.level) return true;
  if (LEVELS[div.dataset.level] < LEVELS[$("#log-level").value]) return false;
  const f = $("#log-filter").value.trim().toLowerCase();
  return !f || div.dataset.text.includes(f);
}

function addLog(item) {
  const box = $("#log");
  const row = logRow(item);
  row.classList.toggle("hidden", !visible(row));
  box.appendChild(row);
  while (box.children.length > MAX_ROWS) box.firstChild.remove();
  if ($("#log-follow").checked) box.scrollTop = box.scrollHeight;
  logCount++;
  $("#log-count").textContent = `${logCount} lines`;
  if (item.type === "reply" || LEVELS[item.level] >= LEVELS.INFO) {
    const small = $("#overview-log");
    small.appendChild(logRow(item));
    while (small.children.length > 150) small.firstChild.remove();
    small.scrollTop = small.scrollHeight;
  }
}

function refilter() { $$("#log .ln").forEach(r => r.classList.toggle("hidden", !visible(r))); }
$("#log-level").addEventListener("change", refilter);
$("#log-filter").addEventListener("input", refilter);
$("#log-clear").addEventListener("click", () => { $("#log").innerHTML = ""; logCount = 0; $("#log-count").textContent = ""; });
$("#log-pause").addEventListener("click", e => {
  paused = !paused;
  e.target.textContent = paused ? `resume (${held.length})` : "pause";
  if (!paused) { held.forEach(addLog); held = []; }
});

async function startStream() {
  try {
    const { lines } = await api("/api/logs");
    lines.forEach(addLog);
  } catch { }
  const source = new EventSource("/api/stream");
  source.onmessage = e => {
    const item = JSON.parse(e.data);
    if (item.type === "captcha") { if (typeof showCaptcha === "function") showCaptcha(item.captcha); return; }
    if (item.type === "gate") { if (typeof gateCaught === "function") gateCaught(item.message); return; }
    if (item.type === "modal") { if (typeof showForm === "function") showForm(item.modal); return; }
    if (item.type === "reply") {
      consoleOut(item.text);
      toast(item.text.replace(/\*\*/g, ""));
    }
    if (paused) { held.push(item); $("#log-pause").textContent = `resume (${held.length})`; return; }
    addLog(item);
  };
  source.onerror = () => { $("#dot").className = "dot off"; };
}


const cmdHistory = [];
let historyAt = 0;

function consoleIn(text) {
  const el = document.createElement("div");
  el.className = "in";
  el.textContent = `${prefix}${text.replace(new RegExp(`^\\${prefix}`), "")}`;
  $("#console").appendChild(el);
}

function consoleOut(text) {
  const el = document.createElement("div");
  el.className = "out md";
  el.innerHTML = md(text);
  $("#console").appendChild(el);
  $("#console").scrollTop = $("#console").scrollHeight;
}

$("#console-form").addEventListener("submit", async e => {
  e.preventDefault();
  const input = $("#console-text");
  const text = input.value.trim();
  if (!text) return;
  cmdHistory.push(text);
  historyAt = cmdHistory.length;
  input.value = "";
  consoleIn(text);
  try { consoleOut(await run(text)); } catch (err) { consoleOut(`error: ${err.message}`); }
});

$("#console-text").addEventListener("keydown", e => {
  if (e.key === "ArrowUp" && historyAt > 0) { historyAt--; e.target.value = cmdHistory[historyAt]; e.preventDefault(); }
  if (e.key === "ArrowDown") { historyAt = Math.min(cmdHistory.length, historyAt + 1); e.target.value = cmdHistory[historyAt] || ""; }
});

let commands = [];

async function loadCommands() {
  if (commands.length) return;
  try { commands = (await api("/api/help")).commands; } catch { return; }
  renderCommands();
}

function renderCommands() {
  const f = $("#cmd-filter").value.trim().toLowerCase();
  let html = "", group = "";
  for (const c of commands) {
    const hay = `${c.name} ${c.aliases.join(" ")} ${c.about} ${c.group}`.toLowerCase();
    if (f && !hay.includes(f)) continue;
    if (c.group !== group) { group = c.group; html += `<div class="grp">${esc(group)}</div>`; }
    html += `<div class="cmd" data-name="${esc(c.name)}"><b>${esc(prefix + c.name)}</b> <span class="muted">${esc(c.args)}</span><div>${esc(c.about)}</div></div>`;
  }
  $("#cmd-list").innerHTML = html;
}
$("#cmd-filter").addEventListener("input", renderCommands);
$("#cmd-list").addEventListener("click", e => {
  const cmd = e.target.closest(".cmd");
  if (!cmd) return;
  const input = $("#console-text");
  input.value = `${cmd.dataset.name} `;
  input.focus();
});

document.addEventListener("click", async e => {
  const btn = e.target.closest("button[data-cmd]");
  if (!btn) return;
  if (btn.dataset.confirm && !confirm(btn.dataset.confirm)) return;
  btn.disabled = true;
  try {
    const out = await run(btn.dataset.cmd);
    const box = $("#action-out");
    if (box && current === "overview") box.innerHTML = md(out); else toast(out);
  } catch (err) { toast(`error: ${err.message}`); }
  btn.disabled = false;
  loadSummary();
});


let personId = null, peopleTimer = null;

async function loadPeople() {
  const q = $("#people-q").value.trim();
  const { key, dir } = sorts.people;
  let data;
  try { data = await api(`/api/people?q=${encodeURIComponent(q)}&sort=${key}&dir=${dir}`); } catch { return; }
  markSort("people");
  $("#people-count").textContent = `${data.total} people`;
  const bar = (v, hurt) => `<div class="bar${hurt ? " hurt" : ""}" title="${v}"><span style="width:${Math.max(0, Math.min(100, Math.abs(v)))}%"></span></div>`;
  $("#people tbody").innerHTML = data.people.map(p => `
    <tr class="pick${p.id === personId ? " selected" : ""}" data-id="${p.id}">
      <td><b>${esc(p.name)}</b> <span class="muted">${esc(p.username)}</span>
        ${p.blocked ? '<span class="badge bad">blocked</span>' : ""}${p.ignored && !p.blocked ? '<span class="badge">ignored</span>' : ""}</td>
      <td>${p.talks}</td><td>${p.facts}</td>
      <td title="${p.like}">${p.like}</td><td>${bar(p.trust)}</td><td>${p.hurt ? bar(p.hurt, true) : '<span class="muted">0</span>'}</td>
      <td>${ago(p.last_seen)}</td>
    </tr>`).join("");
}

$("#people-q").addEventListener("input", () => { clearTimeout(peopleTimer); peopleTimer = setTimeout(loadPeople, 250); });
$("#people tbody").addEventListener("click", e => {
  const row = e.target.closest("tr[data-id]");
  if (!row) return;
  personId = row.dataset.id;
  location.hash = `memory/${personId}`;
});


let jobRows = [];

async function loadStats() {
  let data;
  try { data = await api("/api/stats"); } catch { return; }
  jobRows = data.jobs;
  renderJobs();
  $("#stats-lines").innerHTML = md(data.lines.join("\n"));
}

function renderJobs() {
  markSort("jobs");
  const s = v => `${v.toFixed(1)}s`;
  $("#jobs tbody").innerHTML = sortRows(jobRows, sorts.jobs).map(j => `
    <tr><td>${esc(j.job)}${j.background ? ' <span class="badge info">background</span>' : ""}</td>
    <td>${j.calls}</td><td>${s(j.wait)}</td><td>${s(j.max_wait)}</td><td>${s(j.run)}</td>
    <td>${duration(j.total)}</td><td>${j.tokens_in} / ${j.tokens_out}</td><td>${j.dropped || ""}</td></tr>`).join("")
    || '<tr><td colspan="8" class="muted">no model calls yet</td></tr>';
}
$("#stats-refresh").addEventListener("click", loadStats);


$("#logout").addEventListener("click", async () => {
  try { await api("/api/auth/logout", {}); } catch { }
  location.reload();
});

$("#pin-form").addEventListener("submit", async e => {
  e.preventDefault();
  const err = $("#pin-error");
  err.textContent = "";
  const pin = $("#pin-new").value;
  if (pin !== $("#pin-again").value) { err.textContent = "the new PINs aren't the same"; return; }
  try {
    await api("/api/auth/pin", { current: $("#pin-current").value, pin });
    $$("#pin-form input").forEach(i => { i.value = ""; });
    toast("PIN changed, every other browser is logged out");
  } catch (error) { err.textContent = error.message; }
});


pages.overview = () => { renderOverview(); loadTimeline(); loadQueue(); };
pages.activity = () => { const box = $("#log"); box.scrollTop = box.scrollHeight; };
pages.commands = () => { loadCommands(); $("#console-text").focus(); };
pages.people = loadPeople;
pages.stats = loadStats;
resort.people = loadPeople;
resort.jobs = renderJobs;

function boot() {
  loadSummary().then(() => show(location.hash.slice(1) || "overview"));
  startStream();
  setInterval(loadSummary, 5000);
  setInterval(() => { if (current === "overview") loadTimeline(); }, 60000);
  setInterval(() => { if (current === "stats") loadStats(); }, 15000);
}
