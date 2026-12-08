"use strict";



let modalClosed = null;

function openModal(title, html, onClose) {
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML = html;
  $("#modal").classList.remove("hidden");
  modalClosed = onClose || null;
}
function closeModal() {
  $("#modal").classList.add("hidden");
  $("#modal-body").innerHTML = "";
  const closed = modalClosed;
  modalClosed = null;
  if (closed) closed();
}
$("#modal-close").addEventListener("click", closeModal);


let invitePreview = null;

$("#join-form").addEventListener("submit", async e => {
  e.preventDefault();
  const url = $("#join-url").value.trim();
  if (!url) return;
  $("#join-preview").innerHTML = '<span class="muted">looking it up…</span>';
  try {
    invitePreview = await api(`/api/invite?url=${encodeURIComponent(url)}`);
  } catch (err) { $("#join-preview").innerHTML = `<span class="error">${esc(err.message)}</span>`; return; }
  const p = invitePreview, g = p.guild || {};
  $("#join-preview").innerHTML = `
    <div class="invite">
      ${g.icon ? `<img src="${esc(g.icon)}" alt="">` : '<div class="invite-icon">#</div>'}
      <div class="invite-info">
        <b>${esc(g.name || "a group dm or friend invite")}</b>
        <div class="muted">${p.online != null ? `${p.online} online · ` : ""}${p.members != null ? `${p.members} members` : ""}${p.inviter ? ` · invited by ${esc(p.inviter.display)}` : ""}</div>
        ${g.description ? `<div class="small-text">${esc(g.description)}</div>` : ""}
        ${p.verification_form ? '<div class="small-text muted">it has rules or questions to answer after joining, they\'ll show up here</div>' : ""}
      </div>
      ${p.already ? '<span class="badge info">she\'s already in it</span>' : '<button id="join-go">Join as her</button>'}
    </div>`;
});

document.addEventListener("click", async e => {
  if (e.target.id !== "join-go") return;
  e.target.disabled = true;
  e.target.textContent = "joining… (a captcha may pop up)";
  let result;
  try { result = await api("/api/servers/join", { url: $("#join-url").value.trim() }); } catch (err) {
    toast(`couldn't join: ${err.message}`);
    e.target.disabled = false; e.target.textContent = "Join as her";
    return;
  }
  $("#join-preview").innerHTML = `<div class="small-text">✓ joined <b>${esc(result.guild ? result.guild.name : "")}</b>${result.note ? ` · ${esc(result.note)}` : ""}</div>`;
  $("#join-url").value = "";
  if (typeof loadServers === "function") loadServers();
  if (!result.guild) return;
  await runSteps(result.guild.id, result.guild.name, result);
  location.hash = `gate/${result.guild.id}`;
});

async function runSteps(gid, name, steps) {
  steps = steps || await api(`/api/servers/${gid}/steps`).catch(err => { toast(err.message); return null; });
  if (!steps) return;
  const errors = steps.errors || [];
  const ob = steps.onboarding;
  const prompts = ob ? ob.prompts : [];
  const before = steps.onboarded ? [] : prompts.filter(p => p.before_joining);
  const after = prompts.filter(p => steps.onboarded || !p.before_joining);
  const pages = [
    ...before.map(p => ({ kind: "prompt", prompt: p })),
    ...(steps.verification ? [{ kind: "rules" }] : []),
    ...(after.length ? [{ kind: "customize", prompts: after }] : []),
  ];
  if (!pages.length) {
    toast(errors.length ? errors.join("\n") : `${name || "that server"} doesn't ask her for anything${steps.pending ? " (she's still pending there)" : ""}`);
    loadServers();
    return;
  }
  const W = {
    gid, name, steps, pages, errors,
    i: 0, floor: 0,
    chosen: new Set(ob ? ob.chosen : []),
    first: !steps.onboarded,
    seenPrompts: {}, seenOptions: {}, notes: [],
  };
  await new Promise(resolve => { W.resolve = resolve; showStep(W); });
  loadServers();
}

function seen(W, prompts) {
  const now = Date.now();
  for (const p of prompts) {
    W.seenPrompts[p.id] = W.seenPrompts[p.id] || now;
    for (const o of p.options) W.seenOptions[o.id] = W.seenOptions[o.id] || now;
  }
}

function promptHtml(W, p) {
  const options = p.options.map(o => {
    const emoji = o.emoji_img ? `<img class="emo" src="${esc(o.emoji_img)}" alt="">` : esc(o.emoji);
    return `<label class="choice"><input type="${p.single ? "radio" : "checkbox"}" name="p${p.id}" value="${o.id}"${W.chosen.has(o.id) ? " checked" : ""}> ${emoji} ${esc(o.title)}${o.description ? `<span class="muted"> · ${esc(o.description)}</span>` : ""}</label>`;
  }).join("");
  return `<div class="q" data-prompt="${p.id}">
    <div class="q-label">${esc(p.title)}${p.required ? ' <span class="error">*</span>' : ""} <span class="muted">${p.single ? "pick one" : "pick any"}</span></div>
    <div class="choices">${options}</div></div>`;
}

function rulesHtml(form) {
  return (form.description ? `<p class="small-text">${esc(form.description)}</p>` : "") + form.fields.map((f, i) => {
    const label = `<div class="q-label">${esc(f.label || "")}${f.required ? ' <span class="error">*</span>' : ""}</div>${f.description ? `<div class="small-text muted">${esc(f.description)}</div>` : ""}`;
    if (f.field_type === "TERMS") {
      return `<div class="q">${label}<ol class="rules">${(f.values || []).map(v => `<li>${esc(v)}</li>`).join("")}</ol>
        <label class="choice"><input type="checkbox" data-i="${i}" data-terms="1"> she's read and agrees to the rules</label></div>`;
    }
    if (f.field_type === "MULTIPLE_CHOICE") {
      return `<div class="q">${label}${(f.choices || []).map((c, j) => `<label class="opt-row"><input type="radio" name="q${i}" data-i="${i}" value="${j}"> ${esc(c)}</label>`).join("")}</div>`;
    }
    if (f.field_type === "PARAGRAPH") return `<div class="q">${label}<textarea data-i="${i}" maxlength="1000" placeholder="${esc(f.placeholder || "")}"></textarea></div>`;
    return `<div class="q">${label}<input data-i="${i}" maxlength="150" placeholder="${esc(f.placeholder || "")}"></div>`;
  }).join("");
}

function showStep(W) {
  const page = W.pages[W.i];
  const bar = `<div class="steps-bar">${W.pages.map((_, j) => `<span class="${j < W.i ? "past" : j === W.i ? "on" : ""}"></span>`).join("")}</div>`;
  const errors = W.errors.length ? `<div class="error small-text">${W.errors.map(esc).join("<br>")}</div>` : "";
  let heading, body, next = "Next";
  if (page.kind === "prompt") {
    seen(W, [page.prompt]);
    heading = "a few questions before joining";
    body = promptHtml(W, page.prompt);
    if (!W.pages[W.i + 1] || W.pages[W.i + 1].kind !== "prompt") next = "Send answers";
  } else if (page.kind === "rules") {
    heading = "the rules";
    body = rulesHtml(W.steps.verification);
    next = "Agree and send";
  } else {
    seen(W, page.prompts);
    heading = "customize community";
    body = `<p class="small-text muted">These decide which channels and roles she gets. Skip it if you'd rather not.</p>${page.prompts.map(p => promptHtml(W, p)).join("")}`;
    next = "Done";
  }
  openModal(`${W.name || "This server"}: ${heading}`, `
    <form id="step-form">${bar}<div class="small-text muted">step ${W.i + 1} of ${W.pages.length}</div>${errors}${body}
      <div class="actions inline">
        ${W.i > W.floor ? '<button type="button" class="ghost" id="step-back">back</button>' : ""}
        <button id="step-next">${next}</button>
        ${page.kind === "customize" ? '<button type="button" class="ghost" id="step-skip">skip</button>' : ""}
        <span class="error" id="step-error"></span>
      </div></form>`, W.resolve);
  $("#step-back")?.addEventListener("click", () => { W.i -= 1; showStep(W); });
  $("#step-skip")?.addEventListener("click", () => finishSteps(W));
  $("#step-form").addEventListener("submit", e => { e.preventDefault(); nextStep(W, e.target); });
}

async function nextStep(W, form) {
  const page = W.pages[W.i];
  const error = $("#step-error");
  const button = $("#step-next");
  error.textContent = "";
  if (page.kind === "rules") {
    const fields = W.steps.verification.fields;
    const answers = {};
    $$("[data-i]", form).forEach(el => {
      if (el.dataset.terms) { if (el.checked) answers[el.dataset.i] = true; return; }
      if (el.type === "radio") { if (el.checked) answers[el.dataset.i] = Number(el.value); return; }
      if (el.value.trim()) answers[el.dataset.i] = el.value.trim();
    });
    const missing = fields.findIndex((f, i) => (f.required || f.field_type === "TERMS") && answers[i] === undefined);
    if (missing >= 0) { error.textContent = fields[missing].field_type === "TERMS" ? "tick the box to agree to the rules" : `answer "${fields[missing].label}" first`; return; }
    button.disabled = true;
    try {
      const r = await api(`/api/servers/${W.gid}/verify`, { version: W.steps.verification.version, fields, answers });
      W.notes.push(r.status === "SUBMITTED" ? "sent her answers, the server's mods have to approve her" : "agreed to the rules");
    } catch (err) { error.textContent = err.message; button.disabled = false; return; }
    W.floor = W.i + 1;
  } else {
    const prompts = page.kind === "prompt" ? [page.prompt] : page.prompts;
    for (const p of prompts) {
      p.options.forEach(o => W.chosen.delete(o.id));
      $$(`[data-prompt="${p.id}"] input:checked`, form).forEach(i => W.chosen.add(i.value));
    }
    const missing = prompts.find(p => p.required && !p.options.some(o => W.chosen.has(o.id)));
    if (missing) { error.textContent = `answer "${missing.title}" first`; return; }
    const lastBefore = page.kind === "prompt" && (!W.pages[W.i + 1] || W.pages[W.i + 1].kind !== "prompt");
    if (lastBefore || page.kind === "customize") {
      button.disabled = true;
      if (!await sendAnswers(W, error)) { button.disabled = false; return; }
      W.floor = W.i + 1;
    }
  }
  W.i += 1;
  if (W.i >= W.pages.length) finishSteps(W);
  else showStep(W);
}

async function sendAnswers(W, error) {
  const order = W.steps.onboarding.prompts.flatMap(p => p.options.map(o => o.id));
  const options = order.filter(id => W.chosen.has(id));
  try {
    await api(`/api/servers/${W.gid}/onboard`, { options, prompts_seen: W.seenPrompts, options_seen: W.seenOptions, first: W.first });
  } catch (err) { error.textContent = err.message; return false; }
  W.notes.push(W.first ? "answered the questions" : "saved her picks");
  W.first = false;
  return true;
}

function finishSteps(W) {
  const resolve = W.resolve;
  W.resolve = null;
  closeModal();
  toast(`${W.name || "server"}: ${W.notes.join(", ") || "nothing sent"}`);
  if (resolve) resolve();
}

$("#servers tbody").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const row = btn.closest("tr"), gid = row.dataset.id, name = row.querySelector("b").textContent;
  if (btn.dataset.act === "setup") runSteps(gid, name);
  if (btn.dataset.act === "leave") {
    if (!confirm(`Leave ${name}? She'd need a new invite to come back.`)) return;
    try {
      const r = await api(`/api/servers/${gid}/leave`, {});
      toast(`left ${r.left}${r.channels_dropped ? `, and took ${r.channels_dropped} of its channels off her list` : ""}`);
    } catch (err) { toast(err.message); }
    loadServers();
  }
});


const shownCaptchas = new Set();

function loadScript(src) {
  return new Promise((resolve, reject) => {
    if ($(`script[src="${src}"]`)) { resolve(); return; }
    const s = document.createElement("script");
    s.src = src; s.async = true; s.onload = resolve; s.onerror = reject;
    document.head.appendChild(s);
  });
}

async function answerCaptcha(id, token) {
  try { await api(`/api/captchas/${id}`, { token }); } catch { }
  closeModal();
}

async function showCaptcha(c) {
  if (!c || shownCaptchas.has(c.id)) return;
  shownCaptchas.add(c.id);
  openModal("Discord wants a captcha", `
    <p class="small-text">Discord asked her account to prove it's a person (usually when joining a server). Solve it here and she carries on. It waits 5 minutes.</p>
    <div id="captcha-box" class="captcha-box"><span class="muted">loading the captcha…</span></div>
    <p class="small-text muted" id="captcha-note"></p>
    <div class="actions inline"><button class="ghost" id="captcha-cancel">give up on it</button></div>`);
  $("#captcha-cancel").addEventListener("click", () => answerCaptcha(c.id, null));
  const note = $("#captcha-note");
  const fallback = "If it won't load or says the site isn't allowed: Discord only lets its own website show its captchas. Give up on it here, log in to her account in a browser or the Discord app, and join from there instead.";
  try {
    if (c.service === "hcaptcha") {
      await loadScript("https://js.hcaptcha.com/1/api.js?render=explicit&recaptchacompat=off");
      const id = window.hcaptcha.render("captcha-box", {
        sitekey: c.sitekey,
        callback: token => answerCaptcha(c.id, token),
        "error-callback": () => { note.textContent = fallback; },
      });
      if (c.rqdata) window.hcaptcha.setData(id, { rqdata: c.rqdata });
    } else {
      await loadScript("https://www.google.com/recaptcha/api.js?render=explicit");
      await new Promise(r => window.grecaptcha.ready(r));
      window.grecaptcha.render("captcha-box", { sitekey: c.sitekey, callback: token => answerCaptcha(c.id, token) });
    }
    $("#captcha-box .muted")?.remove();
    note.textContent = fallback;
  } catch {
    $("#captcha-box").innerHTML = "";
    note.textContent = fallback;
  }
}

setInterval(async () => {
  try {
    const { captchas } = await api("/api/captchas");
    captchas.forEach(showCaptcha);
  } catch { }
}, 5000);


let dmList = [], dmChannel = null, dmMessages = [], dmTimer = null;

async function loadDms() {
  try { dmList = (await api("/api/dms")).dms; } catch { return; }
  renderDmList();
}

function renderDmList() {
  const q = $("#dm-q").value.trim().toLowerCase();
  $("#dm-list").innerHTML = dmList.filter(d => !q || d.name.toLowerCase().includes(q))
    .map(d => `<a class="mem-item${d.id === dmChannel ? " on" : ""}" href="#dms/${d.id}">${d.group ? "👥 " : ""}${esc(d.name)}</a>`).join("")
    || '<span class="muted">no dms</span>';
}
$("#dm-q").addEventListener("input", renderDmList);

function renderDms(scroll = true) {
  const log = $("#dm-log");
  let lastDay = "";
  log.innerHTML = dmMessages.map(m => {
    const d = new Date(m.t * 1000).toLocaleDateString();
    const sep = d !== lastDay ? `<div class="dm-day">${d}</div>` : "";
    lastDay = d;
    const files = m.attachments.map(a => /\.(png|jpe?g|gif|webp)$/i.test(a.name)
      ? `<a href="${esc(a.url)}" target="_blank" rel="noopener"><img class="dm-img" src="${esc(a.url)}" alt=""></a>`
      : `<a href="${esc(a.url)}" target="_blank" rel="noopener">📎 ${esc(a.name)}</a>`).join("");
    return `${sep}<div class="dm-msg${m.mine ? " mine" : ""}"><div class="dm-who">${esc(m.mine ? "her" : m.author.display)} <span class="muted">${new Date(m.t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}${m.edited ? " · edited" : ""}</span></div><div class="dm-text">${esc(m.text)}${m.stickers.length ? ` <span class="muted">[sticker: ${esc(m.stickers.join(", "))}]</span>` : ""}</div>${files}</div>`;
  }).join("") || '<span class="muted">no messages yet</span>';
  if (dmMessages.length >= 50) log.insertAdjacentHTML("afterbegin", '<button class="ghost mini" id="dm-older">load older</button>');
  if (scroll) log.scrollTop = log.scrollHeight;
}

async function openDm(arg) {
  clearTimeout(dmTimer);
  if (!arg) { dmChannel = null; renderDmList(); return; }
  $("#dm-log").innerHTML = '<span class="muted">loading…</span>';
  try {
    if (arg.startsWith("user/")) {
      const r = await api(`/api/dms/user/${arg.slice(5)}`);
      dmChannel = r.channel;
      dmMessages = r.messages;
      history.replaceState(null, "", `#dms/${dmChannel}`);
    } else {
      dmChannel = arg;
      dmMessages = (await api(`/api/dms/${dmChannel}`)).messages;
    }
  } catch (err) { $("#dm-log").innerHTML = `<span class="error">${esc(err.message)}</span>`; return; }
  const d = dmList.find(x => x.id === dmChannel);
  const modes = ["safe", "normal", "unrestricted"].map(m => `<option${d && m === d.mode ? " selected" : ""}>${m}</option>`).join("");
  const media = ["strict", "moderate", "off"].map(m => `<option${d && m === d.media ? " selected" : ""}>${m}</option>`).join("");
  $("#dm-head").innerHTML = `<b>${esc(d ? d.name : "dm")}</b> <select id="dm-mode" title="how far she can go in this chat">${modes}</select> <select id="dm-media" title="how filtered her gifs and pictures are here (off only works in age-restricted server channels, so it's moderate in dms)">${media}</select>${d && !d.group && d.users[0] ? ` <a class="head-link" href="#memory/${d.users[0].id}">their memory →</a>` : ""}`;
  $("#dm-mode").addEventListener("change", async e => {
    try {
      await api("/api/command", { text: `modeset ${e.target.value} ${dmChannel}` });
      if (d) d.mode = e.target.value;
    } catch (err) { alert(err.message); }
  });
  $("#dm-media").addEventListener("change", async e => {
    try {
      await api("/api/command", { text: `mediafilter ${e.target.value} ${dmChannel}` });
      if (d) d.media = e.target.value;
    } catch (err) { alert(err.message); }
  });
  $("#dm-compose").classList.remove("hidden");
  renderDms();
  renderDmList();
  dmTimer = setTimeout(refreshDm, 10000);
}

async function refreshDm() {
  if (current !== "dms" || !dmChannel) return;
  try {
    const fresh = (await api(`/api/dms/${dmChannel}`)).messages;
    const newest = dmMessages.length ? dmMessages[dmMessages.length - 1].id : null;
    if (fresh.length && fresh[fresh.length - 1].id !== newest) { dmMessages = fresh; renderDms(); }
  } catch { }
  dmTimer = setTimeout(refreshDm, 10000);
}

$("#dm-log").addEventListener("click", async e => {
  if (e.target.id !== "dm-older" || !dmMessages.length) return;
  try {
    const older = (await api(`/api/dms/${dmChannel}?before=${dmMessages[0].id}`)).messages;
    dmMessages = older.concat(dmMessages);
    renderDms(false);
  } catch (err) { toast(err.message); }
});

$("#dm-compose").addEventListener("submit", async e => {
  e.preventDefault();
  const text = $("#dm-text").value.trim();
  if (!text || !dmChannel) return;
  try {
    await api("/api/dms/send", { channel: dmChannel, text });
    $("#dm-text").value = "";
    dmMessages = (await api(`/api/dms/${dmChannel}`)).messages;
    renderDms();
  } catch (err) { toast(`not sent: ${err.message}`); }
});
$("#dm-text").addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#dm-compose").requestSubmit(); }
});
$("#dm-new").addEventListener("submit", e => {
  e.preventDefault();
  const id = $("#dm-new-id").value.trim();
  if (/^\d{15,25}$/.test(id)) location.hash = `dms/user/${id}`;
  else toast("that's not a discord user id");
});
$("#person-dm").addEventListener("click", () => { if (personId) location.hash = `dms/user/${personId}`; });

pages.dms = async arg => { await loadDms(); openDm(arg); };


let friends = [], friendTab = "friend";
const FRIEND_TABS = [["incoming_request", "Requests"], ["friend", "Friends"], ["outgoing_request", "Sent"], ["blocked", "Blocked"]];

async function loadFriends() {
  try { friends = (await api("/api/friends")).relationships; } catch { return; }
  renderFriends();
}

function renderFriends() {
  const counts = Object.fromEntries(FRIEND_TABS.map(([t]) => [t, friends.filter(f => f.type === t).length]));
  $("#f-tabs").innerHTML = FRIEND_TABS.map(([t, label]) => `<button class="tab${t === friendTab ? " on" : ""}" data-tab="${t}">${label} <span class="count">${counts[t]}</span></button>`).join("");
  const q = $("#f-q").value.trim().toLowerCase();
  const rows = friends.filter(f => f.type === friendTab && (!q || `${f.user.display} ${f.user.name} ${f.nick}`.toLowerCase().includes(q)));
  const buttons = f => {
    const id = f.user.id;
    if (f.type === "incoming_request") return `<button data-f="accept" data-id="${id}">accept</button><button class="ghost" data-f="decline" data-id="${id}">decline</button><button class="danger" data-f="block" data-id="${id}">block</button>`;
    if (f.type === "outgoing_request") return `<button class="ghost" data-f="cancel" data-id="${id}">cancel</button>`;
    if (f.type === "blocked") return `<button class="ghost" data-f="unblock" data-id="${id}">unblock</button>`;
    return `<a class="btn" href="#dms/user/${id}">message</a>${f.known ? `<a class="btn ghost" href="#memory/${id}">memory</a>` : ""}<button class="ghost" data-f="unfriend" data-id="${id}">unfriend</button><button class="danger" data-f="block" data-id="${id}">block</button>`;
  };
  $("#friends").innerHTML = rows.map(f => `
    <div class="friend">
      ${f.user.avatar ? `<img src="${esc(f.user.avatar)}" alt="">` : '<div class="invite-icon">?</div>'}
      <div class="f-info"><b>${esc(f.user.display)}</b> <span class="muted">${esc(f.user.name)}</span>${f.nick ? `<div class="small-text muted">nicknamed ${esc(f.nick)}</div>` : ""}${f.since ? `<div class="small-text muted">since ${new Date(f.since * 1000).toLocaleDateString()}</div>` : ""}</div>
      <div class="f-actions">${buttons(f)}</div>
    </div>`).join("") || '<span class="muted">nobody here</span>';
}

$("#f-tabs").addEventListener("click", e => {
  const tab = e.target.closest("[data-tab]");
  if (tab) { friendTab = tab.dataset.tab; renderFriends(); }
});
$("#f-q").addEventListener("input", renderFriends);
$("#friends").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-f]");
  if (!btn) return;
  const action = btn.dataset.f;
  if (["unfriend", "block"].includes(action) && !confirm(`${action} them?`)) return;
  btn.disabled = true;
  try { toast((await api(`/api/friends/${btn.dataset.id}`, { action })).result); } catch (err) { toast(err.message); }
  setTimeout(loadFriends, 800);
});

pages.friends = loadFriends;


function size(n) {
  return n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : n > 1e3 ? `${(n / 1e3).toFixed(0)} KB` : `${n} B`;
}

async function loadHealth() {
  let h;
  try { h = await api("/api/health"); } catch { return; }
  $("#services tbody").innerHTML = h.services.map(s => `
    <tr><td><b>${esc(s.name)}</b></td>
    <td><span class="dot ${s.state === "ok" ? "on" : s.state === "off" ? "" : "off"}"></span> ${esc(s.state === "ok" ? "fine" : s.state === "off" ? "not set up" : `not answering (${s.detail})`)}</td>
    <td>${s.ms != null ? `${s.ms} ms` : "–"}</td><td class="muted">${esc(s.url)}${s.state === "ok" && s.detail && s.name === "discord" ? ` · ${esc(s.detail)}` : ""}</td></tr>`).join("");
  $("#last-save").textContent = h.last_save ? `last saved ${ago(h.last_save)} (she saves every 10 seconds)` : "";
  $("#backups").innerHTML = h.backups.length
    ? `<div class="small-text"><b>Backups</b>${h.backups.map(b => `<div>${esc(b.name)} <span class="muted">${size(b.size)} · ${ago(b.t)}</span></div>`).join("")}</div>`
    : '<div class="small-text muted">no backups yet</div>';
  drawFiles(h.files);
  const problems = $("#problems");
  problems.innerHTML = "";
  h.problems.slice().reverse().forEach(p => problems.appendChild(logRow(p)));
  if (!h.problems.length) problems.innerHTML = '<div class="ln">nothing has gone wrong lately 🎉</div>';
}

function drawFiles(files) {
  const canvas = $("#files-chart");
  const { g, w, h } = sizedCanvas(canvas, 240);
  g.clearRect(0, 0, w, h);
  const total = files.reduce((s, f) => s + f.size, 0) || 1;
  const big = files.slice().sort((a, b) => b.size - a.size);
  const top = big.slice(0, 7), rest = big.slice(7).reduce((s, f) => s + f.size, 0);
  const parts = rest ? [...top, { name: "everything else", size: rest }] : top;
  const colors = [css("--head"), css("--green"), css("--yellow"), css("--red"), "#605ca8", "#d81b60", "#39cccc", "#999"];
  const cx = Math.min(w / 2, 130), cy = h / 2, r = Math.min(cy, cx) - 10;
  let a = -Math.PI / 2;
  parts.forEach((p, i) => {
    const da = (p.size / total) * Math.PI * 2;
    g.fillStyle = colors[i % colors.length];
    g.beginPath(); g.moveTo(cx, cy); g.arc(cx, cy, r, a, a + da); g.closePath(); g.fill();
    a += da;
  });
  g.fillStyle = css("--card");
  g.beginPath(); g.arc(cx, cy, r * 0.58, 0, Math.PI * 2); g.fill();
  g.fillStyle = css("--text"); g.font = "600 14px Segoe UI, Arial"; g.textAlign = "center";
  g.fillText(size(total), cx, cy + 5);
  $("#files-list").innerHTML = parts.map((p, i) => `<div><span class="key" style="background:${colors[i % colors.length]}"></span>${esc(p.name)} <span class="muted">${size(p.size)}</span></div>`).join("");
}

$("#health-refresh").addEventListener("click", loadHealth);
$("#save-now").addEventListener("click", async () => {
  try { await api("/api/save", {}); toast("saved"); } catch (err) { toast(err.message); }
  loadHealth();
});
$("#backup-now").addEventListener("click", async e => {
  e.target.disabled = true;
  try { const b = await api("/api/backup", {}); toast(`backup made: ${b.name} (${size(b.size)})`); } catch (err) { toast(err.message); }
  e.target.disabled = false;
  loadHealth();
});

pages.health = loadHealth;


const B = { items: [], drag: null, running: false, images: {} };

async function loadBubbles(who, days) {
  let data;
  try { data = await api(`/api/emoji?who=${who}&days=${days}`); } catch { return; }
  const canvas = $("#bubbles");
  const w = canvas.offsetWidth || 600, h = 320;
  const max = data.emoji.length ? data.emoji[0].n : 1;
  B.items = data.emoji.map(e => ({
    ...e,
    r: 12 + 38 * Math.sqrt(e.n / max),
    x: w / 2 + (Math.random() - 0.5) * w * 0.6,
    y: h / 2 + (Math.random() - 0.5) * h * 0.6,
    vx: 0, vy: 0,
  }));
  for (const e of B.items) {
    if (e.img && !B.images[e.img]) { const img = new Image(); img.src = e.img; B.images[e.img] = img; }
  }
  if (!B.running) { B.running = true; requestAnimationFrame(bubbleLoop); }
}

function bubbleLoop() {
  if (current !== "words") { B.running = false; return; }
  const canvas = $("#bubbles");
  const { g, w, h } = sizedCanvas(canvas, 320);
  const items = B.items;
  for (const a of items) {
    if (B.drag && B.drag.item === a) continue;
    a.vx += (w / 2 - a.x) * 0.0015; a.vy += (h / 2 - a.y) * 0.003;
  }
  for (let i = 0; i < items.length; i++) {
    for (let j = i + 1; j < items.length; j++) {
      const a = items[i], b = items[j];
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.sqrt(dx * dx + dy * dy) || 0.01, overlap = a.r + b.r + 2 - d;
      if (overlap > 0) {
        const push = overlap / 2, ux = dx / d, uy = dy / d;
        if (!(B.drag && B.drag.item === a)) { a.x -= ux * push; a.y -= uy * push; a.vx -= ux * 0.3; a.vy -= uy * 0.3; }
        if (!(B.drag && B.drag.item === b)) { b.x += ux * push; b.y += uy * push; b.vx += ux * 0.3; b.vy += uy * 0.3; }
      }
    }
  }
  g.clearRect(0, 0, w, h);
  for (const a of items) {
    if (!(B.drag && B.drag.item === a)) {
      a.vx *= 0.88; a.vy *= 0.88; a.x += a.vx; a.y += a.vy;
      a.x = Math.max(a.r, Math.min(w - a.r, a.x)); a.y = Math.max(a.r, Math.min(h - a.r, a.y));
    }
    g.fillStyle = "rgba(60,141,188,.10)";
    g.beginPath(); g.arc(a.x, a.y, a.r, 0, Math.PI * 2); g.fill();
    const img = a.img && B.images[a.img];
    if (img && img.complete && img.naturalWidth) g.drawImage(img, a.x - a.r * 0.7, a.y - a.r * 0.7, a.r * 1.4, a.r * 1.4);
    else {
      g.font = `${a.r * 1.15}px "Segoe UI Emoji", "Apple Color Emoji", sans-serif`;
      g.textAlign = "center"; g.textBaseline = "middle";
      g.fillStyle = css("--text");
      g.fillText(a.img ? a.e.slice(1, 3) : a.e, a.x, a.y + 1);
    }
    if (a.r > 26) { g.font = "11px Segoe UI, Arial"; g.fillStyle = css("--muted"); g.fillText(`${a.n}×`, a.x, a.y + a.r - 8); }
  }
  if (!items.length) { g.fillStyle = css("--muted"); g.font = "13px Segoe UI, Arial"; g.textAlign = "left"; g.fillText("no emoji in that time", 10, 24); }
  requestAnimationFrame(bubbleLoop);
}

(() => {
  const canvas = $("#bubbles");
  const at = ev => { const r = canvas.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; };
  canvas.addEventListener("mousedown", ev => {
    const p = at(ev);
    const item = B.items.find(a => (a.x - p.x) ** 2 + (a.y - p.y) ** 2 <= a.r ** 2);
    if (item) B.drag = { item };
  });
  canvas.addEventListener("mousemove", ev => {
    const p = at(ev);
    if (B.drag) { B.drag.item.x = p.x; B.drag.item.y = p.y; return; }
    const item = B.items.find(a => (a.x - p.x) ** 2 + (a.y - p.y) ** 2 <= a.r ** 2);
    canvas.title = item ? `${item.e} used ${item.n}×` : "";
    canvas.style.cursor = item ? "grab" : "default";
  });
  window.addEventListener("mouseup", () => {
    if (B.drag) { const a = B.drag.item; a.vx = (Math.random() - 0.5) * 8; a.vy = -6; }
    B.drag = null;
  });
})();
