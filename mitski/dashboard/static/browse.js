let brTree = [], brGuild = null, brChannel = null, brMessages = [], brTimer = null, brReply = null;

async function loadBrowse() {
  try { brTree = (await api("/api/browse")).servers; }
  catch (err) { $("#br-list").innerHTML = `<span class="error">${esc(err.message)}</span>`; return; }
  renderBrowseList();
}

function brChannelInfo(cid) {
  for (const g of brTree) {
    const c = g.channels.find(x => x.id === cid);
    if (c) return { g, c };
  }
  return null;
}

function brChannelsHtml(g, q) {
  let cat = null, out = "";
  for (const c of g.channels) {
    if (q && !c.name.toLowerCase().includes(q)) continue;
    if (c.kind !== "thread" && c.category !== cat) {
      cat = c.category;
      if (cat) out += `<div class="br-cat">${esc(cat)}</div>`;
    }
    const icon = c.kind === "thread" ? "↳" : c.kind === "voice" || c.kind === "stage" ? "🔊" : c.kind === "forum" ? "💬" : "#";
    const cls = `br-chan${c.id === brChannel ? " on" : ""}${c.can_read ? "" : " locked"}${c.kind === "thread" ? " thread" : ""}`;
    const tags = (c.hers ? ' <span class="badge info">hers</span>' : "")
      + (c.nsfw ? ' <span class="badge bad">18+</span>' : "")
      + (c.can_read && !c.can_send ? ' <span class="muted">read only</span>' : "");
    out += c.can_read
      ? `<a class="${cls}" href="#browse/${g.id}/${c.id}" title="${esc(c.topic)}">${icon} ${esc(c.name)}${tags}</a>`
      : `<span class="${cls}" title="she can't read this one">${icon} ${esc(c.name)}</span>`;
  }
  return out || '<span class="muted br-chan">no channels</span>';
}

function renderBrowseList() {
  const q = $("#br-q").value.trim().toLowerCase();
  $("#br-list").innerHTML = brTree.map(g => {
    const open = g.id === brGuild;
    const hit = !q || g.name.toLowerCase().includes(q) || g.channels.some(c => c.name.toLowerCase().includes(q));
    if (!hit) return "";
    const icon = g.icon ? `<img class="br-icon" src="${esc(g.icon)}" alt="">` : "";
    const head = `<a class="mem-item${open ? " on" : ""}" href="#browse/${open ? "" : g.id}">${icon}${esc(g.name)} <span class="badge ${g.mode}">${g.mode}</span></a>`;
    return head + (open || q ? brChannelsHtml(g, open ? "" : q) : "");
  }).join("") || '<span class="muted">no servers</span>';
}
$("#br-q").addEventListener("input", renderBrowseList);

function brMessageHtml(m) {
  const files = m.attachments.map(a => /\.(png|jpe?g|gif|webp)(\?|$)/i.test(a.name)
    ? `<a href="${esc(a.url)}" target="_blank" rel="noopener"><img class="dm-img" src="${esc(a.url)}" alt=""></a>`
    : `<a href="${esc(a.url)}" target="_blank" rel="noopener">📎 ${esc(a.name)}</a>`).join("");
  const embeds = (m.embeds || []).filter(e => e.title || e.text || e.image).map(e => `<div class="br-embed">${e.title ? `<b>${esc(e.title)}</b>` : ""}${e.text ? `<div>${esc(e.text)}</div>` : ""}${e.image ? `<img class="dm-img" src="${esc(e.image)}" alt="">` : ""}</div>`).join("");
  const quote = m.replied ? `<div class="br-quote">↪ <b>${esc(m.replied.who)}</b> ${esc(m.replied.text)}</div>` : "";
  const reacts = (m.reactions || []).length ? `<div class="br-reacts">${m.reactions.map(r => `<span class="br-react${r.me ? " me" : ""}">${esc(r.emoji)} ${r.count}</span>`).join("")}</div>` : "";
  const stickers = m.stickers.length ? ` <span class="muted">[sticker: ${esc(m.stickers.join(", "))}]</span>` : "";
  const when = new Date(m.t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const who = m.mine ? "her" : m.author.display;
  return `<div class="dm-msg br-msg${m.mine ? " mine" : ""}${m.system ? " system" : ""}" data-id="${m.id}" data-who="${esc(who)}">${quote}<div class="dm-who">${esc(who)} <span class="muted">${when}${m.edited ? " · edited" : ""}</span> <button class="ghost mini br-reply-btn" title="reply to this as her">reply</button></div><div class="dm-text">${esc(m.shown || m.text)}${stickers}</div>${files}${embeds}${reacts}</div>`;
}

function renderBrowse(scroll = true) {
  const log = $("#br-log");
  let lastDay = "";
  log.innerHTML = brMessages.map(m => {
    const d = new Date(m.t * 1000).toLocaleDateString();
    const sep = d !== lastDay ? `<div class="dm-day">${d}</div>` : "";
    lastDay = d;
    return sep + brMessageHtml(m);
  }).join("") || '<span class="muted">no messages yet</span>';
  if (brMessages.length >= 50) log.insertAdjacentHTML("afterbegin", '<button class="ghost mini" id="br-older">load older</button>');
  if (scroll) log.scrollTop = log.scrollHeight;
}

function brShowReply() {
  $("#br-replying").classList.toggle("hidden", !brReply);
  if (brReply) $("#br-replying-to").textContent = brReply.who;
}

async function openBrowseChannel(cid) {
  clearTimeout(brTimer);
  brChannel = cid || null;
  brReply = null;
  brShowReply();
  renderBrowseList();
  const found = cid ? brChannelInfo(cid) : null;
  if (!found) {
    $("#br-head").textContent = brGuild ? "Pick a channel" : "Pick a server";
    $("#br-log").innerHTML = '<span class="muted">Her servers and channels, as they are on discord. You can read any channel she can see and write as her where she can talk: what you send goes out right away, from her account.</span>';
    $("#br-compose").classList.add("hidden");
    return;
  }
  const { g, c } = found;
  $("#br-head").innerHTML = `<b>${esc(g.name)}</b> › ${c.kind === "thread" ? "↳" : "#"}${esc(c.name)}${c.topic ? ` <span class="muted">${esc(c.topic)}</span>` : ""}`;
  $("#br-log").innerHTML = '<span class="muted">loading…</span>';
  try { brMessages = (await api(`/api/browse/${cid}`)).messages; }
  catch (err) { $("#br-log").innerHTML = `<span class="error">${esc(err.message)}</span>`; return; }
  $("#br-compose").classList.toggle("hidden", !c.can_send);
  renderBrowse();
  brTimer = setTimeout(refreshBrowse, 10000);
}

async function refreshBrowse() {
  if (current !== "browse" || !brChannel) return;
  try {
    const fresh = (await api(`/api/browse/${brChannel}`)).messages;
    const newest = brMessages.length ? brMessages[brMessages.length - 1].id : null;
    const log = $("#br-log");
    const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
    if (fresh.length && fresh[fresh.length - 1].id !== newest) { brMessages = fresh; renderBrowse(atBottom); }
  } catch { }
  brTimer = setTimeout(refreshBrowse, 10000);
}

$("#br-log").addEventListener("click", async e => {
  if (e.target.classList.contains("br-reply-btn")) {
    const msg = e.target.closest(".br-msg");
    brReply = { id: msg.dataset.id, who: msg.dataset.who };
    brShowReply();
    $("#br-text").focus();
    return;
  }
  if (e.target.id !== "br-older" || !brMessages.length) return;
  try {
    const older = (await api(`/api/browse/${brChannel}?before=${brMessages[0].id}`)).messages;
    brMessages = older.concat(brMessages);
    renderBrowse(false);
  } catch (err) { toast(err.message); }
});

$("#br-cancel-reply").addEventListener("click", () => { brReply = null; brShowReply(); });

$("#br-compose").addEventListener("submit", async e => {
  e.preventDefault();
  const text = $("#br-text").value.trim();
  if (!text || !brChannel) return;
  try {
    await api("/api/browse/send", { channel: brChannel, text, reply_to: brReply ? brReply.id : null });
    $("#br-text").value = "";
    brReply = null;
    brShowReply();
    brMessages = (await api(`/api/browse/${brChannel}`)).messages;
    renderBrowse();
  } catch (err) { toast(`not sent: ${err.message}`); }
});
$("#br-text").addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#br-compose").requestSubmit(); }
});

pages.browse = async arg => {
  const [gid, cid] = String(arg || "").split("/");
  brGuild = gid || null;
  if (!brTree.length) await loadBrowse();
  else loadBrowse();
  await openBrowseChannel(cid);
};
