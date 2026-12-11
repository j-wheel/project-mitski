"use strict";


const SET = { sections: [], filter: "all", pending: new Set(), loaded: false };
const RELOAD_TIP = "she reads this one when she starts, so a change takes effect after a reload";

function splitTitle(title) {
  const cuts = [": ", " (", ". "].map(c => [c, title.indexOf(c)]).filter(([, i]) => i > 0).sort((a, b) => a[1] - b[1]);
  if (!cuts.length) return { name: title, sub: "" };
  const [cut, at] = cuts[0];
  let sub = title.slice(at + cut.length).trim();
  if (cut === " (" && sub.endsWith(")") && !sub.slice(0, -1).includes("(")) sub = sub.slice(0, -1);
  return { name: title.slice(0, at), sub };
}

function plain(v) {
  if (v === "true") return true;
  if (v === "false") return false;
  return v === null || v === undefined ? "" : v;
}

function isChanged(o) {
  return JSON.stringify(plain(o.value)) !== JSON.stringify(plain(o.default));
}

function shown(v) {
  if (v === null || v === undefined || v === "") return "empty";
  if (Array.isArray(v)) return v.length ? v.join(", ") : "none";
  return String(v);
}

function control(o) {
  const v = o.value;
  if (o.kind === "bool") return `<label class="tgl"><input type="checkbox"${v ? " checked" : ""}><span class="tgl-knob"></span><span class="tgl-text">${v ? "on" : "off"}</span></label>`;
  if (o.kind === "choice") return `<select>${o.choices.map(c => `<option${String(v).toLowerCase() === c ? " selected" : ""}>${esc(c)}</option>`).join("")}</select>`;
  if (o.kind === "int" || o.kind === "float") return `<input class="num" type="number" step="${o.kind === "int" ? 1 : "any"}" value="${esc(v)}">`;
  if (o.kind === "range") return `<span class="rng"><input class="num" type="number" step="any" data-i="0" value="${esc(v?.[0])}"><span class="muted">to</span><input class="num" type="number" step="any" data-i="1" value="${esc(v?.[1])}"></span>`;
  if (o.kind === "list") return `<textarea rows="${Math.min(8, Math.max(2, (v || []).length + 1))}" placeholder="one per line">${esc((v || []).join("\n"))}</textarea>`;
  const text = v === null || v === undefined ? "" : String(v);
  return text.length > 60 ? `<textarea rows="${Math.min(8, Math.ceil(text.length / 60) + 1)}">${esc(text)}</textarea>` : `<input class="txt" value="${esc(text)}">`;
}

function readControl(o, box) {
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

function optionHtml(o) {
  const badges = (o.reload ? `<span class="badge warnb" title="${RELOAD_TIP}">reload</span>` : "")
    + (isChanged(o) ? '<span class="badge info" title="different from the default">changed</span>' : "");
  return `<div class="opt-label"><div class="key">${esc(o.key)} ${badges}</div><div class="doc">${esc(o.doc)}</div></div>
    <div class="opt-field"><div class="opt-control">${control(o)}</div>
      <div class="opt-meta"><span class="state"></span>${isChanged(o) ? `<button type="button" class="ghost mini opt-reset" title="set it back to ${esc(shown(o.default))}">reset</button>` : ""}<span class="muted opt-default">default: ${esc(shown(o.default))}</span></div></div>`;
}

function renderOption(o, row) {
  row.className = `opt${isChanged(o) ? " is-changed" : ""}${o.reload ? " is-reload" : ""}`;
  row.innerHTML = optionHtml(o);
  const save = value => saveOption(o, row, value);
  $$("input, select, textarea", row).forEach(el => el.addEventListener("change", () => save(readControl(o, row))));
  const toggle = $(".tgl input", row);
  if (toggle) toggle.addEventListener("change", () => { $(".tgl-text", row).textContent = toggle.checked ? "on" : "off"; });
  const reset = $(".opt-reset", row);
  if (reset) reset.addEventListener("click", () => save(o.default));
}

async function saveOption(o, row, value) {
  const state = $(".state", row);
  state.className = "state";
  state.textContent = "saving…";
  try {
    const r = await api("/api/config", { key: o.key, value });
    o.value = r.value;
    const later = r.applies === "reload";
    if (later) SET.pending.add(o.key);
    renderOption(o, row);
    const fresh = $(".state", row);
    fresh.className = `state ${later ? "warn" : "ok"}`;
    fresh.textContent = later ? "saved · after a reload" : "saved · live now";
    row.classList.add("flash");
    setTimeout(() => row.classList.remove("flash"), 900);
    clearTimeout(fresh.timer);
    fresh.timer = setTimeout(() => { if (fresh.isConnected) fresh.textContent = ""; }, 6000);
    showPending();
    renderNav();
  } catch (err) {
    state.className = "state err";
    state.textContent = err.message;
  }
}

function showPending() {
  $("#settings-notice").classList.toggle("hidden", !SET.pending.size);
  $("#settings-pending").textContent = [...SET.pending].join(", ");
}

function matches(o, q) {
  if (SET.filter === "changed" && !isChanged(o)) return false;
  if (SET.filter === "reload" && !o.reload) return false;
  return !q || `${o.key} ${o.doc}`.toLowerCase().includes(q) || o.key.toLowerCase().replace(/_/g, " ").includes(q);
}

function applyFilter(openHits = true) {
  const q = $("#settings-q").value.trim().toLowerCase();
  let total = 0;
  SET.sections.forEach((sec, i) => {
    const box = $(`#set-sec-${i}`);
    let hits = 0;
    sec.options.forEach((o, j) => {
      const hit = matches(o, q);
      $(`#set-opt-${i}-${j}`).classList.toggle("hidden", !hit);
      hits += hit;
    });
    box.classList.toggle("hidden", !hits);
    if (openHits && (q || SET.filter !== "all")) box.open = hits > 0;
    $(`#set-nav-${i}`).classList.toggle("dim", !hits);
    total += hits;
  });
  const all = SET.sections.reduce((n, s) => n + s.options.length, 0);
  $("#set-count").textContent = total === all ? `${all} settings` : `${total} of ${all}`;
}

function renderNav() {
  $("#set-nav").innerHTML = SET.sections.map((sec, i) => {
    const { name } = splitTitle(sec.title);
    const changed = sec.options.filter(isChanged).length;
    return `<a href="#settings" class="set-nav-item" id="set-nav-${i}" data-i="${i}"><span>${esc(name)}</span>
      <span class="set-nav-n">${changed ? `<span class="badge info" title="changed from the default">${changed}</span> ` : ""}<span class="muted">${sec.options.length}</span></span></a>`;
  }).join("");
  const q = $("#settings-q").value.trim().toLowerCase();
  if (q || SET.filter !== "all") SET.sections.forEach((sec, i) => $(`#set-nav-${i}`).classList.toggle("dim", !sec.options.some(o => matches(o, q))));
}

async function loadSettings() {
  let data;
  try { data = await api("/api/config"); } catch (err) { $("#settings").innerHTML = `<span class="error">${esc(err.message)}</span>`; return; }
  const open = new Set($$("#settings details[open]").map(d => d.dataset.title));
  const scroll = window.scrollY;
  SET.sections = data.sections;
  $("#settings-file").textContent = data.file;
  $("#set-total").textContent = `${data.sections.length}`;
  const root = $("#settings");
  root.innerHTML = "";
  data.sections.forEach((section, i) => {
    const { name, sub } = splitTitle(section.title);
    const details = document.createElement("details");
    details.className = "section";
    details.id = `set-sec-${i}`;
    details.dataset.title = section.title;
    details.open = open.has(section.title);
    details.innerHTML = `<summary><span class="sec-name">${esc(name)}</span>${sub ? `<span class="sec-sub">${esc(sub)}</span>` : ""}<span class="sec-n muted">${section.options.length}</span></summary>`;
    section.options.forEach((o, j) => {
      const row = document.createElement("div");
      row.id = `set-opt-${i}-${j}`;
      renderOption(o, row);
      details.appendChild(row);
    });
    root.appendChild(details);
  });
  SET.loaded = true;
  renderNav();
  applyFilter(false);
  showPending();
  window.scrollTo(0, scroll);
}

$("#settings-q").addEventListener("input", () => applyFilter());
$("#set-filters").addEventListener("click", e => {
  const tab = e.target.closest("[data-filter]");
  if (!tab) return;
  SET.filter = tab.dataset.filter;
  $$("#set-filters .tab").forEach(t => t.classList.toggle("on", t === tab));
  applyFilter();
});
$("#set-open").addEventListener("click", () => $$("#settings .section:not(.hidden)").forEach(d => { d.open = true; }));
$("#set-close").addEventListener("click", () => $$("#settings .section").forEach(d => { d.open = false; }));
$("#set-nav").addEventListener("click", e => {
  const item = e.target.closest(".set-nav-item");
  if (!item) return;
  e.preventDefault();
  const box = $(`#set-sec-${item.dataset.i}`);
  if (box.classList.contains("hidden")) {
    $("#settings-q").value = "";
    SET.filter = "all";
    $$("#set-filters .tab").forEach(t => t.classList.toggle("on", t.dataset.filter === "all"));
    applyFilter(false);
  }
  box.open = true;
  box.scrollIntoView({ behavior: "smooth", block: "start" });
});

pages.settings = loadSettings;
