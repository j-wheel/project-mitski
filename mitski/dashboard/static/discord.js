"use strict";


const DC = {
  tree: [], dms: [], pace: { default: 0, low: -30, high: 120 },
  guild: null, channel: null, messages: [], timer: null, reply: null, loaded: false, notes: {},
};
const HOME = "@me";
const DC_MODES = ["safe", "normal", "unrestricted"];
const DC_MEDIA = ["strict", "moderate", "off"];

function paceWords(m) {
  if (!m) return "her usual pace";
  const size = Math.abs(m);
  const amount = size < 60 ? `${+size.toFixed(2)} min` : `${+(size / 60).toFixed(2)}h`;
  return m > 0 ? `${amount} slower` : `up to ${amount} quicker`;
}

function paceShort(m) {
  return m ? `${m > 0 ? "+" : "-"}${+Math.abs(m).toFixed(2)}m` : "0m";
}

function paceToSlider(m) {
  const { low, high } = DC.pace;
  if (!m) return 0;
  return m > 0 ? Math.round(100 * Math.sqrt(Math.min(1, m / high))) : -Math.round(100 * Math.sqrt(Math.min(1, m / low)));
}

function sliderToPace(s) {
  const { low, high } = DC.pace;
  const f = (Math.abs(s) / 100) ** 2;
  const m = s >= 0 ? high * f : low * f;
  const step = Math.abs(m) < 2 ? 0.25 : Math.abs(m) < 10 ? 0.5 : 1;
  return Math.round(m / step) * step;
}

function dcServer(gid) { return DC.tree.find(g => g.id === gid) || null; }
function dcDm(cid) { return DC.dms.find(d => d.id === cid) || null; }
function dcChannel(g, cid) { return g ? g.channels.find(c => c.id === cid) || null : null; }

async function dcLoad() {
  try {
    const [browse, dms] = await Promise.all([api("/api/browse"), api("/api/dms")]);
    DC.tree = browse.servers;
    DC.dms = dms.dms;
    DC.pace = browse.pace || DC.pace;
    DC.loaded = true;
  } catch (err) {
    $("#dc-list").innerHTML = `<span class="error">${esc(err.message)}</span>`;
  }
}

async function loadServers() {
  await dcLoad();
  if (current === "discord") dcRender();
}

function dcRender() {
  renderList();
  renderPanel();
  renderHead();
}

function channelHtml(g, c, q) {
  if (q && !c.name.toLowerCase().includes(q)) return "";
  const icon = c.kind === "thread" ? "↳" : c.kind === "voice" || c.kind === "stage" ? "🔊" : c.kind === "forum" ? "💬" : "#";
  const cls = `br-chan${c.id === DC.channel ? " on" : ""}${c.can_read ? "" : " locked"}${c.kind === "thread" ? " thread" : ""}${c.muted ? " muted-ch" : ""}`;
  const tags = (c.hers ? ' <span class="badge info">hers</span>' : "")
    + (c.muted ? ' <span class="badge">muted</span>' : "")
    + (c.pace != null ? ` <span class="badge pace" title="reply pace: ${esc(paceWords(c.pace))}">${esc(paceShort(c.pace))}</span>` : "")
    + (c.nsfw ? ' <span class="badge bad">18+</span>' : "")
    + (c.can_read && !c.can_send ? ' <span class="muted">read only</span>' : "");
  return c.can_read
    ? `<a class="${cls}" href="#discord/${g.id}/${c.id}" title="${esc(c.topic)}">${icon} ${esc(c.name)}${tags}</a>`
    : `<span class="${cls}" title="she can't read this one">${icon} ${esc(c.name)}</span>`;
}

function channelsHtml(g, q) {
  let cat = null, out = "";
  for (const c of g.channels) {
    const row = channelHtml(g, c, q);
    if (!row) continue;
    if (c.kind !== "thread" && c.category !== cat) {
      cat = c.category;
      if (cat) out += `<div class="br-cat">${esc(cat)}</div>`;
    }
    out += row;
  }
  return out || '<span class="muted br-chan">no channels</span>';
}

function dmsHtml(q) {
  return DC.dms.filter(d => !q || d.name.toLowerCase().includes(q)).map(d =>
    `<a class="br-chan${d.id === DC.channel ? " on" : ""}" href="#discord/${HOME}/${d.id}">${d.group ? "👥" : "@"} ${esc(d.name)}${d.mode !== "safe" ? ` <span class="badge ${esc(d.mode)}">${esc(d.mode)}</span>` : ""}${d.pace != null ? ` <span class="badge pace">${esc(paceShort(d.pace))}</span>` : ""}</a>`).join("")
    || '<span class="muted br-chan">no dms</span>';
}

function renderList() {
  const q = $("#dc-q").value.trim().toLowerCase();
  const home = DC.guild === HOME;
  const dmHit = !q || DC.dms.some(d => d.name.toLowerCase().includes(q));
  let html = dmHit ? `<a class="mem-item${home ? " on" : ""}" href="#discord/${home ? "" : HOME}">✉ Direct messages</a>${home || q ? dmsHtml(q) : ""}` : "";
  html += DC.tree.map(g => {
    const open = g.id === DC.guild;
    const hit = !q || g.name.toLowerCase().includes(q) || g.channels.some(c => c.name.toLowerCase().includes(q));
    if (!hit) return "";
    const icon = g.icon ? `<img class="br-icon" src="${esc(g.icon)}" alt="">` : "";
    const head = `<a class="mem-item${open ? " on" : ""}" href="#discord/${g.id}">${icon}${esc(g.name)} <span class="badge ${esc(g.mode)}">${esc(g.mode)}</span>${g.away ? ' <span class="badge">away</span>' : ""}</a>`;
    return head + (open || q ? channelsHtml(g, open ? "" : q) : "");
  }).join("");
  html += `<a class="mem-item join-item${DC.guild === "join" ? " on" : ""}" href="#discord/join">+ Join a server</a>`;
  $("#dc-list").innerHTML = html;
  $("#dc-new-dm").classList.toggle("hidden", !home);
}
$("#dc-q").addEventListener("input", renderList);

function renderHead() {
  const head = $("#dc-head");
  if (DC.guild === "join") { head.textContent = "Join a server"; return; }
  if (DC.guild === HOME) {
    const d = dcDm(DC.channel);
    head.innerHTML = d
      ? `<b>${esc(d.name)}</b>${!d.group && d.users[0] ? ` <a class="head-link" href="#memory/${d.users[0].id}">their memory →</a>` : ""}`
      : "Pick a dm";
    return;
  }
  const g = dcServer(DC.guild), c = dcChannel(g, DC.channel);
  if (!g) { head.textContent = "Pick a server"; return; }
  head.innerHTML = c
    ? `<b>${esc(g.name)}</b> › ${c.kind === "thread" ? "↳" : "#"}${esc(c.name)}${c.topic ? ` <span class="muted">${esc(c.topic)}</span>` : ""}`
    : `<b>${esc(g.name)}</b>`;
}

function check(act, on, label, title) {
  return `<label class="p-check" title="${esc(title || "")}"><input type="checkbox" data-act="${act}"${on ? " checked" : ""}> ${esc(label)}</label>`;
}

function pick(act, value, options, title) {
  return `<select data-act="${act}" title="${esc(title || "")}">${options.map(o => `<option${o === value ? " selected" : ""}>${o}</option>`).join("")}</select>`;
}

function paceControl(id, own, inherited, from) {
  const value = own ?? inherited;
  const high = DC.pace.high >= 60 ? `${+(DC.pace.high / 60).toFixed(2)}h` : `${DC.pace.high}m`;
  return `<div class="pace-box" data-id="${id}">
    <div class="pace-top"><b class="pace-val">${esc(paceWords(value))}</b>
      ${own == null ? `<span class="muted small">from ${esc(from)}</span>` : `<button type="button" class="ghost mini" data-pace-reset="${id}" title="use ${esc(from)}'s pace again">reset</button>`}</div>
    <input type="range" min="-100" max="100" step="1" value="${paceToSlider(value)}" data-pace="${id}" aria-label="reply pace">
    <div class="pace-scale muted"><span>${-DC.pace.low}m sooner</span><span>usual</span><span>+${high}</span></div>
  </div>`;
}

function panelSection(title, body) {
  return `<div class="p-sec"><div class="p-title">${title}</div>${body}</div>`;
}

function renderPanel() {
  const panel = $("#dc-panel");
  if (DC.guild === HOME) {
    const d = dcDm(DC.channel);
    $("#dc-panel-head").textContent = d ? `Settings for ${d.group ? "this group chat" : "this dm"}` : "Settings";
    panel.innerHTML = d
      ? `<table class="kv"><tr><td>Mode</td><td>${pick("mode", d.mode, DC_MODES, "how far she can go in this chat")}</td></tr>
          <tr><td>Gifs &amp; pictures</td><td>${pick("media", d.media, DC_MEDIA, "off only works in server channels, so it's moderate in dms")}</td></tr></table>
         ${panelSection("How fast she answers", paceControl(d.id, d.pace, DC.pace.default, "everywhere else"))}`
      : '<span class="muted">open a dm to change its mode, filter and reply pace</span>';
    return;
  }
  const g = dcServer(DC.guild);
  if (!g) { $("#dc-panel-head").textContent = "Settings"; panel.innerHTML = '<span class="muted">pick a server</span>'; return; }
  const c = dcChannel(g, DC.channel);
  $("#dc-panel-head").textContent = "Settings";
  let html = "";
  if (c) {
    html += panelSection(`#${esc(c.name)}`, `
      ${c.kind === "voice" || c.kind === "stage" ? "" : check("hers", c.hers, "she talks here", "her channels: she reads and talks here")}
      ${check("muted", c.muted, "muted", "she doesn't read, talk, react or do anything here")}
      <div class="p-label">How fast she answers here</div>${paceControl(c.id, c.pace, g.pace ?? DC.pace.default, g.pace == null ? "everywhere else" : "the server")}`);
  }
  html += panelSection(esc(g.name), `
    <table class="kv">
      <tr><td>Mode</td><td>${pick("g-mode", g.mode, DC_MODES, "how far she can go here")}</td></tr>
      <tr><td>Gifs &amp; pictures</td><td>${pick("g-media", g.media, DC_MEDIA, "strict: gifs up to pg, safe search strict. moderate: pg-13. off: no filter, nsfw included, where ADULT_CONTENT allows it and nobody in the chat is a minor")}</td></tr>
    </table>
    ${check("g-voice", !g.voice_excluded, "joins vc by herself")}
    ${check("g-sleep", !g.sleep_excluded, "sleeps there")}
    ${check("g-instant", g.no_delay, "no delays", "no reading or typing delays, no typing indicator, no slowing down in busy chats, no routine")}
    <div class="p-label">Her nickname here</div>
    <form class="pin-form p-nick" autocomplete="off"><input id="dc-nick" maxlength="32" value="${esc(g.nick || "")}" placeholder="no nickname" style="flex:1;width:auto"><button>set</button></form>
    <div class="actions inline"><button type="button" class="ghost mini" data-act="nick-auto" title="her model thinks one up">let her pick</button><button type="button" class="ghost mini" data-act="nick-clear">clear</button></div>
    <div class="p-label">How fast she answers in this server</div>${g.no_delay ? '<div class="small-text muted">no delays is on, so the pace is ignored here</div>' : ""}${paceControl(g.id, g.pace, DC.pace.default, "everywhere else")}
    <div class="actions inline">
      <button type="button" class="ghost" data-act="notes">notes</button>
      <button type="button" class="ghost" data-act="setup" title="rules, questions and onboarding the server still wants">setup</button>
      <a class="btn ghost" href="#gate/${g.id}" title="verify buttons, captchas and whatever else the server puts in front of new people">get in</a>
      <button type="button" class="danger" data-act="leave">leave</button>
    </div>`);
  panel.innerHTML = html;
}

async function dcCommand(cmd) {
  try { toast(await run(cmd)); } catch (err) { toast(`error: ${err.message}`); }
  await dcLoad();
  dcRender();
  if (DC.guild && DC.guild !== HOME && DC.guild !== "join" && !DC.channel) renderHome();
}

$("#dc-panel").addEventListener("change", e => {
  const el = e.target, act = el.dataset.act;
  if (el.dataset.pace) { dcCommand(`pace ${sliderToPace(Number(el.value))} ${el.dataset.pace}`); return; }
  if (!act) return;
  const gid = DC.guild, cid = DC.channel;
  const cmds = {
    mode: () => `modeset ${el.value} ${cid}`,
    media: () => `mediafilter ${el.value} ${cid}`,
    hers: () => `${el.checked ? "addchannel" : "delchannel"} ${cid}`,
    muted: () => `${el.checked ? "mute" : "unmute"} ${cid}`,
    "g-mode": () => `modeset ${el.value} ${gid}`,
    "g-media": () => `mediafilter ${el.value} ${gid}`,
    "g-voice": () => `${el.checked ? "yesvoice" : "novoice"} ${gid}`,
    "g-sleep": () => `${el.checked ? "sleepinclude" : "sleepexclude"} ${gid}`,
    "g-instant": () => `${el.checked ? "nodelay" : "yesdelay"} ${gid}`,
  };
  if (cmds[act]) dcCommand(cmds[act]());
});

$("#dc-panel").addEventListener("submit", e => {
  if (!e.target.classList.contains("p-nick")) return;
  e.preventDefault();
  const nick = $("#dc-nick").value.trim();
  dcCommand(`nick ${DC.guild} ${nick || "off"}`);
});

$("#dc-panel").addEventListener("input", e => {
  const el = e.target;
  if (!el.dataset.pace) return;
  el.closest(".pace-box").querySelector(".pace-val").textContent = paceWords(sliderToPace(Number(el.value)));
});

$("#dc-panel").addEventListener("click", async e => {
  const reset = e.target.closest("[data-pace-reset]");
  if (reset) { dcCommand(`pace default ${reset.dataset.paceReset}`); return; }
  const btn = e.target.closest("button[data-act]");
  const g = dcServer(DC.guild);
  if (!btn || !g) return;
  if (btn.dataset.act === "notes") { location.hash = `discord/${g.id}`; return; }
  if (btn.dataset.act === "nick-auto") { dcCommand(`nick ${g.id} auto`); return; }
  if (btn.dataset.act === "nick-clear") { dcCommand(`nick ${g.id} off`); return; }
  if (btn.dataset.act === "setup") runSteps(g.id, g.name);
  if (btn.dataset.act === "leave") {
    if (!confirm(`Leave ${g.name}? She'd need a new invite to come back.`)) return;
    try {
      const r = await api(`/api/servers/${g.id}/leave`, {});
      toast(`left ${r.left}${r.channels_dropped ? `, and took ${r.channels_dropped} of its channels off her list` : ""}`);
      location.hash = "discord";
    } catch (err) { toast(err.message); }
    loadServers();
  }
});

function showBody(which) {
  $("#dc-home").classList.toggle("hidden", which !== "home");
  $("#dc-join").classList.toggle("hidden", which !== "join");
  $("#dc-log").classList.toggle("hidden", which !== "log");
  if (which !== "log") {
    $("#dc-compose").classList.add("hidden");
    DC.reply = null;
    dcShowReply();
  }
}

async function renderHome() {
  const g = dcServer(DC.guild);
  if (!g) return;
  showBody("home");
  const hers = g.channels.filter(c => c.hers);
  $("#dc-home").innerHTML = `
    <table class="kv">
      <tr><td>Members</td><td>${g.members ?? "–"}</td></tr>
      <tr><td>Mode</td><td><span class="badge ${esc(g.mode)}">${esc(g.mode)}</span></td></tr>
      <tr><td>Gifs &amp; pictures</td><td>${esc(g.media)}</td></tr>
      <tr><td>Reply pace</td><td>${g.no_delay ? "no delays" : esc(paceWords(g.pace ?? DC.pace.default))}</td></tr>
      <tr><td>Joins vc by herself</td><td>${g.voice_excluded ? "no, only when asked" : "yes"}</td></tr>
      <tr><td>Sleeps there</td><td>${g.sleep_excluded ? "no" : "yes"}</td></tr>
      <tr><td>Her nickname</td><td>${g.nick ? esc(g.nick) : '<span class="muted">none</span>'}</td></tr>
      ${g.away ? `<tr><td>Right now</td><td>${esc(g.away)}</td></tr>` : ""}
      <tr><td>Her channels</td><td>${hers.map(c => `<a href="#discord/${g.id}/${c.id}">#${esc(c.name)}</a>`).join(", ") || '<span class="muted">none, open a channel and tick "she talks here"</span>'}</td></tr>
    </table>
    <div class="mem-sec"><div class="mem-title">What she knows about it <button class="ghost mini" id="dc-notes-refresh">refresh</button></div><div class="md" id="dc-notes"><span class="muted">loading…</span></div></div>`;
  const notes = DC.notes[g.id];
  if (notes) { $("#dc-notes").innerHTML = md(notes); return; }
  try {
    DC.notes[g.id] = await run(`mem ${g.id}`);
    if (DC.guild === g.id && !DC.channel) $("#dc-notes").innerHTML = md(DC.notes[g.id]);
  } catch (err) { $("#dc-notes").textContent = err.message; }
}

$("#dc-home").addEventListener("click", e => {
  if (e.target.id !== "dc-notes-refresh" || !DC.guild) return;
  delete DC.notes[DC.guild];
  renderHome();
});

function dcMessageHtml(m) {
  const files = m.attachments.map(a => /\.(png|jpe?g|gif|webp|avif)(\?|$)/i.test(a.name)
    ? `<a href="${esc(a.url)}" target="_blank" rel="noopener"><img class="dm-img" src="${esc(a.url)}" alt=""></a>`
    : /\.(mp4|webm|mov)(\?|$)/i.test(a.name)
      ? `<video class="dm-img" src="${esc(a.url)}" controls preload="metadata"></video>`
      : `<a href="${esc(a.url)}" target="_blank" rel="noopener">📎 ${esc(a.name)}</a>`).join("");
  const embeds = (m.embeds || []).filter(e => e.title || e.text || e.image).map(e => `<div class="br-embed">${e.title ? `<b>${esc(e.title)}</b>` : ""}${e.text ? `<div>${esc(e.text)}</div>` : ""}${e.image ? `<img class="dm-img" src="${esc(e.image)}" alt="">` : ""}</div>`).join("");
  const quote = m.replied ? `<div class="br-quote">↪ <b>${esc(m.replied.who)}</b> ${esc(m.replied.text)}</div>` : "";
  const reacts = (m.reactions || []).length ? `<div class="br-reacts">${m.reactions.map(r => `<span class="br-react${r.me ? " me" : ""}">${esc(r.emoji)} ${r.count}</span>`).join("")}</div>` : "";
  const stickers = m.stickers.length ? ` <span class="muted">[sticker: ${esc(m.stickers.join(", "))}]</span>` : "";
  const when = new Date(m.t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const who = m.mine ? "her" : m.author.display;
  return `<div class="dm-msg br-msg${m.mine ? " mine" : ""}${m.system ? " system" : ""}" data-id="${m.id}" data-who="${esc(who)}">${quote}<div class="dm-who">${esc(who)} <span class="muted">${when}${m.edited ? " · edited" : ""}</span> <button class="ghost mini br-reply-btn" title="reply to this as her">reply</button></div><div class="dm-text">${esc(m.shown || m.text)}${stickers}</div>${files}${embeds}${reacts}</div>`;
}

function renderLog(scroll = true) {
  const log = $("#dc-log");
  let lastDay = "";
  log.innerHTML = DC.messages.map(m => {
    const d = new Date(m.t * 1000).toLocaleDateString();
    const sep = d !== lastDay ? `<div class="dm-day">${d}</div>` : "";
    lastDay = d;
    return sep + dcMessageHtml(m);
  }).join("") || '<span class="muted">no messages yet</span>';
  if (DC.messages.length >= 50) log.insertAdjacentHTML("afterbegin", '<button class="ghost mini" id="dc-older">load older</button>');
  if (scroll) log.scrollTop = log.scrollHeight;
}

function dcShowReply() {
  $("#dc-replying").classList.toggle("hidden", !DC.reply);
  if (DC.reply) $("#dc-replying-to").textContent = DC.reply.who;
}

async function openLog(cid, canSend) {
  showBody("log");
  $("#dc-log").innerHTML = '<span class="muted">loading…</span>';
  try { DC.messages = (await api(`/api/browse/${cid}`)).messages; }
  catch (err) { $("#dc-log").innerHTML = `<span class="error">${esc(err.message)}</span>`; return; }
  if (DC.channel !== cid) return;
  $("#dc-compose").classList.toggle("hidden", !canSend);
  renderLog();
  DC.timer = setTimeout(refreshLog, 10000);
}

async function refreshLog() {
  if (current !== "discord" || !DC.channel) return;
  try {
    const fresh = (await api(`/api/browse/${DC.channel}`)).messages;
    const newest = DC.messages.length ? DC.messages[DC.messages.length - 1].id : null;
    const log = $("#dc-log");
    const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
    if (fresh.length && fresh[fresh.length - 1].id !== newest) { DC.messages = fresh; renderLog(atBottom); }
  } catch { }
  DC.timer = setTimeout(refreshLog, 10000);
}

$("#dc-log").addEventListener("click", async e => {
  if (e.target.classList.contains("br-reply-btn")) {
    const msg = e.target.closest(".br-msg");
    DC.reply = { id: msg.dataset.id, who: msg.dataset.who };
    dcShowReply();
    $("#dc-text").focus();
    return;
  }
  if (e.target.id !== "dc-older" || !DC.messages.length) return;
  try {
    const older = (await api(`/api/browse/${DC.channel}?before=${DC.messages[0].id}`)).messages;
    DC.messages = older.concat(DC.messages);
    renderLog(false);
  } catch (err) { toast(err.message); }
});

$("#dc-cancel-reply").addEventListener("click", () => { DC.reply = null; dcShowReply(); });

$("#dc-compose").addEventListener("submit", async e => {
  e.preventDefault();
  const text = $("#dc-text").value.trim();
  if (!text || !DC.channel) return;
  try {
    await api("/api/browse/send", { channel: DC.channel, text, reply_to: DC.reply ? DC.reply.id : null });
    $("#dc-text").value = "";
    DC.reply = null;
    dcShowReply();
    DC.messages = (await api(`/api/browse/${DC.channel}`)).messages;
    renderLog();
  } catch (err) { toast(`not sent: ${err.message}`); }
});
$("#dc-text").addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#dc-compose").requestSubmit(); }
});

$("#dc-new-dm").addEventListener("submit", e => {
  e.preventDefault();
  const id = $("#dc-new-id").value.trim();
  if (/^\d{15,25}$/.test(id)) location.hash = `discord/${HOME}/user/${id}`;
  else toast("that's not a discord user id");
});

async function openDmWith(uid) {
  showBody("log");
  $("#dc-log").innerHTML = '<span class="muted">opening…</span>';
  let r;
  try { r = await api(`/api/dms/user/${uid}`); }
  catch (err) { $("#dc-log").innerHTML = `<span class="error">${esc(err.message)}</span>`; return; }
  history.replaceState(null, "", `#discord/${HOME}/${r.channel}`);
  if (!dcDm(r.channel)) await dcLoad();
  DC.channel = r.channel;
  DC.messages = r.messages;
  dcRender();
  $("#dc-compose").classList.remove("hidden");
  renderLog();
  DC.timer = setTimeout(refreshLog, 10000);
}

function blank(text) {
  showBody("home");
  $("#dc-home").innerHTML = `<span class="muted">${text}</span>`;
}

pages.discord = async arg => {
  clearTimeout(DC.timer);
  const parts = String(arg || "").split("/").filter(Boolean);
  if (!DC.loaded) await dcLoad(); else dcLoad().then(() => { if (current === "discord") { renderList(); renderPanel(); } });
  DC.guild = parts[0] || null;
  DC.channel = null;
  DC.reply = null;
  dcShowReply();
  if (DC.guild === "join") { dcRender(); showBody("join"); $("#join-url").focus(); return; }
  if (DC.guild === HOME && parts[1] === "user" && parts[2]) { dcRender(); await openDmWith(parts[2]); return; }
  DC.channel = parts[1] || null;
  dcRender();
  if (!DC.guild) { blank("Her servers, channels and dms, as they are on discord. Pick one on the left to read it, write as her, or change how she acts there."); return; }
  if (DC.guild === HOME) {
    if (DC.channel) await openLog(DC.channel, true);
    else blank("Her dms, as they are on discord. Read them and write as her: what you send goes out right away, from her account.");
    return;
  }
  const g = dcServer(DC.guild), c = dcChannel(g, DC.channel);
  if (!g) { blank("she isn't in that server (anymore)"); return; }
  if (c) await openLog(c.id, c.can_send);
  else { DC.channel = null; await renderHome(); }
};
