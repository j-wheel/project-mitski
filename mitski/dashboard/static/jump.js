"use strict";


const JUMP = { items: [], shown: [], at: 0, built: 0 };
const JUMP_MAX = 40;

function fuzzy(hay, q) {
  hay = hay.toLowerCase();
  const direct = hay.indexOf(q);
  if (direct >= 0) return 1000 - direct - hay.length * 0.1;
  let i = 0, score = 0, last = -2;
  for (const ch of q) {
    const at = hay.indexOf(ch, i);
    if (at < 0) return -1;
    score += at === last + 1 ? 6 : 1;
    last = at;
    i = at + 1;
  }
  return score - hay.length * 0.05;
}

async function buildJump() {
  if (Date.now() - JUMP.built < 30000 && JUMP.items.length) return;
  const items = [];
  for (const [group, views] of Object.entries(GROUPS)) {
    for (const [view, label] of views) {
      if (!label) continue;
      const where = group === view || GROUPS[group].length === 1 ? "" : ` · ${group}`;
      items.push({ kind: "page", label: `${label}${where}`, hint: "page", go: `#${view}` });
    }
  }
  if (typeof dcLoad === "function" && !DC.loaded) await dcLoad();
  for (const g of DC.tree || []) {
    items.push({ kind: "server", label: g.name, hint: `server · ${g.mode}`, go: `#discord/${g.id}` });
    for (const c of g.channels) {
      if (!c.can_read) continue;
      items.push({ kind: "channel", label: `#${c.name}`, hint: `${g.name}${c.hers ? " · she talks here" : ""}`, go: `#discord/${g.id}/${c.id}` });
    }
  }
  for (const d of DC.dms || []) items.push({ kind: "dm", label: d.name, hint: d.group ? "group chat" : "dm", go: `#discord/@me/${d.id}` });
  for (const p of await loadPeopleOptions()) items.push({ kind: "person", label: p.name, hint: "memory", go: `#memory/${p.id}` });
  try {
    if (!commands.length) commands = (await api("/api/help")).commands;
  } catch { }
  for (const c of commands) items.push({ kind: "command", label: `${prefix}${c.name} ${c.args}`.trim(), hint: c.about, cmd: c.name });
  JUMP.items = items;
  JUMP.built = Date.now();
}

const KIND_ICONS = { page: "▤", server: "▦", channel: "#", dm: "@", person: "☺", command: "›" };

function renderJump() {
  const raw = $("#jump-q").value.trim();
  const list = $("#jump-list");
  if (raw.startsWith(">")) {
    const cmd = raw.slice(1).trim();
    JUMP.shown = cmd ? [{ kind: "command", label: `run ${prefix}${cmd}`, hint: "enter runs it as her owner", run: cmd }] : [];
  } else {
    const q = raw.toLowerCase();
    JUMP.shown = (q
      ? JUMP.items.map(it => ({ it, s: Math.max(fuzzy(it.label, q), fuzzy(`${it.label} ${it.hint}`, q) - 50) })).filter(x => x.s >= 0).sort((a, b) => b.s - a.s).map(x => x.it)
      : JUMP.items.filter(it => it.kind === "page")).slice(0, JUMP_MAX);
  }
  JUMP.at = Math.min(JUMP.at, Math.max(0, JUMP.shown.length - 1));
  list.innerHTML = JUMP.shown.map((it, i) => `<div class="jump-item${i === JUMP.at ? " on" : ""}" data-i="${i}">
    <span class="j-icon">${KIND_ICONS[it.kind] || "·"}</span><span class="j-label">${esc(it.label)}</span><span class="j-hint muted">${esc(it.hint || "")}</span></div>`).join("")
    || `<div class="muted jump-empty">${raw.startsWith(">") ? "type a command after the >" : "nothing matches"}</div>`;
  const on = $(".jump-item.on", list);
  if (on) on.scrollIntoView({ block: "nearest" });
}

async function openJump(start = "") {
  $("#jumper").classList.remove("hidden");
  const input = $("#jump-q");
  input.value = start;
  input.focus();
  JUMP.at = 0;
  renderJump();
  await buildJump();
  renderJump();
}

function closeJump() { $("#jumper").classList.add("hidden"); }

async function useJump(it) {
  if (!it) return;
  if (it.run) {
    const list = $("#jump-list");
    list.innerHTML = '<div class="muted jump-empty">running…</div>';
    try { list.innerHTML = `<div class="jump-out md">${md(await run(it.run))}</div>`; } catch (err) { list.innerHTML = `<div class="error jump-empty">${esc(err.message)}</div>`; }
    return;
  }
  closeJump();
  if (it.cmd) {
    location.hash = "commands";
    const input = $("#console-text");
    input.value = `${it.cmd} `;
    input.focus();
    return;
  }
  location.hash = it.go;
}

$("#jump-open").addEventListener("click", () => openJump());
$("#jump-q").addEventListener("input", () => { JUMP.at = 0; renderJump(); });
$("#jump-q").addEventListener("keydown", e => {
  if (e.key === "ArrowDown") { JUMP.at = Math.min(JUMP.shown.length - 1, JUMP.at + 1); renderJump(); e.preventDefault(); }
  if (e.key === "ArrowUp") { JUMP.at = Math.max(0, JUMP.at - 1); renderJump(); e.preventDefault(); }
  if (e.key === "Enter") { e.preventDefault(); useJump(JUMP.shown[JUMP.at]); }
  if (e.key === "Escape") closeJump();
});
$("#jump-list").addEventListener("click", e => {
  const row = e.target.closest(".jump-item");
  if (row) useJump(JUMP.shown[Number(row.dataset.i)]);
});
$("#jumper").addEventListener("click", e => { if (e.target.id === "jumper") closeJump(); });
document.addEventListener("keydown", e => {
  const typing = /^(input|textarea|select)$/i.test(document.activeElement?.tagName || "");
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openJump(); return; }
  if (!typing && e.key === "/" && $("#jumper").classList.contains("hidden")) { e.preventDefault(); openJump(); }
  if (!typing && e.key === ">" && $("#jumper").classList.contains("hidden")) { e.preventDefault(); openJump(">"); }
  if (e.key === "Escape" && !$("#jumper").classList.contains("hidden")) closeJump();
});
