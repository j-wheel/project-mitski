"use strict";


const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const GOOD_MOODS = new Set(["happy", "amused", "excited", "affectionate", "flustered", "proud", "content"]);
const MOOD_COLORS = ["#00a65a", "#00c0ef", "#f39c12", "#dd4b39", "#605ca8", "#d81b60", "#39cccc", "#ff851b"];
const CATEGORIES = ["life", "people", "plans", "history", "personality", "likes", "dislikes", "games", "music", "media", "other"];
const FIELDS = ["real_name", "age", "birthday", "pronouns", "location", "hometown", "job", "school", "relationship"];
let peopleOptions = null;

function sizedCanvas(canvas, height) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.offsetWidth || canvas.parentElement.offsetWidth;
  const h = height || canvas.offsetHeight || Number(canvas.getAttribute("height")) || 200;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  canvas.style.height = `${h}px`;
  const g = canvas.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { g, w, h };
}

function clock(ts) {
  return new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function day(ts) {
  return new Date(ts * 1000).toLocaleDateString([], { month: "short", day: "numeric" });
}

async function loadPeopleOptions() {
  if (!peopleOptions) {
    try { peopleOptions = (await api("/api/people/options")).people; } catch { peopleOptions = []; }
  }
  return peopleOptions;
}

async function fillWho(select, keep) {
  if (select.dataset.filled) return;
  select.dataset.filled = "1";
  for (const p of await loadPeopleOptions()) {
    const o = document.createElement("option");
    o.value = p.id;
    o.textContent = p.name;
    select.appendChild(o);
  }
  if (keep) select.value = keep;
}

async function act(cmd, confirmText) {
  if (confirmText && !confirm(confirmText)) return null;
  try {
    const out = await run(cmd);
    toast(out);
    return out;
  } catch (err) {
    toast(`error: ${err.message}`);
    return null;
  }
}


let herData = null;

async function loadHer() {
  try { herData = await api("/api/her"); } catch { return; }
  const h = herData;
  $("#her-doing").textContent = `now: ${h.doing}`;
  $("#her-plan").innerHTML = h.plan ? md(h.plan) : "";
  drawTimeline(h);
  drawMoodBars(h.mood);
  drawMoodChart(h.mood_history);
  drawBody(h.body);
  drawDrift(h.drift);
  $("#tweets").innerHTML = h.tweets.length
    ? h.tweets.slice().reverse().map(t => `<div class="tweet">${esc(t.text)} <span class="muted">${ago(t.t)}</span></div>`).join("")
    : '<span class="muted">no tweets yet</span>';
  $("#practice-line").textContent = h.practice;
}

function drawTimeline(h) {
  const box = $("#timeline");
  const start = h.now - 2 * 3600, end = h.now + 22 * 3600, span = end - start;
  const pct = t => `${Math.max(0, Math.min(100, ((t - start) / span) * 100))}%`;
  let html = "";
  for (let t = Math.ceil(start / 3600) * 3600; t < end; t += 3600) {
    const hr = new Date(t * 1000).getHours();
    if (hr % 3 === 0) html += `<div class="tick" style="left:${pct(t)}"><span>${String(hr).padStart(2, "0")}:00</span></div>`;
  }
  for (const s of h.spells) {
    if (s.end < start || s.start > end) continue;
    const left = Math.max(s.start, start), right = Math.min(s.end, end);
    const width = ((right - left) / span) * 100;
    const label = s.game || s.what;
    html += `<div class="spell ${esc(s.level)}" style="left:${pct(left)};width:${width}%" title="${esc(label)} · ${clock(s.start)}–${clock(s.end)}">${width > 4 ? esc(label) : ""}</div>`;
  }
  html += `<div class="now" style="left:${pct(h.now)}"><span>now</span></div>`;
  box.innerHTML = html + (h.spells.length ? "" : '<div class="muted empty">her routine is off or has nothing planned</div>');
}

function drawMoodBars(mood) {
  if (!mood.length) { $("#mood-bars").innerHTML = '<span class="muted">MOOD is off</span>'; return; }
  $("#mood-bars").innerHTML = mood.slice().sort((a, b) => b.v - a.v).map(m => `
    <div class="meter" title="${esc(m.why || "")}">
      <span class="m-name">${esc(m.name)}</span>
      <div class="bar ${GOOD_MOODS.has(m.name) ? "" : "hurt"}"><span style="width:${Math.round(m.v * 100)}%"></span></div>
      <span class="m-val">${Math.round(m.v * 100)}</span>
    </div>${m.why && m.v >= 0.22 ? `<div class="m-why">${esc(m.why)}</div>` : ""}`).join("");
}

function drawMoodChart(samples) {
  const canvas = $("#mood-chart");
  const { g, w, h } = sizedCanvas(canvas, 220);
  g.clearRect(0, 0, w, h);
  g.fillStyle = css("--muted");
  g.font = "12px Segoe UI, Arial";
  if (samples.length < 2) {
    g.fillText("not enough samples yet, one comes every 10 minutes", 10, 24);
    $("#mood-legend").innerHTML = "";
    return;
  }
  const names = Object.keys(samples[0]).filter(k => k !== "t");
  const top = names.map(n => [n, Math.max(...samples.map(s => s[n]))]).filter(([, m]) => m >= 0.05)
    .sort((a, b) => b[1] - a[1]).slice(0, 6).map(([n]) => n);
  const left = 28, right = 8, topPad = 8, bottom = 20;
  const t0 = samples[0].t, t1 = samples[samples.length - 1].t;
  const x = t => left + ((t - t0) / Math.max(1, t1 - t0)) * (w - left - right);
  const y = v => topPad + (1 - v) * (h - topPad - bottom);
  g.strokeStyle = css("--border");
  for (const v of [0, 0.5, 1]) {
    g.beginPath(); g.moveTo(left, y(v)); g.lineTo(w - right, y(v)); g.stroke();
    g.fillText(String(v * 100), 2, y(v) + 4);
  }
  top.forEach((name, i) => {
    g.strokeStyle = MOOD_COLORS[i % MOOD_COLORS.length];
    g.lineWidth = 2;
    g.beginPath();
    samples.forEach((s, j) => (j ? g.lineTo(x(s.t), y(s[name])) : g.moveTo(x(s.t), y(s[name]))));
    g.stroke();
  });
  g.fillStyle = css("--muted");
  g.fillText(clock(t0), left, h - 4);
  g.fillText(clock(t1), w - right - 40, h - 4);
  $("#mood-legend").innerHTML = top.map((n, i) => `<span class="key" style="background:${MOOD_COLORS[i % MOOD_COLORS.length]}"></span>${esc(n)}`).join(" ");
}

function drawBody(b) {
  const box = $("#body-card");
  if (!b.on) { box.innerHTML = '<span class="muted">BODY is off</span>'; return; }
  const chips = Object.entries(b.symptoms).filter(([k]) => k !== "period")
    .map(([k, v]) => `<span class="chip">${esc(k)}${v > 1 ? ` ×${v}` : ""}</span>`).join("") || '<span class="muted">nothing much</span>';
  let ring = "";
  if (b.cycles && b.length) {
    const r = 46, c = 2 * Math.PI * r, f = b.day / b.length;
    const color = b.phase === "period" ? css("--red") : b.phase === "before" ? css("--yellow") : css("--green");
    ring = `<svg viewBox="0 0 120 120" class="ring"><circle cx="60" cy="60" r="${r}" class="ring-bg"/>
      <circle cx="60" cy="60" r="${r}" stroke="${color}" stroke-dasharray="${c * f} ${c}" transform="rotate(-90 60 60)" class="ring-fg"/>
      <text x="60" y="58" text-anchor="middle" class="ring-num">day ${b.day}</text>
      <text x="60" y="76" text-anchor="middle" class="ring-sub">of ${b.length} · ${esc(b.phase)}</text></svg>`;
  }
  box.innerHTML = `${ring}<div class="chips">${chips}</div>
    <div class="small-text">${b.hunger ? (b.hunger > 1 ? "starving" : "a bit hungry") : "not hungry"}</div>
    <div class="small-text muted">${esc(b.feeling || "")}</div>
    <div class="actions inline"><button class="ghost" data-cmd="body">details</button><button class="ghost" data-cmd="body day 1" data-confirm="Move her to day 1 of her cycle?">day 1</button></div>`;
}

function drawDrift(checks) {
  const canvas = $("#drift-chart");
  const { g, w, h } = sizedCanvas(canvas, 160);
  g.clearRect(0, 0, w, h);
  g.font = "12px Segoe UI, Arial";
  g.fillStyle = css("--muted");
  if (!checks.length) { g.fillText("no drift checks yet", 10, 24); $("#drift-last").textContent = ""; return; }
  const left = 22, pad = 10;
  const x = i => left + (checks.length === 1 ? (w - left) / 2 : (i / (checks.length - 1)) * (w - left - pad));
  const y = v => pad + ((5 - v) / 4) * (h - pad * 2);
  g.strokeStyle = css("--border");
  for (const v of [1, 3, 5]) { g.beginPath(); g.moveTo(left, y(v)); g.lineTo(w, y(v)); g.stroke(); g.fillText(String(v), 4, y(v) + 4); }
  g.strokeStyle = css("--head");
  g.lineWidth = 2;
  g.beginPath();
  checks.forEach((c, i) => (i ? g.lineTo(x(i), y(c.overall)) : g.moveTo(x(i), y(c.overall))));
  g.stroke();
  checks.forEach((c, i) => {
    g.fillStyle = c.overall < 3.6 ? css("--red") : css("--green");
    g.beginPath(); g.arc(x(i), y(c.overall), 3.5, 0, Math.PI * 2); g.fill();
  });
  const last = checks[checks.length - 1];
  $("#drift-last").textContent = `last ${last.overall}/5 ${ago(last.t)}${last.worst ? ` · "${last.worst}"` : ""}`;
}

pages.her = loadHer;


let memId = null;

async function loadMemList() {
  const people = await loadPeopleOptions();
  const q = $("#mem-q").value.trim().toLowerCase();
  const rows = people.filter(p => !q || p.name.toLowerCase().includes(q) || p.id.includes(q));
  $("#mem-list").innerHTML = `<a class="mem-item her${memId === "her" ? " on" : ""}" href="#memory/her">✦ herself</a>` +
    rows.map(p => `<a class="mem-item${p.id === memId ? " on" : ""}" href="#memory/${p.id}">${esc(p.name)}</a>`).join("");
}
$("#mem-q").addEventListener("input", loadMemList);

function sectionHtml(title, body, extra = "") {
  return `<div class="mem-sec"><div class="mem-title">${title}${extra}</div>${body}</div>`;
}

function forgetBtn(cmd, label = "forget") {
  return `<button class="mini ghost" data-mem="forget ${esc(cmd)}" data-confirm="Forget this?">${label}</button>`;
}

async function openMemory(id) {
  memId = id || null;
  loadMemList();
  if (!memId) return;
  const body = $("#mem-body");
  body.innerHTML = '<span class="muted">loading…</span>';
  if (memId === "her") return openHerMemory();
  let p;
  try { p = await api(`/api/memory/${memId}`); } catch (err) { body.innerHTML = `<span class="muted">${esc(err.message)}</span>`; return; }
  const who = p.id;
  $("#mem-head").innerHTML = `<b>${esc(p.name)}</b> <span class="muted">${esc(p.username)}${p.call && p.call !== p.name ? ` · she calls them ${esc(p.call)}` : ""}</span>
    ${p.blocked ? '<span class="badge bad">blocked</span>' : ""}${p.ignored && !p.blocked ? '<span class="badge">ignored</span>' : ""}
    <span class="head-btn"><button class="ghost" data-mem="mem update ${who}">write notes now</button>
    <button class="ghost" data-mem="mem reflect ${who}">rethink them</button>
    <button class="danger" data-mem="forget ${who} all" data-confirm="Forget EVERYTHING about ${esc(p.name)}?">forget everything</button></span>`;
  let html = `<div class="mem-stats"><span>talked <b>${p.talks}</b> times</span><span>first seen <b>${p.first_seen ? day(p.first_seen) : "?"}</b></span><span>last seen <b>${ago(p.last_seen)}</b></span><span><b>${p.facts.length}</b> facts</span><span><b>${p.episodes.length}</b> conversations</span></div>`;

  if (p.feelings) {
    const f = p.feelings;
    const meter = (name, v, max, bad) => `<div class="meter"><span class="m-name">${name}</span><div class="bar${bad ? " hurt" : ""}"><span style="width:${Math.min(100, (Math.abs(v) / max) * 100)}%${v < 0 ? ";background:var(--red)" : ""}"></span></div><span class="m-val">${Math.round(v)}</span></div>`;
    const events = f.events.slice(0, 12).map(e => `<div class="event"><span class="muted">${ago(e.t)}</span> <b>${esc(String(e.kind).replace(/_/g, " "))}</b> ${Object.entries(e.d || {}).map(([k, v]) => `<span class="${v > 0 ? "up" : "down"}">${esc(k)} ${v > 0 ? "+" : ""}${v}</span>`).join(" ")} ${e.why ? `<span class="muted">· ${esc(e.why)}</span>` : ""}</div>`).join("");
    html += sectionHtml("How she feels about them",
      `<div class="meters">${meter("like", f.like, 100)}${meter("trust", f.trust, 100)}${meter("chemistry", f.chemistry, 100)}${meter("hurt", f.hurt, 100, true)}</div>
       ${f.hurt_why && f.hurt >= 1 ? `<div class="small-text muted">hurt by: ${esc(f.hurt_why)}</div>` : ""}
       ${events ? `<div class="events">${events}</div>` : ""}`,
      ` <button class="mini ghost" data-mem="feel ${who} reset" data-confirm="Reset how she feels about them?">reset</button>`);
  }

  const about = [["portrait", "Who they are to her"], ["bond", "How they get along"], ["talk_style", "How they talk"], ["history", "Their story so far"]]
    .filter(([k]) => p[k]).map(([k, label]) => `<div class="about"><div class="about-label">${label} ${forgetBtn(`${who} ${k}`)}</div><div class="md">${md(p[k])}</div></div>`).join("");
  if (about) html += sectionHtml("Who they are", about);

  const slots = Object.entries(p.slots);
  html += sectionHtml("Profile",
    `<table class="kv">${slots.map(([k, s]) => `<tr><td>${esc(k)}</td><td>${esc(s.v)} <span class="badge src">${esc(s.src || "")}</span>${s.q ? `<div class="muted small-text">"${esc(s.q)}"</div>` : ""}</td><td class="right">${forgetBtn(`${who} ${k}`)}</td></tr>`).join("") || '<tr><td class="muted">nothing yet</td></tr>'}</table>
     <form class="mem-add" data-kind="set"><select>${FIELDS.map(f => `<option>${f}</option>`).join("")}</select><input placeholder="value"><button>set</button></form>`);

  const cats = [...new Set(p.facts.map(f => f.cat || "other"))];
  const facts = p.facts.map(f => `
    <div class="fact" data-cat="${esc(f.cat || "other")}">
      <span class="fid">F${f.id}</span>
      <div class="ftext">${esc(f.text)}
        ${(f.was || []).map(w => `<div class="was">was: ${esc(w.text)}${w.until ? ` <span class="muted">(until ${day(w.until)})</span>` : ""}</div>`).join("")}
        <div class="fmeta"><span class="badge cat">${esc(f.cat || "other")}</span> <span class="badge src">${esc(f.src || "")}</span> <span class="muted">${f.u || f.t ? ago(f.u || f.t) : ""}${f.n > 1 ? ` · heard ${f.n}×` : ""}</span></div>
      </div>${forgetBtn(`${who} F${f.id}`)}
    </div>`).join("");
  html += sectionHtml(`Facts <span class="muted">(${p.facts.length})</span>`,
    `<div class="chips filters"><span class="chip on" data-cat="">all</span>${cats.map(c => `<span class="chip" data-cat="${esc(c)}">${esc(c)}</span>`).join("")}</div>
     <div class="facts">${facts || '<span class="muted">nothing yet</span>'}</div>
     <form class="mem-add" data-kind="note"><select>${CATEGORIES.map(c => `<option>${c}</option>`).join("")}</select><input placeholder="add a fact about them"><button>add</button></form>`);

  if (p.past.length) {
    html += sectionHtml("Used to be true", p.past.map(x => `<div class="was">${esc(x.text || x)}${x.until ? ` <span class="muted">(until ${day(x.until)})</span>` : ""}</div>`).join(""));
  }
  const lists = [["jokes", "Inside jokes"], ["shared", "Things they share"], ["avoid", "Things to avoid with them"]]
    .filter(([k]) => p[k].length).map(([k, label]) => sectionHtml(label,
      `<div class="chips">${p[k].map(j => `<span class="chip">${esc(j.text || j)}</span>`).join("")}</div>`, ` ${forgetBtn(`${who} ${k}`, "forget all")}`)).join("");
  html += lists;

  if (p.threads.length) {
    html += sectionHtml("Open threads", p.threads.map(t => `<div class="fact"><span class="fid">T${t.id}</span><div class="ftext">${esc(t.text)} ${t.done ? '<span class="badge">done</span>' : ""}</div>${forgetBtn(`${who} T${t.id}`)}</div>`).join(""));
  }
  if (p.episodes.length) {
    html += sectionHtml(`Conversations <span class="muted">(${p.episodes.length})</span>`,
      `<div class="episodes">${p.episodes.map(e => `<div class="episode"><div class="e-when">${day(e.t)}<span class="muted"> ${clock(e.t)}</span></div><div class="e-what"><span class="fid">E${e.id}</span> ${esc(e.summary)}${e.where ? ` <span class="muted">· ${esc(e.where)}</span>` : ""}${e.mood ? ` <span class="muted">· ${esc(e.mood)}</span>` : ""}</div>${forgetBtn(`${who} E${e.id}`)}</div>`).join("")}</div>`);
  }
  body.innerHTML = html;
}

async function openHerMemory() {
  $("#mem-head").innerHTML = "<b>What she remembers about herself</b> <span class=\"muted\">things she said about herself that her life story doesn't cover</span>";
  let data;
  try { data = await api("/api/memory/her"); } catch (err) { $("#mem-body").textContent = err.message; return; }
  $("#mem-body").innerHTML = sectionHtml(`Her own facts <span class="muted">(${data.facts.length})</span>`,
    `<div class="facts">${data.facts.map(f => `<div class="fact"><span class="fid">S${f.id}</span><div class="ftext">${esc(f.text)}<div class="fmeta"><span class="badge cat">${esc(f.cat || "other")}</span> <span class="muted">${f.u || f.t ? ago(f.u || f.t) : ""}</span></div></div>${forgetBtn(`self S${f.id}`)}</div>`).join("") || '<span class="muted">nothing yet</span>'}</div>
     <form class="mem-add" data-kind="note-self"><select>${CATEGORIES.map(c => `<option>${c}</option>`).join("")}</select><input placeholder="add something about herself"><button>add</button></form>`);
}

$("#mem-body").addEventListener("click", e => {
  const chip = e.target.closest(".filters .chip");
  if (!chip) return;
  $$(".filters .chip", $("#mem-body")).forEach(c => c.classList.toggle("on", c === chip));
  $$(".fact[data-cat]", $("#mem-body")).forEach(f => f.classList.toggle("hidden", Boolean(chip.dataset.cat) && f.dataset.cat !== chip.dataset.cat));
});

document.addEventListener("click", async e => {
  const btn = e.target.closest("[data-mem]");
  if (!btn) return;
  if (await act(btn.dataset.mem, btn.dataset.confirm) !== null) {
    if (btn.dataset.mem.endsWith(" all") && btn.dataset.mem.startsWith("forget ")) location.hash = "memory";
    else openMemory(memId);
  }
});

$("#mem-body").addEventListener("submit", async e => {
  const form = e.target.closest("form.mem-add");
  if (!form) return;
  e.preventDefault();
  const pick = $("select", form).value, text = $("input", form).value.trim();
  if (!text) return;
  const cmd = form.dataset.kind === "set" ? `set ${memId} ${pick} ${text}`
    : form.dataset.kind === "note" ? `note ${memId} [${pick}] ${text}` : `note self [${pick}] ${text}`;
  if (await act(cmd) !== null) openMemory(memId);
});

pages.memory = id => { openMemory(id); };
$("#person-browse").addEventListener("click", () => { if (personId) location.hash = `memory/${personId}`; });


const G = { nodes: [], edges: [], all: null, pos: {}, zoom: 1, panX: 0, panY: 0, alpha: 1, drag: null, hover: null, running: false, find: "" };

async function loadGraph() {
  try { G.all = await api("/api/graph"); } catch { return; }
  buildGraph();
  startGraph();
}

function buildGraph() {
  if (!G.all) return;
  const min = Number($("#g-min").value) || 0;
  const show = { her: $("#g-her").checked, mentions: $("#g-mentions").checked, talks: $("#g-talks").checked };
  const keep = new Set(G.all.nodes.filter(n => n.her || n.talks >= min).map(n => n.id));
  G.nodes = G.all.nodes.filter(n => keep.has(n.id)).map(n => {
    const p = G.pos[n.id] || (G.pos[n.id] = n.her ? { x: 0, y: 0, vx: 0, vy: 0 } : { x: (Math.random() - .5) * 600, y: (Math.random() - .5) * 600, vx: 0, vy: 0 });
    return Object.assign(p, n, { r: n.her ? 16 : Math.max(4, Math.min(22, 3 + Math.sqrt(n.talks) * 0.9)) });
  });
  const byId = Object.fromEntries(G.nodes.map(n => [n.id, n]));
  G.edges = G.all.edges.filter(e => show[e.kind] && byId[e.a] && byId[e.b]).map(e => ({ ...e, a: byId[e.a], b: byId[e.b] }));
  $("#g-count").textContent = `${G.nodes.length - 1} people · ${G.edges.length} links`;
  G.alpha = 1;
}

function likeColor(n, alpha = 1) {
  if (n.her) return `rgba(60,141,188,${alpha})`;
  if (n.blocked) return `rgba(80,80,80,${alpha})`;
  const v = Math.max(-100, Math.min(100, n.like)) / 100;
  const [r, g, b] = v >= 0 ? [150 - 150 * v, 150 + 16 * v, 150 - 60 * v] : [150 + 71 * -v, 150 - 75 * -v, 150 - 93 * -v];
  return `rgba(${r | 0},${g | 0},${b | 0},${alpha})`;
}

function stepGraph() {
  const nodes = G.nodes, a = G.alpha;
  for (let i = 0; i < nodes.length; i++) {
    for (let j = i + 1; j < nodes.length; j++) {
      const p = nodes[i], q = nodes[j];
      let dx = q.x - p.x, dy = q.y - p.y, d2 = dx * dx + dy * dy || 1;
      if (d2 > 250000) continue;
      const f = (1800 * a) / d2, d = Math.sqrt(d2);
      dx /= d; dy /= d;
      p.vx -= dx * f; p.vy -= dy * f; q.vx += dx * f; q.vy += dy * f;
    }
  }
  for (const e of G.edges) {
    const p = e.a, q = e.b;
    const want = e.kind === "her" ? 70 + (100 - Math.max(-100, Math.min(100, q.like))) * 1.3 : 90;
    const k = e.kind === "her" ? 0.02 : Math.min(0.03, 0.006 * Math.log2(1 + e.w));
    const dx = q.x - p.x, dy = q.y - p.y, d = Math.sqrt(dx * dx + dy * dy) || 1;
    const f = (d - want) * k * a;
    p.vx += (dx / d) * f; p.vy += (dy / d) * f; q.vx -= (dx / d) * f; q.vy -= (dy / d) * f;
  }
  for (const n of nodes) {
    if (n.her) { n.x = 0; n.y = 0; n.vx = n.vy = 0; continue; }
    if (G.drag && G.drag.node === n) continue;
    n.vx -= n.x * 0.002 * a; n.vy -= n.y * 0.002 * a;
    n.vx *= 0.82; n.vy *= 0.82;
    n.x += n.vx; n.y += n.vy;
  }
  G.alpha = Math.max(0.02, G.alpha * 0.985);
}

function drawGraph() {
  const canvas = $("#graph");
  const { g, w, h } = sizedCanvas(canvas, Math.max(420, window.innerHeight - 250));
  g.clearRect(0, 0, w, h);
  g.save();
  g.translate(w / 2 + G.panX, h / 2 + G.panY);
  g.scale(G.zoom, G.zoom);
  const focus = G.hover;
  const near = focus ? new Set(G.edges.filter(e => e.a === focus || e.b === focus).flatMap(e => [e.a, e.b])) : null;
  for (const e of G.edges) {
    const lit = !near || e.a === focus || e.b === focus;
    g.globalAlpha = lit ? 1 : 0.08;
    g.setLineDash(e.kind === "mentions" ? [4, 4] : []);
    g.strokeStyle = e.kind === "her" ? likeColor(e.b, 0.35) : e.kind === "mentions" ? "rgba(96,92,168,.7)" : "rgba(140,140,140,.55)";
    g.lineWidth = (e.kind === "her" ? 1 : Math.min(5, 0.8 + Math.log2(1 + e.w))) / G.zoom;
    g.beginPath(); g.moveTo(e.a.x, e.a.y); g.lineTo(e.b.x, e.b.y); g.stroke();
  }
  g.setLineDash([]);
  const find = G.find;
  for (const n of G.nodes) {
    const lit = !near || near.has(n);
    g.globalAlpha = lit ? 1 : 0.15;
    g.fillStyle = likeColor(n);
    g.beginPath(); g.arc(n.x, n.y, n.r, 0, Math.PI * 2); g.fill();
    if (n.hurt >= 50 || (find && n.name.toLowerCase().includes(find))) {
      g.strokeStyle = find && n.name.toLowerCase().includes(find) ? "#f39c12" : "#dd4b39";
      g.lineWidth = 3 / G.zoom;
      g.stroke();
    }
    if (n.her || n.r >= 9 || G.zoom > 1.6 || n === focus || (near && near.has(n)) || (find && n.name.toLowerCase().includes(find))) {
      g.fillStyle = css("--text");
      g.font = `${(n.her ? 14 : 11) / G.zoom}px Segoe UI, Arial`;
      g.textAlign = "center";
      g.fillText(n.name, n.x, n.y - n.r - 4 / G.zoom);
    }
  }
  g.restore();
  g.globalAlpha = 1;
}

function graphLoop() {
  if (current !== "graph") { G.running = false; return; }
  for (let i = 0; i < 2; i++) stepGraph();
  drawGraph();
  requestAnimationFrame(graphLoop);
}

function startGraph() {
  G.alpha = Math.max(G.alpha, 0.6);
  if (!G.running) { G.running = true; requestAnimationFrame(graphLoop); }
}

function worldPoint(ev) {
  const canvas = $("#graph"), rect = canvas.getBoundingClientRect();
  return {
    x: (ev.clientX - rect.left - rect.width / 2 - G.panX) / G.zoom,
    y: (ev.clientY - rect.top - rect.height / 2 - G.panY) / G.zoom,
    sx: ev.clientX, sy: ev.clientY,
  };
}

function nodeAt(p) {
  for (let i = G.nodes.length - 1; i >= 0; i--) {
    const n = G.nodes[i];
    if ((n.x - p.x) ** 2 + (n.y - p.y) ** 2 <= (n.r + 3 / G.zoom) ** 2) return n;
  }
  return null;
}

(() => {
  const canvas = $("#graph"), tip = $("#g-tip");
  canvas.addEventListener("mousedown", ev => {
    const p = worldPoint(ev), n = nodeAt(p);
    G.drag = { node: n, x: ev.clientX, y: ev.clientY, panX: G.panX, panY: G.panY, moved: false };
  });
  window.addEventListener("mousemove", ev => {
    if (current !== "graph") return;
    const p = worldPoint(ev);
    if (G.drag) {
      const dx = ev.clientX - G.drag.x, dy = ev.clientY - G.drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) G.drag.moved = true;
      if (G.drag.node && !G.drag.node.her) { G.drag.node.x = p.x; G.drag.node.y = p.y; G.drag.node.vx = G.drag.node.vy = 0; startGraph(); }
      else if (!G.drag.node) { G.panX = G.drag.panX + dx; G.panY = G.drag.panY + dy; }
      return;
    }
    const n = ev.target === canvas ? nodeAt(p) : null;
    G.hover = n;
    canvas.style.cursor = n ? "pointer" : "grab";
    if (n && !n.her) {
      tip.classList.remove("hidden");
      const rect = canvas.parentElement.getBoundingClientRect();
      tip.style.left = `${ev.clientX - rect.left + 14}px`;
      tip.style.top = `${ev.clientY - rect.top + 10}px`;
      tip.innerHTML = `<b>${esc(n.name)}</b>${n.blocked ? " (blocked)" : ""}<br>like ${n.like} · trust ${n.trust}${n.hurt ? ` · hurt ${n.hurt}` : ""}<br>talked ${n.talks}× · ${n.facts} facts · ${ago(n.last_seen)}`;
    } else tip.classList.add("hidden");
  });
  window.addEventListener("mouseup", () => {
    if (G.drag && !G.drag.moved && G.drag.node && !G.drag.node.her) location.hash = `memory/${G.drag.node.id}`;
    G.drag = null;
  });
  canvas.addEventListener("wheel", ev => {
    ev.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left - rect.width / 2, my = ev.clientY - rect.top - rect.height / 2;
    const k = ev.deltaY < 0 ? 1.12 : 1 / 1.12;
    const zoom = Math.max(0.2, Math.min(5, G.zoom * k));
    G.panX = mx - ((mx - G.panX) * zoom) / G.zoom;
    G.panY = my - ((my - G.panY) * zoom) / G.zoom;
    G.zoom = zoom;
  }, { passive: false });
  for (const id of ["#g-her", "#g-mentions", "#g-talks", "#g-min"]) $(id).addEventListener("change", () => { buildGraph(); startGraph(); });
  $("#g-find").addEventListener("input", e => {
    G.find = e.target.value.trim().toLowerCase();
    const hit = G.find && G.nodes.find(n => n.name.toLowerCase().includes(G.find));
    if (hit) { G.panX = -hit.x * G.zoom; G.panY = -hit.y * G.zoom; }
  });
  $("#g-reset").addEventListener("click", () => { G.zoom = 1; G.panX = G.panY = 0; G.pos = {}; buildGraph(); startGraph(); });
})();

pages.graph = () => { if (G.all) { buildGraph(); startGraph(); } loadGraph(); };


let cloudBoxes = [];

async function loadCloud() {
  await fillWho($("#w-who"));
  const who = $("#w-who").value, days = $("#w-days").value;
  let data;
  try { data = await api(`/api/words?who=${who}&days=${days}`); } catch { return; }
  $("#w-count").textContent = `${data.messages} messages`;
  drawCloud(data.words);
  if (typeof loadBubbles === "function") loadBubbles(who, days);
  if (!$("#t-root").value && data.words.length) { $("#t-root").value = data.words[0].w; }
  loadTree();
}

function drawCloud(words) {
  const canvas = $("#cloud");
  const { g, w, h } = sizedCanvas(canvas, 380);
  g.clearRect(0, 0, w, h);
  cloudBoxes = [];
  if (!words.length) {
    g.fillStyle = css("--muted"); g.font = "13px Segoe UI, Arial";
    g.fillText("no messages to count yet (CHAT_HISTORY keeps them)", 10, 24);
    return;
  }
  const max = words[0].n, min = words[words.length - 1].n;
  const colors = [css("--head"), css("--green"), css("--yellow"), css("--red"), "#605ca8", "#d81b60", "#39cccc"];
  const placed = [];
  const hits = (b) => placed.some(p => b.x < p.x + p.w && b.x + b.w > p.x && b.y < p.y + p.h && b.y + b.h > p.y);
  words.forEach((word, i) => {
    const size = Math.round(11 + 42 * Math.sqrt((word.n - min) / Math.max(1, max - min)));
    g.font = `${i < 10 ? "600 " : ""}${size}px Segoe UI, Arial`;
    const tw = g.measureText(word.w).width, th = size * 0.95;
    for (let t = 0; t < 900; t += 1) {
      const angle = t * 0.35, radius = 2.2 * angle;
      const x = w / 2 + radius * Math.cos(angle) * 1.6 - tw / 2, y = h / 2 + radius * Math.sin(angle) - th / 2;
      const box = { x, y, w: tw, h: th };
      if (x < 2 || y < 2 || x + tw > w - 2 || y + th > h - 2 || hits(box)) continue;
      placed.push(box);
      g.fillStyle = colors[i % colors.length];
      g.fillText(word.w, x, y + th * 0.82);
      cloudBoxes.push({ ...box, word });
      break;
    }
  });
}

$("#cloud").addEventListener("click", ev => {
  const rect = ev.target.getBoundingClientRect();
  const x = ev.clientX - rect.left, y = ev.clientY - rect.top;
  const hit = cloudBoxes.find(b => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);
  if (hit) { $("#t-root").value = hit.word.w; loadTree(); $("#tree").scrollIntoView({ behavior: "smooth", block: "center" }); }
});
$("#cloud").addEventListener("mousemove", ev => {
  const rect = ev.target.getBoundingClientRect();
  const x = ev.clientX - rect.left, y = ev.clientY - rect.top;
  const hit = cloudBoxes.find(b => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);
  ev.target.style.cursor = hit ? "pointer" : "default";
  ev.target.title = hit ? `${hit.word.w}: ${hit.word.n}×` : "";
});

let treeTimer = null;
async function loadTree() {
  const root = $("#t-root").value.trim();
  if (!root) return;
  const who = $("#w-who").value, days = $("#w-days").value, dir = $("#t-dir").value;
  let tree;
  try { tree = await api(`/api/wordtree?root=${encodeURIComponent(root)}&who=${who}&days=${days}&dir=${dir}`); } catch { return; }
  $("#t-count").textContent = `"${root}" comes up ${tree.n} times`;
  drawTree(tree, dir === "before");
}

const measure = document.createElement("canvas").getContext("2d");

function drawTree(tree, before) {
  const svg = $("#tree");
  if (!tree.n) { svg.setAttribute("height", 40); svg.innerHTML = `<text x="10" y="24" class="t-muted">never said in that time</text>`; return; }
  const sizeOf = n => 12 + 18 * Math.sqrt(n / tree.n);
  const gap = 26;
  const layout = (node, depth) => {
    node.size = depth === 0 ? 30 : sizeOf(node.n);
    measure.font = `${node.size}px Segoe UI, Arial`;
    node.tw = measure.measureText(node.w).width;
    node.kids.forEach(k => layout(k, depth + 1));
    node.hgt = Math.max(node.size + 8, node.kids.reduce((s, k) => s + k.hgt, 0));
  };
  layout(tree, 0);
  const placeNodes = [], links = [];
  const place = (node, x, top) => {
    node.x = x; node.y = top + node.hgt / 2;
    placeNodes.push(node);
    let y = top;
    for (const k of node.kids) {
      place(k, x + node.tw + gap, y);
      links.push([node, k]);
      y += k.hgt;
    }
  };
  place(tree, 10, 10);
  const width = Math.max(...placeNodes.map(n => n.x + n.tw)) + 20, height = tree.hgt + 20;
  const X = (x, tw = 0) => (before ? width - x - tw : x);
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("width", width);
  svg.setAttribute("height", height);
  let html = "";
  for (const [p, k] of links) {
    const sx = before ? width - p.x - p.tw - 3 : p.x + p.tw + 3;
    const ex = before ? width - k.x + 3 : k.x - 3;
    const mid = (sx + ex) / 2;
    html += `<path d="M${sx},${p.y} C${mid},${p.y} ${mid},${k.y} ${ex},${k.y}" class="t-link" style="stroke-width:${Math.max(1, Math.sqrt(k.n))}"/>`;
  }
  for (const n of placeNodes) {
    html += `<text x="${X(n.x, n.tw)}" y="${n.y + n.size * 0.33}" font-size="${n.size}" class="t-word${n === tree ? " t-root" : ""}" data-w="${esc(n.w)}"><title>${esc(n.w)}: ${n.n}×</title>${esc(n.w)}</text>`;
  }
  svg.innerHTML = html;
}

$("#tree").addEventListener("click", e => {
  const w = e.target.closest("text[data-w]");
  if (w) { $("#t-root").value = w.dataset.w; loadTree(); }
});
$("#t-root").addEventListener("input", () => { clearTimeout(treeTimer); treeTimer = setTimeout(loadTree, 350); });
$("#t-dir").addEventListener("change", loadTree);
$("#w-who").addEventListener("change", () => { $("#t-root").value = ""; loadCloud(); });
$("#w-days").addEventListener("change", loadCloud);
pages.words = loadCloud;


let chatTimer = null;

async function searchChats() {
  await fillWho($("#c-who"));
  const q = $("#c-q").value.trim(), who = $("#c-who").value, days = $("#c-days").value;
  if (!q && !who) { $("#c-results").innerHTML = '<span class="muted">type to search the messages she keeps (CHAT_HISTORY), or pick someone</span>'; $("#c-count").textContent = ""; return; }
  let data;
  try { data = await api(`/api/chats?q=${encodeURIComponent(q)}&who=${who}&days=${days}`); } catch { return; }
  const mark = text => q ? esc(text).replace(new RegExp(esc(q).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), m => `<mark>${m}</mark>`) : esc(text);
  $("#c-count").textContent = `${data.messages.length}${data.messages.length >= 200 ? "+" : ""} found`;
  $("#c-results").innerHTML = data.messages.map(m => `
    <div class="chat-msg${m.mine ? " mine" : ""}">
      <div class="c-meta"><b>${esc(m.mine ? "her" : m.name)}</b> <span class="muted">${day(m.t)} ${clock(m.t)} · ${m.guild ? `${esc(m.guild)} · ` : ""}#${esc(m.channel)}</span></div>
      <div class="c-text">${mark(m.text)}</div>
    </div>`).join("") || '<span class="muted">nothing found</span>';
}

async function loadHeatmap() {
  await fillWho($("#h-who"));
  let data;
  try { data = await api(`/api/heatmap?who=${$("#h-who").value}&days=30`); } catch { return; }
  const max = Math.max(1, ...data.grid.flat());
  const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  let html = '<div class="hm-row"><span class="hm-day"></span>' + Array.from({ length: 24 }, (_, i) => `<span class="hm-hour">${i % 3 === 0 ? i : ""}</span>`).join("") + "</div>";
  data.grid.forEach((row, d) => {
    html += `<div class="hm-row"><span class="hm-day">${days[d]}</span>` + row.map((n, hr) =>
      `<span class="hm-cell" style="opacity:${n ? 0.15 + 0.85 * (n / max) : 0.06}" title="${days[d]} ${String(hr).padStart(2, "0")}:00 · ${n} messages"></span>`).join("") + "</div>";
  });
  $("#heatmap").innerHTML = html + `<div class="legend">${data.total} messages · darker = busier</div>`;
}

async function loadDaily() {
  let data;
  try { data = await api("/api/daily?days=14"); } catch { return; }
  const canvas = $("#daily");
  const { g, w, h } = sizedCanvas(canvas, 200);
  g.clearRect(0, 0, w, h);
  const rows = data.days;
  if (!rows.length) return;
  const max = Math.max(1, ...rows.map(r => r.theirs + r.hers));
  const slot = (w - 10) / rows.length, bottom = 18;
  rows.forEach((r, i) => {
    const x = 5 + i * slot, th = ((r.theirs) / max) * (h - bottom - 6), hh = (r.hers / max) * (h - bottom - 6);
    g.fillStyle = css("--green"); g.fillRect(x + 2, h - bottom - th - hh, slot - 4, th);
    g.fillStyle = css("--aqua"); g.fillRect(x + 2, h - bottom - hh, slot - 4, hh);
    if (i % 2 === 0) { g.fillStyle = css("--muted"); g.font = "10px Segoe UI, Arial"; g.fillText(r.day.slice(5), x, h - 4); }
  });
}

$("#c-q").addEventListener("input", () => { clearTimeout(chatTimer); chatTimer = setTimeout(searchChats, 300); });
$("#c-who").addEventListener("change", searchChats);
$("#c-days").addEventListener("change", searchChats);
$("#h-who").addEventListener("change", loadHeatmap);
pages.chats = () => { searchChats(); loadHeatmap(); loadDaily(); };


async function openChannels(serverId) {
  let data;
  try { data = await api("/api/channels"); } catch { return; }
  const server = data.servers.find(s => s.id === serverId);
  if (!server) return;
  $("#channels-card").classList.remove("hidden");
  $("#channels-head").textContent = `Her channels in ${server.name} · tick where she talks`;
  const groups = {};
  for (const c of server.channels) (groups[c.category || "no category"] ||= []).push(c);
  $("#channels").innerHTML = Object.entries(groups).map(([cat, rows]) => `
    <div class="ch-group"><div class="ch-cat">${esc(cat)}</div>${rows.map(c => `
      <label class="ch"><input type="checkbox" data-ch="${c.id}"${c.hers ? " checked" : ""}> #${esc(c.name)}
        ${c.nsfw ? '<span class="badge bad">nsfw</span>' : ""}${c.muted ? '<span class="badge">muted</span>' : ""}</label>`).join("")}</div>`).join("");
  $("#channels-card").scrollIntoView({ behavior: "smooth", block: "start" });
}

$("#channels").addEventListener("change", async e => {
  const box = e.target.closest("input[data-ch]");
  if (!box) return;
  await act(`${box.checked ? "addchannel" : "delchannel"} ${box.dataset.ch}`);
  loadServers();
});
$("#servers tbody").addEventListener("click", e => {
  const btn = e.target.closest("button[data-act=channels]");
  if (btn) openChannels(btn.closest("tr").dataset.id);
});


setInterval(() => { if (current === "her") loadHer(); }, 30000);
window.addEventListener("resize", () => {
  if (current === "her" && herData) { drawMoodChart(herData.mood_history); drawDrift(herData.drift); }
  if (current === "words") loadCloud();
  if (current === "chats") loadDaily();
});

boot();
