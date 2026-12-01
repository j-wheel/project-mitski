"use strict";


let gate = null, gateGid = null, gateTab = null;
const shownForms = new Set();
const BUTTON_STYLES = { 1: "primary", 2: "secondary", 3: "success", 4: "danger", 5: "link", 6: "premium" };

function emojiHtml(e) {
  if (!e || !(e.id || e.name)) return "";
  if (e.id) return `<img class="emo" src="https://cdn.discordapp.com/emojis/${esc(e.id)}.${e.animated ? "gif" : "png"}?size=32" alt="${esc(e.name || "")}">`;
  return esc(e.name);
}

function hexColor(n, fallback) {
  return n == null || n === "" ? fallback : `#${Number(n).toString(16).padStart(6, "0")}`;
}

function mediaUrl(m) {
  return (m && (m.proxy_url || m.url)) || "";
}

function dtext(s) {
  return md(s)
    .replace(/&lt;(a?):(\w+):(\d+)&gt;/g, (_, a, n, id) => `<img class="emo" src="https://cdn.discordapp.com/emojis/${id}.${a ? "gif" : "png"}?size=32" alt=":${n}:">`)
    .replace(/&lt;#(\d+)&gt;/g, "<span class=\"mention\">#channel</span>")
    .replace(/&lt;@&amp;(\d+)&gt;/g, "<span class=\"mention\">@role</span>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, (_, t, u) => `<a href="${u}" target="_blank" rel="noopener">${t}</a>`)
    .replace(/__([^_]+)__/g, "<u>$1</u>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<i>$2</i>");
}

function embedHtml(e) {
  const thumb = mediaUrl(e.thumbnail), image = mediaUrl(e.image);
  return `<div class="embed" style="border-left-color:${hexColor(e.color, "var(--border)")}">
    ${thumb ? `<img class="e-thumb" src="${esc(thumb)}" alt="">` : ""}
    ${e.author && e.author.name ? `<div class="e-author">${e.author.icon_url ? `<img src="${esc(e.author.proxy_icon_url || e.author.icon_url)}" alt="">` : ""}${esc(e.author.name)}</div>` : ""}
    ${e.title ? `<div class="e-title">${e.url ? `<a href="${esc(e.url)}" target="_blank" rel="noopener">${dtext(e.title)}</a>` : dtext(e.title)}</div>` : ""}
    ${e.description ? `<div class="e-desc">${dtext(e.description)}</div>` : ""}
    ${(e.fields || []).length ? `<div class="e-fields">${e.fields.map(f => `<div class="e-field${f.inline ? " inline" : ""}"><b>${dtext(f.name)}</b><div>${dtext(f.value)}</div></div>`).join("")}</div>` : ""}
    ${image ? `<a href="${esc(image)}" target="_blank" rel="noopener"><img class="e-img" src="${esc(image)}" alt=""></a>` : ""}
    ${e.footer && e.footer.text ? `<div class="e-foot muted">${esc(e.footer.text)}</div>` : ""}
  </div>`;
}

function compHtml(c, m) {
  if (!c) return "";
  const kids = list => (list || []).map(x => compHtml(x, m)).join("");
  switch (c.type) {
    case 1: return `<div class="c-row">${kids(c.components)}</div>`;
    case 2: {
      const label = `${emojiHtml(c.emoji)} ${esc(c.label || "")}`.trim();
      if (c.style === 5) return `<a class="c-btn link" href="${esc(c.url || "")}" target="_blank" rel="noopener" title="opens a website in your browser">${label} ↗</a>`;
      return `<button type="button" class="c-btn ${BUTTON_STYLES[c.style] || "secondary"}" data-m="${m.id}" data-cid="${esc(c.custom_id || "")}"${c.disabled ? " disabled" : ""}>${label || "&nbsp;"}</button>`;
    }
    case 3: {
      const many = (c.max_values ?? 1) > 1;
      const options = (c.options || []).map(o => `<option value="${esc(o.value)}">${o.emoji && !o.emoji.id ? `${esc(o.emoji.name)} ` : ""}${esc(o.label)}${o.description ? ` – ${esc(o.description)}` : ""}</option>`).join("");
      return `<div class="c-select" data-m="${m.id}" data-cid="${esc(c.custom_id)}">
        <select${many ? ` multiple size="${Math.min(6, (c.options || []).length)}"` : ""}${c.disabled ? " disabled" : ""}>${many ? "" : `<option value="">${esc(c.placeholder || "Make a selection")}</option>`}${options}</select>
        ${many ? `<button type="button" class="mini" data-pick="1">pick ${c.min_values ?? 1}${(c.max_values ?? 1) !== (c.min_values ?? 1) ? `–${c.max_values}` : ""}</button>` : ""}</div>`;
    }
    case 5: case 6: case 7: case 8:
      return `<div class="small-text muted">[${esc(c.placeholder || "a menu of people, roles or channels")}: only works in the Discord app]</div>`;
    case 9: return `<div class="c-section"><div class="c-sec-body">${kids(c.components)}</div>${c.accessory ? `<div class="c-acc">${compHtml(c.accessory, m)}</div>` : ""}</div>`;
    case 10: return `<div class="c-text">${dtext(c.content)}</div>`;
    case 11: return `<img class="c-thumb" src="${esc(mediaUrl(c.media))}" alt="">`;
    case 12: return `<div class="c-gallery">${(c.items || []).map(i => `<a href="${esc(mediaUrl(i.media))}" target="_blank" rel="noopener"><img src="${esc(mediaUrl(i.media))}" alt=""></a>`).join("")}</div>`;
    case 13: return `<div class="small-text">📎 ${esc(c.name || "a file")}</div>`;
    case 14: return c.divider === false ? '<div class="c-gap"></div>' : '<hr class="c-sep">';
    case 17: return `<div class="c-container" style="border-left-color:${hexColor(c.accent_color, "var(--border)")}">${kids(c.components)}</div>`;
    default: return "";
  }
}

function gateMsgHtml(m, showWhere) {
  const when = new Date(m.t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  const where = showWhere ? (m.where === "dm" ? " · in her dms" : m.where ? ` · #${esc(m.where)}` : "") : "";
  const files = m.attachments.map(a => a.image
    ? `<a href="${esc(a.url)}" target="_blank" rel="noopener"><img class="dm-img" src="${esc(a.url)}" alt=""></a>`
    : `<a href="${esc(a.url)}" target="_blank" rel="noopener">📎 ${esc(a.name)}</a>`).join("");
  const reactions = m.reactions.map(r => `<button type="button" class="c-react${r.me ? " on" : ""}" data-m="${m.id}" data-name="${esc(r.name)}" data-eid="${esc(r.id || "")}" title="${r.me ? "take her reaction off" : "react as her"}">${emojiHtml(r)} ${r.count}</button>`).join("");
  return `<div class="g-msg${m.ephemeral ? " eph" : ""}${m.mine ? " mine" : ""}" data-id="${m.id}">
    ${m.author.avatar ? `<img class="g-av" src="${esc(m.author.avatar)}" alt="">` : '<div class="g-av"></div>'}
    <div class="g-body">
      <div class="dm-who">${esc(m.mine ? "her" : m.author.name)}${m.author.bot ? ' <span class="badge info">APP</span>' : ""} <span class="muted">${when}${where}${m.used ? ` · answering /${esc(m.used)}` : ""}${m.ephemeral ? " · only she can see this" : ""}</span></div>
      ${m.content ? `<div class="dm-text">${dtext(m.content)}</div>` : ""}
      ${m.embeds.map(embedHtml).join("")}${files}${m.components.map(c => compHtml(c, m)).join("")}
      ${reactions ? `<div class="c-reacts">${reactions}</div>` : ""}
    </div></div>`;
}


async function loadGate() {
  if (!gateGid) return;
  try { gate = await api(`/api/gate/${gateGid}`); } catch (err) {
    $("#gate-status").innerHTML = `<span class="error">${esc(err.message)}</span>`;
    return;
  }
  $("#gate-title").textContent = `Getting her into ${gate.guild.name}`;
  renderGateStatus();
  if (!gate.channels.some(c => c.id === gateTab)) gateTab = gate.channels.length ? gate.channels[0].id : null;
  renderGateChannel();
  renderReplies();
  gate.modals.forEach(showForm);
}

function renderGateStatus() {
  const v = gate.verification;
  const needs = v.needs.map(n => `<div class="small-text">${n.ok === true ? "✅" : n.wait ? "⏳" : n.ok === false ? "❌" : "❔"} ${esc(n.text)}${n.wait ? ` <span class="muted">(${Math.ceil(n.wait / 60)} more min)</span>` : ""}</div>`).join("");
  $("#gate-status").innerHTML = `
    <div class="small-text">Discord's own check here: <b>${esc(v.level)}</b>${v.needs.length ? "" : " (nothing to wait for)"}</div>${needs}
    ${gate.pending ? '<div class="notice small-text">She still has this server\'s rules or questions to answer before she can talk. <button id="gate-steps">go through them</button></div>' : ""}
    <div class="small-text muted">These are the channels a new member is meant to look at. Click, pick or react like a new member would: whatever a bot then shows only her (a captcha picture, a code, a question) turns up under "Replies to her", and forms pop up on top. Link buttons (↗) are websites, like Double Counter or Bloxlink: they open in your browser and need you logged in to Discord as her there, so read what they ask for before agreeing.</div>`;
  $("#gate-steps")?.addEventListener("click", () => runSteps(gate.guild.id, gate.guild.name).then(loadGate));
}

function renderGateChannel() {
  $("#gate-tabs").innerHTML = gate.channels.map(c => `<button type="button" class="tab${c.id === gateTab ? " on" : ""}" data-gtab="${c.id}">#${esc(c.name)}${c.category ? ` <span class="count">${esc(c.category)}</span>` : ""}</button>`).join("")
    || '<span class="muted">she can\'t see any channels here yet</span>';
  const ch = gate.channels.find(c => c.id === gateTab);
  const log = $("#gate-log");
  if (!ch) { log.innerHTML = '<span class="muted">nothing to show</span>'; $("#gate-compose").classList.add("hidden"); return; }
  log.innerHTML = (ch.error ? `<div class="error small-text">${esc(ch.error)}</div>` : "")
    + (ch.messages.map(m => gateMsgHtml(m, false)).join("") || '<span class="muted">no messages in this channel</span>');
  log.scrollTop = log.scrollHeight;
  $("#gate-compose").classList.toggle("hidden", !ch.can_send && !ch.commands);
  $("#gate-text").disabled = !ch.can_send;
  $("#gate-text").placeholder = ch.can_send ? "type in this channel as her (a code, !verify, I agree...)" : "she can't type in this channel";
  $("#gate-slash").classList.toggle("hidden", !ch.commands);
  $("#gate-commands").innerHTML = "";
}

function renderReplies() {
  const box = $("#gate-replies");
  box.innerHTML = gate.replies.map(m => gateMsgHtml(m, true)).join("") || '<span class="muted">nothing yet. click something and the bot\'s answer shows up here</span>';
  box.scrollTop = box.scrollHeight;
}

function gateLater() {
  setTimeout(() => { if (current === "gate") loadGate(); }, 2500);
}

function gateCaught(m) {
  if (current !== "gate" || !gate) {
    if (m.ephemeral || m.used) toast(`${m.author.name || "a bot"} answered her${m.guild ? "" : " in her dms"}: see "get in" on that server`);
    return;
  }
  if (m.guild && m.guild !== gate.guild.id) return;
  const i = gate.replies.findIndex(x => x.id === m.id);
  if (i >= 0) gate.replies[i] = m; else gate.replies.push(m);
  renderReplies();
  const ch = gate.channels.find(c => c.id === m.channel);
  if (ch) {
    const j = ch.messages.findIndex(x => x.id === m.id);
    if (j >= 0) ch.messages[j] = m; else ch.messages.push(m);
    if (ch.id === gateTab) renderGateChannel();
  }
}

function findGateMessage(mid) {
  if (!gate) return null;
  return gate.replies.find(m => m.id === mid) || gate.channels.flatMap(c => c.messages).find(m => m.id === mid);
}

async function gateUse(mid, cid, values) {
  try {
    const r = await api("/api/gate/use", { message: mid, custom_id: cid, values });
    if (r.url) { window.open(r.url, "_blank", "noopener"); return; }
    toast(r.ok === false ? "the bot said that didn't work (\"This interaction failed\")" : r.ok ? "done, watch for the bot's reply" : r.note || "sent");
  } catch (err) { toast(err.message); }
  gateLater();
}

$("#page-gate").addEventListener("click", async e => {
  const tab = e.target.closest("[data-gtab]");
  if (tab) { gateTab = tab.dataset.gtab; renderGateChannel(); return; }
  const btn = e.target.closest(".c-btn[data-cid]");
  if (btn) { btn.disabled = true; await gateUse(btn.dataset.m, btn.dataset.cid); btn.disabled = false; return; }
  const pick = e.target.closest("[data-pick]");
  if (pick) {
    const box = pick.closest(".c-select");
    gateUse(box.dataset.m, box.dataset.cid, [...box.querySelector("select").selectedOptions].map(o => o.value));
    return;
  }
  const react = e.target.closest(".c-react");
  if (react) {
    react.disabled = true;
    try {
      const r = await api("/api/gate/react", { message: react.dataset.m, name: react.dataset.name, id: react.dataset.eid || null, on: !react.classList.contains("on") });
      const m = findGateMessage(react.dataset.m);
      if (m) Object.assign(m, r.message);
      renderGateChannel();
      renderReplies();
    } catch (err) { toast(err.message); react.disabled = false; }
    gateLater();
  }
});
$("#page-gate").addEventListener("change", e => {
  const sel = e.target.closest(".c-select select:not([multiple])");
  if (!sel || !sel.value) return;
  const box = sel.closest(".c-select");
  gateUse(box.dataset.m, box.dataset.cid, [sel.value]);
});
$("#gate-refresh").addEventListener("click", loadGate);

$("#gate-compose").addEventListener("submit", async e => {
  e.preventDefault();
  const text = $("#gate-text").value.trim();
  if (!text || !gateTab) return;
  try {
    await api("/api/gate/send", { channel: gateTab, text });
    $("#gate-text").value = "";
    toast("sent");
  } catch (err) { toast(`not sent: ${err.message}`); }
  gateLater();
});
$("#gate-text").addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#gate-compose").requestSubmit(); }
});

$("#gate-slash").addEventListener("click", async () => {
  const box = $("#gate-commands");
  box.innerHTML = '<span class="muted">asking discord which commands she can use here…</span>';
  let commands;
  try { ({ commands } = await api(`/api/gate/commands/${gateTab}`)); } catch (err) { box.innerHTML = `<span class="error">${esc(err.message)}</span>`; return; }
  const field = o => {
    if (o.choices.length) return `<select name="${esc(o.name)}"><option value=""></option>${o.choices.map(c => `<option>${esc(c)}</option>`).join("")}</select>`;
    if (o.type === "boolean") return `<select name="${esc(o.name)}"><option value=""></option><option>true</option><option>false</option></select>`;
    const hint = ["user", "role", "channel", "mentionable"].includes(o.type) ? `${o.type} id` : o.type;
    return `<input name="${esc(o.name)}" placeholder="${esc(hint)}">`;
  };
  box.innerHTML = commands.length ? commands.map(c => `
    <details class="slash"><summary><b>/${esc(c.path)}</b> <span class="muted">${esc(c.description)}${c.app ? ` · ${esc(c.app)}` : ""}</span></summary>
      <form data-path="${esc(c.path)}" autocomplete="off">${c.options.map(o => `<label class="slash-opt"><span>${esc(o.name)}${o.required ? ' <span class="error">*</span>' : ""} <span class="muted">${esc(o.description)}</span></span>${field(o)}</label>`).join("")}
        <button>use /${esc(c.path)}</button></form></details>`).join("")
    : '<span class="muted">no commands she can use here</span>';
});
$("#gate-commands").addEventListener("submit", async e => {
  e.preventDefault();
  const form = e.target;
  const options = Object.fromEntries([...new FormData(form)].filter(([, v]) => v !== ""));
  try {
    const r = await api("/api/gate/command", { channel: gateTab, path: form.dataset.path, options });
    toast(r.ok === false ? "the bot said that didn't work" : r.ok ? "done, watch for the bot's reply" : r.note || "sent");
  } catch (err) { toast(err.message); }
  gateLater();
});


function showForm(f) {
  if (!f || shownForms.has(f.id)) return;
  shownForms.add(f.id);
  const input = x => x.paragraph
    ? `<textarea data-k="${x.key}"${x.max ? ` maxlength="${x.max}"` : ""} placeholder="${esc(x.placeholder)}">${esc(x.value)}</textarea>`
    : `<input data-k="${x.key}"${x.max ? ` maxlength="${x.max}"` : ""} placeholder="${esc(x.placeholder)}" value="${esc(x.value)}">`;
  openModal(`${f.title}${f.app ? ` · ${f.app}` : ""}`, `
    <form id="bot-form" autocomplete="off">
      <p class="small-text muted">A bot popped this up for her. Fill it in and send it: it stops working 15 minutes after it opened.</p>
      ${f.partial ? '<p class="small-text error">Part of this form uses a layout the dashboard can\'t show. If it doesn\'t go through, answer it in the Discord app.</p>' : ""}
      ${f.fields.map(x => `<div class="q"><div class="q-label">${esc(x.label)}${x.required ? ' <span class="error">*</span>' : ""}</div>${input(x)}</div>`).join("")}
      <div class="actions inline"><button>Send</button><button type="button" class="ghost" id="bot-form-cancel">cancel</button><span class="error" id="bot-form-error"></span></div>
    </form>`);
  $("#bot-form-cancel").addEventListener("click", () => {
    api(`/api/modals/${f.id}/dismiss`, {}).catch(() => {});
    closeModal();
  });
  $("#bot-form").addEventListener("submit", async e => {
    e.preventDefault();
    const values = {};
    $$("[data-k]", e.target).forEach(i => { values[i.dataset.k] = i.value; });
    try {
      const r = await api(`/api/modals/${f.id}`, { values });
      closeModal();
      toast(r.ok === false ? "the bot said that didn't work" : r.ok ? "sent, watch for the bot's reply" : r.note || "sent");
    } catch (err) { $("#bot-form-error").textContent = err.message; }
    gateLater();
  });
}

pages.gate = async arg => {
  if (arg && arg !== gateGid) { gateGid = arg; gateTab = null; gate = null; }
  if (!gateGid) { $("#gate-status").innerHTML = '<span class="muted">pick "get in" on a server</span>'; return; }
  await loadGate();
};
