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
  servers: { key: "name", dir: "asc" },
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

function show(hash) {
  let [page, ...rest] = String(hash || "").split("/");
  if (!pages[page]) page = "overview";
  current = page;
  $$(".page").forEach(p => p.classList.toggle("hidden", p.id !== `page-${page}`));
  $$(".sidebar a").forEach(a => a.classList.toggle("active", a.dataset.page === page));
  document.body.classList.remove("nav-open");
  pages[page](decodeURIComponent(rest.join("/")));
}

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
  if (current === "overview") renderOverview();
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
$("#people tbody").addEventListener("click", async e => {
  const row = e.target.closest("tr[data-id]");
  if (!row) return;
  personId = row.dataset.id;
  $$("#people tbody tr").forEach(r => r.classList.toggle("selected", r === row));
  $("#person-head").textContent = row.querySelector("b").textContent;
  $("#person").innerHTML = '<span class="muted">loading…</span>';
  $("#person-actions").classList.remove("hidden");
  try {
    const p = await api(`/api/person/${personId}`);
    $("#person").innerHTML = md(p.memory) + (p.feelings ? `\n\n${md(p.feelings)}` : "");
  } catch (err) { $("#person").textContent = err.message; }
});
$("#person-actions").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-pcmd]");
  if (!btn || !personId) return;
  if (btn.dataset.confirm && !confirm(btn.dataset.confirm)) return;
  const cmd = btn.dataset.pcmd.includes("{id}") ? btn.dataset.pcmd.replace("{id}", personId) : `${btn.dataset.pcmd} ${personId}`;
  btn.disabled = true;
  try { toast(await run(cmd)); } catch (err) { toast(err.message); }
  btn.disabled = false;
  loadPeople();
});


let serverRows = [];

async function loadServers() {
  let data;
  try { data = await api("/api/servers"); } catch { return; }
  serverRows = data.servers.map(s => ({
    ...s,
    channel_count: s.channels.length,
    joins_vc: s.voice_excluded ? 0 : 1,
    sleeps: s.sleep_excluded ? 0 : 1,
    instant: s.no_delay ? 1 : 0,
  }));
  renderServers();
}

function renderServers() {
  markSort("servers");
  $("#servers tbody").innerHTML = sortRows(serverRows, sorts.servers).map(s => `
    <tr data-id="${s.id}">
      <td><b>${esc(s.name)}</b><div class="muted">${s.id}${s.away ? ` · ${esc(s.away)}` : ""}</div></td>
      <td>${s.members ?? "–"}</td>
      <td><select data-act="mode">${["safe", "normal", "unrestricted"].map(m => `<option${m === s.mode ? " selected" : ""}>${m}</option>`).join("")}</select></td>
      <td><select data-act="media" title="strict: gifs up to pg, safe search strict. moderate: pg-13. off: no filter, only in age-restricted channels where everyone is a known adult">${["strict", "moderate", "off"].map(m => `<option${m === s.media ? " selected" : ""}>${m}</option>`).join("")}</select></td>
      <td>${s.channels.map(c => `#${esc(c.name)}`).join(", ") || '<span class="muted">none</span>'}</td>
      <td><input type="checkbox" data-act="voice"${s.voice_excluded ? "" : " checked"}></td>
      <td><input type="checkbox" data-act="sleep"${s.sleep_excluded ? "" : " checked"}></td>
      <td><input type="checkbox" data-act="instant" title="no reading or typing delays, no typing indicator, no slowing down in busy chats"${s.no_delay ? " checked" : ""}></td>
      <td class="nowrap"><button class="ghost" data-act="channels">channels</button> <button class="ghost" data-act="notes">notes</button> <button class="ghost" data-act="setup" title="rules, questions and onboarding the server still wants">setup</button> <a class="btn ghost" href="#gate/${s.id}" title="verify buttons, captchas and whatever else the server puts in front of new people">get in</a> <button class="danger" data-act="leave">leave</button></td>
    </tr>`).join("");
}

$("#servers tbody").addEventListener("change", async e => {
  const row = e.target.closest("tr[data-id]");
  const id = row.dataset.id, act = e.target.dataset.act;
  const cmd = act === "mode" ? `modeset ${e.target.value} ${id}`
    : act === "media" ? `mediafilter ${e.target.value} ${id}`
    : act === "voice" ? `${e.target.checked ? "yesvoice" : "novoice"} ${id}`
    : act === "sleep" ? `${e.target.checked ? "sleepinclude" : "sleepexclude"} ${id}`
    : act === "instant" ? `${e.target.checked ? "nodelay" : "yesdelay"} ${id}` : null;
  if (!cmd) return;
  try { toast(await run(cmd)); } catch (err) { toast(err.message); }
  loadServers();
});
$("#servers tbody").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-act=notes]");
  if (!btn) return;
  const row = btn.closest("tr");
  $("#server-head").textContent = `What she knows about ${row.querySelector("b").textContent}`;
  $("#server-notes").innerHTML = '<span class="muted">loading…</span>';
  try { $("#server-notes").innerHTML = md(await run(`mem ${row.dataset.id}`)); } catch (err) { $("#server-notes").textContent = err.message; }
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


let settingsLoaded = false;

function field(o) {
  const v = o.value;
  if (o.kind === "bool") return `<input type="checkbox"${v ? " checked" : ""}>`;
  if (o.kind === "choice") return `<select>${o.choices.map(c => `<option${String(v) === c ? " selected" : ""}>${esc(c)}</option>`).join("")}</select>`;
  if (o.kind === "int" || o.kind === "float") return `<input type="number" step="${o.kind === "int" ? 1 : "any"}" value="${esc(v)}">`;
  if (o.kind === "range") return `<input type="number" step="any" data-i="0" value="${esc(v?.[0])}"> to <input type="number" step="any" data-i="1" value="${esc(v?.[1])}">`;
  if (o.kind === "list") return `<textarea placeholder="one per line">${esc((v || []).join("\n"))}</textarea>`;
  const text = v === null || v === undefined ? "" : String(v);
  return text.length > 70 ? `<textarea>${esc(text)}</textarea>` : `<input value="${esc(text)}">`;
}

function valueOf(o, box) {
  if (o.kind === "bool") return $("input", box).checked;
  if (o.kind === "choice") return $("select", box).value;
  if (o.kind === "int") return parseInt($("input", box).value, 10);
  if (o.kind === "float") return parseFloat($("input", box).value);
  if (o.kind === "range") return $$("input", box).map(i => Number(i.value));
  if (o.kind === "list") {
    const items = $("textarea", box).value.split("\n").map(s => s.trim()).filter(Boolean);
    const numeric = o.live_list || (o.default.length && o.default.every(x => typeof x === "number"));
    return numeric ? items.map(Number) : items;
  }
  return ($("input", box) || $("textarea", box)).value;
}

async function loadSettings() {
  if (settingsLoaded) return;
  let data;
  try { data = await api("/api/config"); } catch { return; }
  settingsLoaded = true;
  $("#settings-file").textContent = data.file;
  const root = $("#settings");
  root.innerHTML = "";
  for (const section of data.sections) {
    const details = document.createElement("details");
    details.className = "section";
    details.innerHTML = `<summary>${esc(section.title)} <span class="muted">(${section.options.length})</span></summary>`;
    for (const o of section.options) {
      const row = document.createElement("div");
      row.className = "opt";
      row.dataset.search = `${o.key} ${o.doc}`.toLowerCase();
      row.innerHTML = `<div class="key">${esc(o.key)}</div><div class="field">${field(o)}<span class="state"></span></div><div class="doc">${esc(o.doc)}</div>`;
      const save = async () => {
        const state = $(".state", row);
        state.className = "state";
        state.textContent = "saving…";
        try {
          const r = await api("/api/config", { key: o.key, value: valueOf(o, row) });
          o.value = r.value;
          state.className = "state ok";
          state.textContent = "saved";
          row.classList.add("changed");
          $("#settings-notice").classList.remove("hidden");
        } catch (err) {
          state.className = "state err";
          state.textContent = err.message;
        }
      };
      $$("input, select, textarea", row).forEach(el => el.addEventListener("change", save));
      details.appendChild(row);
    }
    root.appendChild(details);
  }
}

$("#settings-q").addEventListener("input", e => {
  const q = e.target.value.trim().toLowerCase();
  $$("#settings .section").forEach(section => {
    let any = false;
    $$(".opt", section).forEach(row => {
      const hit = !q || row.dataset.search.includes(q);
      row.classList.toggle("hidden", !hit);
      any = any || hit;
    });
    section.classList.toggle("hidden", !any);
    section.open = Boolean(q) && any;
  });
});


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


pages.overview = () => { renderOverview(); loadTimeline(); };
pages.activity = () => { const box = $("#log"); box.scrollTop = box.scrollHeight; };
pages.commands = () => { loadCommands(); $("#console-text").focus(); };
pages.people = loadPeople;
pages.servers = loadServers;
pages.stats = loadStats;
resort.people = loadPeople;
resort.servers = renderServers;
resort.jobs = renderJobs;
pages.settings = loadSettings;

function boot() {
  loadSummary().then(() => show(location.hash.slice(1) || "overview"));
  startStream();
  setInterval(loadSummary, 5000);
  setInterval(() => { if (current === "overview") loadTimeline(); }, 60000);
  setInterval(() => { if (current === "stats") loadStats(); }, 15000);
}
