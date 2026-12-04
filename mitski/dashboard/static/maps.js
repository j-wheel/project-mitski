"use strict";

const MAP = {
  mode: "her", data: {}, nodes: [], edges: [], byId: {}, adj: new Map(), links: new Map(), pos: {},
  zoom: 1, panX: 0, panY: 0, views: {}, alpha: 1, drag: null, hover: null, pick: null, near: null, path: null,
  running: false, find: "", t: 0, lastClick: 0,
};
const GROUP_COLORS = ["#00a65a", "#3c8dbc", "#f39c12", "#605ca8", "#d81b60", "#39cccc", "#ff851b", "#00c0ef", "#e74c3c", "#8e44ad", "#16a085", "#c0a020"];
const HER_COLOR = "#3c8dbc";
const RELATION_STYLE = {
  partner: { color: "#e84393", width: 3.2, label: "partners" },
  "best friend": { color: "#00a65a", width: 3, label: "best friends" },
  family: { color: "#f39c12", width: 2.8, label: "family" },
  friend: { color: "#3cb371", width: 2.2, label: "friends" },
  crush: { color: "#ff7eb6", width: 1.8, dash: [6, 4], label: "a crush" },
  "school/work": { color: "#3c8dbc", width: 1.8, label: "school or work" },
  ex: { color: "#9a9a9a", width: 1.4, dash: [2, 5], label: "exes" },
  beef: { color: "#dd4b39", width: 1.8, dash: [8, 5], label: "beef" },
  knows: { color: "#8e8ab8", width: 1.2, dash: [4, 4], label: "know each other" },
  talks: { color: "#8c8c8c", width: 1.2, label: "talk to each other" },
  her: { color: HER_COLOR, width: 1.2, dash: [3, 4], label: "her discord friend" },
};
const INTEREST_COLORS = { games: "#605ca8", music: "#d81b60", media: "#f39c12", likes: "#00a65a" };
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const project = (lat, lon) => ({ x: lon * 5.2, y: -lat * 6 });

function likeColor(n, alpha = 1) {
  if (n.blocked) return `rgba(80,80,80,${alpha})`;
  const v = clamp(n.like || 0, -100, 100) / 100;
  const [r, g, b] = v >= 0 ? [150 - 150 * v, 150 + 16 * v, 150 - 60 * v] : [150 + 71 * -v, 150 - 75 * -v, 150 - 93 * -v];
  return `rgba(${r | 0},${g | 0},${b | 0},${alpha})`;
}

function hueOf(text) {
  let h = 0;
  for (const c of String(text)) h = (h * 31 + c.charCodeAt(0)) % 360;
  return `hsl(${h},55%,52%)`;
}

function personNode(p, extra = {}) {
  return { id: String(p.id), name: p.name, kind: "person", r: clamp(3 + Math.sqrt(p.talks || 0) * 0.9, 5, 20), color: likeColor(p), data: p, ...extra };
}

function swatch(color, text, dash) {
  return `<span class="m-key"><i style="background:${dash ? "transparent" : color};border-top:${dash ? `2px dashed ${color}` : "0"}"></i>${esc(text)}</span>`;
}

const MODES = {
  her: {
    url: "/api/graph",
    depth: 1,
    legend: () => "closer and greener = she likes them more · red = can't stand them · bigger = talked more",
    build(d) {
      const min = Number($("#g-min").value) || 0;
      const show = { her: $("#g-her").checked, mentions: $("#g-mentions").checked, talks: $("#g-talks").checked };
      const nodes = d.nodes.filter(n => n.her || n.talks >= min).map(n => n.her
        ? { id: "her", name: n.name, kind: "her", r: 18, color: HER_COLOR, fixed: { x: 0, y: 0 }, label: true, data: n }
        : personNode(n, { ring: n.hurt >= 50 ? "#dd4b39" : null }));
      const ids = new Set(nodes.map(n => n.id));
      const edges = d.edges.filter(e => show[e.kind] && ids.has(String(e.a)) && ids.has(String(e.b))).map(e => {
        const other = d.nodes.find(n => String(n.id) === String(e.b)) || {};
        return e.kind === "her"
          ? { a: "her", b: String(e.b), kind: "her", color: likeColor(other, 0.35), width: 1, len: 70 + (100 - clamp(other.like || 0, -100, 100)) * 1.3, k: 0.02 }
          : { a: String(e.a), b: String(e.b), kind: e.kind, color: e.kind === "mentions" ? "rgba(96,92,168,.75)" : "rgba(140,140,140,.6)", dash: e.kind === "mentions" ? [4, 4] : null, curve: true, width: Math.min(5, 0.8 + Math.log2(1 + e.w)), len: 90, k: Math.min(0.03, 0.006 * Math.log2(1 + e.w)) };
      });
      return { nodes, edges, count: `${nodes.length - 1} people · ${edges.length} links` };
    },
    tip: n => n.kind === "her" ? "" : `<b>${esc(n.name)}</b>${n.data.blocked ? " (blocked)" : ""}<br>like ${n.data.like} · trust ${n.data.trust}${n.data.hurt ? ` · hurt ${n.data.hurt}` : ""}<br>talked ${n.data.talks}× · ${n.data.facts} facts · ${ago(n.data.last_seen)}`,
  },

  social: {
    url: "/api/graph/social",
    depth: 2,
    hulls: () => $("#s-groups").checked,
    legend: () => Object.entries(RELATION_STYLE).filter(([k]) => k !== "her" || $("#s-her").checked)
      .map(([, s]) => swatch(s.color, s.label, s.dash)).join("") + '<span class="m-key"><b class="m-star">★</b>her discord friend</span>',
    build(d) {
      const talks = $("#s-talks").checked, min = Number($("#s-min").value) || 0, groups = $("#s-groups").checked, her = $("#s-her").checked;
      const edges = d.edges.filter(e => e.kind !== "talks" || (talks && (e.talks || 0) >= min)).map(e => {
        const s = RELATION_STYLE[e.kind] || RELATION_STYLE.knows;
        return { a: String(e.a), b: String(e.b), kind: e.kind, data: e, color: s.color, dash: s.dash, curve: true, width: s.width, len: 55 + 70 / e.w, k: 0.006 * e.w };
      });
      const linked = new Set(edges.flatMap(e => [e.a, e.b]));
      const nodes = d.nodes.filter(p => linked.has(String(p.id)) || (her && p.her_friend)).map(p => personNode(p, {
        color: groups && p.group != null ? GROUP_COLORS[p.group % GROUP_COLORS.length] : likeColor(p),
        star: p.her_friend,
        group: groups ? p.group : null,
      }));
      if (her) {
        nodes.push({ id: "her", name: "her", kind: "her", r: 16, color: HER_COLOR, label: true, data: {} });
        for (const p of d.nodes.filter(p => p.her_friend)) edges.push({ a: "her", b: String(p.id), kind: "her", color: "rgba(60,141,188,.45)", dash: [3, 4], width: 1, len: 120, k: 0.008 });
      }
      const shown = nodes.filter(n => n.kind === "person").length, alone = d.nodes.length - shown;
      const links = edges.filter(e => e.kind !== "her").length;
      return { nodes, edges, count: `${shown} people · ${links} links · ${d.groups} friend groups${alone ? ` · ${alone} with no known links` : ""}` };
    },
    tip(n) {
      if (n.kind === "her") return "<b>her</b><br>linked to her discord friends";
      const mine = MAP.edges.filter(e => e.a === n || e.b === n);
      const kinds = {};
      for (const e of mine) kinds[e.kind] = (kinds[e.kind] || 0) + 1;
      const parts = Object.entries(kinds).map(([k, c]) => `${c} ${(RELATION_STYLE[k] || {}).label || k}`);
      return `<b>${esc(n.name)}</b>${n.data.her_friend ? " ★" : ""}<br>${parts.join(" · ") || "no links"}${n.group != null ? `<br>friend group ${n.group + 1}` : ""}<br><span class="muted">click to see their circle</span>`;
    },
    info(n, deg, parent) {
      const first = [], second = [];
      for (const [m, d] of deg) {
        if (d === 1) first.push(`<li>${esc(m.name)} <span class="muted">${esc(relationLabel(n, m))}</span></li>`);
        if (d === 2) second.push(`<li>${esc(m.name)} <span class="muted">through ${esc(parent.get(m).name)}</span></li>`);
      }
      return `<b>${esc(n.name)}'s circle</b>
        <div class="m-sec">${first.length} they're linked to</div><ul>${first.join("") || "<li class='muted'>nobody</li>"}</ul>
        <div class="m-sec">${second.length} friends of friends</div><ul>${second.slice(0, 30).join("") || "<li class='muted'>nobody</li>"}</ul>`;
    },
  },

  countries: {
    url: "/api/graph/countries",
    depth: 2,
    grid: () => $("#c-grid").checked,
    legend: () => "people sit around the country they live in, from what they've told her · countries are roughly where they are on the globe" + ($("#c-from").checked ? " · " + swatch("#bbb", "where they're originally from", true) : ""),
    build(d) {
      const unknown = $("#c-unknown").checked, origins = $("#c-from").checked;
      const hub = c => ({ id: `c:${c.id}`, name: c.name, kind: "country", text: c.id.toUpperCase(), flag: c.flag, r: 13 + 6 * Math.sqrt(c.people), color: hueOf(c.id), label: true, charge: 3, anchor: { ...project(c.lat, c.lon), k: 0.03 }, data: c });
      const nodes = d.countries.filter(c => c.people > 0 || origins || c.id === d.her.country).map(hub);
      if (unknown && d.unknown) nodes.push({ id: "c:?", name: "unknown", kind: "country", text: "?", r: 13 + 6 * Math.sqrt(d.unknown), color: "#888", label: true, charge: 3, anchor: { ...project(-62, 20), k: 0.03 }, data: { name: "unknown", people: d.unknown } });
      const hubs = Object.fromEntries(nodes.map(n => [n.id, n]));
      const edges = [];
      for (const p of d.people) {
        const home = p.country ? hubs[`c:${p.country}`] : unknown ? hubs["c:?"] : null;
        if (!home) continue;
        const node = personNode(p, { r: clamp(3 + Math.sqrt(p.talks || 0) * 0.7, 4, 14), color: likeColor(p) });
        const a = home.anchor;
        MAP.pos.countries ||= {};
        if (!MAP.pos.countries[node.id]) MAP.pos.countries[node.id] = { x: a.x + (Math.random() - 0.5) * 40, y: a.y + (Math.random() - 0.5) * 40, vx: 0, vy: 0 };
        nodes.push(node);
        edges.push({ a: node.id, b: home.id, kind: "lives", color: home.color, alpha: 0.45, width: 1, len: home.r + 24, k: 0.05 });
        if (origins && p.origin && hubs[`c:${p.origin}`]) edges.push({ a: node.id, b: `c:${p.origin}`, kind: "from", color: "rgba(190,190,190,.8)", dash: [3, 5], width: 1, curve: true, len: 260, k: 0.0015 });
      }
      if (d.her.country && hubs[`c:${d.her.country}`]) {
        nodes.push({ id: "her", name: d.her.name, kind: "her", r: 12, color: HER_COLOR, label: true, data: {} });
        edges.push({ a: "her", b: `c:${d.her.country}`, kind: "lives", color: HER_COLOR, width: 1.5, len: hubs[`c:${d.her.country}`].r + 22, k: 0.05 });
      }
      const placed = d.people.length - d.unknown;
      return { nodes, edges, count: `${placed} people in ${d.countries.filter(c => c.people > 0).length} countries · ${d.unknown} unknown` };
    },
    tip(n) {
      if (n.kind === "country") {
        const who = MAP.edges.filter(e => e.b === n && e.kind === "lives").map(e => e.a.name);
        return `<b>${esc(n.flag || "")} ${esc(n.name)}</b><br>${who.length} here${who.length ? `: ${esc(who.slice(0, 10).join(", "))}${who.length > 10 ? "…" : ""}` : ""}`;
      }
      if (n.kind === "her") return `<b>${esc(n.name)}</b><br>her own country`;
      const p = n.data, lives = MAP.byId[`c:${p.country}`], from = MAP.byId[`c:${p.origin}`];
      return `<b>${esc(n.name)}</b><br>${lives ? `lives in ${esc(p.place || lives.name)}` : "somewhere unknown"}${from ? `<br>from ${esc(p.home || from.name)}` : ""}`;
    },
  },

  interests: {
    url: "/api/graph/interests",
    depth: 2,
    legend: () => Object.entries(INTEREST_COLORS).map(([k, c]) => swatch(c, k)).join("") + ($("#i-similar").checked ? swatch("#e0b030", "alike (thicker = more in common)") : ""),
    build(d) {
      const cats = new Set(Object.keys(INTEREST_COLORS).filter(c => $(`#i-${c}`).checked));
      const min = Math.max(1, Number($("#i-min").value) || 1), similar = $("#i-similar").checked;
      const things = d.interests.filter(i => cats.has(i.cat) && i.people >= min).map(i => ({
        id: i.id, name: i.name, kind: "interest", shape: "hex", r: 6 + 4 * Math.sqrt(i.people), color: INTEREST_COLORS[i.cat], label: i.people >= 3, charge: 1.4, data: i,
      }));
      const kept = new Set(things.map(i => i.id));
      const edges = d.links.filter(l => kept.has(l.i)).map(l => ({ a: String(l.p), b: l.i, kind: "likes", color: INTEREST_COLORS[d.interests.find(i => i.id === l.i)?.cat] || "#999", alpha: 0.35, width: 1, len: 70, k: 0.02 }));
      if (similar) for (const s of d.similar) edges.push({ a: String(s.a), b: String(s.b), kind: "alike", data: s, color: "#e0b030", alpha: 0.85, width: 1 + s.score * 6, curve: true, len: 150 - s.score * 90, k: 0.004 + s.score * 0.02 });
      const linked = new Set(edges.flatMap(e => [e.a, e.b]));
      const people = d.people.filter(p => linked.has(String(p.id))).map(p => personNode(p));
      return { nodes: [...people, ...things], edges, count: `${people.length} people · ${things.length} interests shared by ${min}+ · ${d.similar.length} alike pairs` };
    },
    tip(n) {
      if (n.kind === "interest") {
        const who = MAP.edges.filter(e => e.b === n).map(e => e.a.name);
        return `<b>${esc(n.name)}</b> <span class="muted">${esc(n.data.cat)}</span><br>${who.length} into it: ${esc(who.slice(0, 10).join(", "))}${who.length > 10 ? "…" : ""}`;
      }
      const mine = MAP.edges.filter(e => e.a === n && e.kind === "likes").map(e => e.b.name);
      return `<b>${esc(n.name)}</b><br>${esc(mine.slice(0, 8).join(", ") || "nothing shared here")}${mine.length > 8 ? "…" : ""}<br><span class="muted">click to see who's alike</span>`;
    },
    info(n) {
      if (n.kind === "interest") {
        const who = MAP.edges.filter(e => e.b === n).map(e => `<li>${esc(e.a.name)}</li>`);
        return `<b>${esc(n.name)}</b> <span class="muted">${esc(n.data.cat)}</span><div class="m-sec">${who.length} into it</div><ul>${who.join("")}</ul>`;
      }
      const theirs = MAP.edges.filter(e => e.a === n && e.kind === "likes").map(e => e.b.name);
      const alike = (MAP.data.interests?.similar || []).filter(s => String(s.a) === n.id || String(s.b) === n.id)
        .sort((x, y) => y.score - x.score).map(s => {
          const other = MAP.byId[String(s.a) === n.id ? String(s.b) : String(s.a)];
          return other ? `<li>${esc(other.name)} <span class="muted">${Math.round(s.score * 100)}% · ${esc(s.shared.join(", "))}</span></li>` : "";
        });
      return `<b>${esc(n.name)}</b><div class="m-sec">into</div><div class="m-tags">${theirs.map(t => `<span class="chip">${esc(t)}</span>`).join("") || "<span class='muted'>nothing shared on the map</span>"}</div>
        <div class="m-sec">most alike</div><ul>${alike.join("") || "<li class='muted'>nobody yet</li>"}</ul>`;
    },
  },
};

function relationLabel(a, b) {
  const e = MAP.links.get(`${a.id}|${b.id}`);
  return e ? (RELATION_STYLE[e.kind] || {}).label || e.kind : "";
}

async function setMode(mode) {
  if (!MODES[mode]) mode = "her";
  if (MAP.mode !== mode) {
    MAP.views[MAP.mode] = { zoom: MAP.zoom, panX: MAP.panX, panY: MAP.panY };
    Object.assign(MAP, MAP.views[mode] || { zoom: mode === "countries" ? 0.6 : 1, panX: 0, panY: 0 });
  }
  MAP.mode = mode;
  MAP.pick = MAP.path = MAP.hover = MAP.near = null;
  $("#g-tip").classList.add("hidden");
  $$("#map-tabs [data-map]").forEach(b => b.classList.toggle("on", b.dataset.map === mode));
  $$(".map-controls").forEach(c => c.classList.toggle("hidden", c.dataset.for !== mode));
  $("#map-info").classList.add("hidden");
  if (MAP.data[mode]) buildMap();
  try { MAP.data[mode] = await api(MODES[mode].url); } catch { return; }
  if (MAP.mode === mode) buildMap();
}

function buildMap() {
  const mode = MODES[MAP.mode], data = MAP.data[MAP.mode];
  if (!data) return;
  const store = MAP.pos[MAP.mode] ||= {};
  const built = mode.build(data);
  for (const n of built.nodes) {
    const start = n.fixed || (n.anchor ? { x: n.anchor.x + (Math.random() - 0.5) * 30, y: n.anchor.y + (Math.random() - 0.5) * 30 } : { x: (Math.random() - 0.5) * 600, y: (Math.random() - 0.5) * 600 });
    const p = store[n.id] || (store[n.id] = { x: start.x, y: start.y, vx: 0, vy: 0 });
    Object.assign(n, { x: p.x, y: p.y, vx: p.vx, vy: p.vy, store: p });
  }
  MAP.nodes = built.nodes;
  MAP.byId = Object.fromEntries(MAP.nodes.map(n => [n.id, n]));
  MAP.edges = built.edges.filter(e => MAP.byId[e.a] && MAP.byId[e.b]).map(e => ({ ...e, a: MAP.byId[e.a], b: MAP.byId[e.b], bend: ((e.a + e.b).length % 2 ? 1 : -1) * 0.14 }));
  MAP.adj = new Map(MAP.nodes.map(n => [n, []]));
  MAP.links = new Map();
  for (const e of MAP.edges) {
    MAP.adj.get(e.a).push(e.b);
    MAP.adj.get(e.b).push(e.a);
    MAP.links.set(`${e.a.id}|${e.b.id}`, e);
    MAP.links.set(`${e.b.id}|${e.a.id}`, e);
  }
  if (MAP.pick && !MAP.byId[MAP.pick.id]) MAP.pick = null;
  else if (MAP.pick) MAP.pick = MAP.byId[MAP.pick.id];
  focusOn(MAP.pick);
  $("#g-count").textContent = built.count;
  $("#g-legend").innerHTML = `${mode.legend()} · <span class="muted">drag, scroll to zoom, click someone to focus, double-click to open their memory</span>`;
  if (MAP.mode === "social") fillNames();
  MAP.alpha = 1;
  startMap();
}

function fillNames() {
  $("#s-names").innerHTML = MAP.nodes.filter(n => n.kind === "person").map(n => `<option value="${esc(n.name)}">`).join("");
}

function bfs(start, depth) {
  const deg = new Map([[start, 0]]), parent = new Map();
  let frontier = [start];
  for (let d = 1; d <= depth && frontier.length; d++) {
    const next = [];
    for (const n of frontier) {
      for (const m of MAP.adj.get(n) || []) {
        if (deg.has(m) || m.kind === "her" && MAP.mode === "social") continue;
        deg.set(m, d);
        parent.set(m, n);
        next.push(m);
      }
    }
    frontier = next;
  }
  return { deg, parent };
}

function focusOn(n) {
  const info = $("#map-info");
  if (!n) { MAP.near = null; info.classList.add("hidden"); return; }
  const mode = MODES[MAP.mode];
  const { deg, parent } = bfs(n, n.kind === "her" ? 1 : mode.depth);
  MAP.near = deg;
  if (mode.info && n.kind !== "her") {
    info.innerHTML = `<button class="ghost mini m-close" data-m-close>×</button>${mode.info(n, deg, parent)}${n.kind === "person" ? `<div class="actions inline"><a class="btn" href="#memory/${esc(n.id)}">open memory</a></div>` : ""}`;
    info.classList.remove("hidden");
  } else info.classList.add("hidden");
}

function findPath(from, to) {
  const { parent } = bfs(from, 12);
  if (!parent.has(to)) return null;
  const nodes = [to];
  while (nodes[0] !== from) nodes.unshift(parent.get(nodes[0]));
  const edges = new Set();
  for (let i = 0; i < nodes.length - 1; i++) edges.add(MAP.links.get(`${nodes[i].id}|${nodes[i + 1].id}`));
  return { nodes: new Set(nodes), list: nodes, edges };
}

function stepMap() {
  const nodes = MAP.nodes, a = MAP.alpha;
  for (let i = 0; i < nodes.length; i++) {
    const p = nodes[i];
    for (let j = i + 1; j < nodes.length; j++) {
      const q = nodes[j];
      let dx = q.x - p.x, dy = q.y - p.y, d2 = dx * dx + dy * dy || 1;
      if (d2 > 360000) continue;
      const f = (1500 * a * (p.charge || 1) * (q.charge || 1)) / d2, d = Math.sqrt(d2);
      dx /= d; dy /= d;
      p.vx -= dx * f; p.vy -= dy * f; q.vx += dx * f; q.vy += dy * f;
      const overlap = p.r + q.r + 4 - d;
      if (overlap > 0) { p.vx -= dx * overlap * 0.1; p.vy -= dy * overlap * 0.1; q.vx += dx * overlap * 0.1; q.vy += dy * overlap * 0.1; }
    }
  }
  for (const e of MAP.edges) {
    const p = e.a, q = e.b;
    const dx = q.x - p.x, dy = q.y - p.y, d = Math.sqrt(dx * dx + dy * dy) || 1;
    const f = (d - (e.len || 90)) * (e.k || 0.01) * a;
    p.vx += (dx / d) * f; p.vy += (dy / d) * f; q.vx -= (dx / d) * f; q.vy -= (dy / d) * f;
  }
  for (const n of nodes) {
    if (n.fixed) { n.x = n.fixed.x; n.y = n.fixed.y; n.vx = n.vy = 0; }
    else if (!(MAP.drag && MAP.drag.node === n)) {
      if (n.anchor) { n.vx += (n.anchor.x - n.x) * n.anchor.k * a; n.vy += (n.anchor.y - n.y) * n.anchor.k * a; }
      else { n.vx -= n.x * 0.0015 * a; n.vy -= n.y * 0.0015 * a; }
      n.vx *= 0.82; n.vy *= 0.82;
      n.x += n.vx; n.y += n.vy;
    }
    Object.assign(n.store, { x: n.x, y: n.y, vx: n.vx, vy: n.vy });
  }
  MAP.alpha = Math.max(0.02, MAP.alpha * 0.985);
}

function hull(points) {
  const p = points.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lower = [], upper = [];
  for (const q of p) { while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], q) <= 0) lower.pop(); lower.push(q); }
  for (const q of p.reverse()) { while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], q) <= 0) upper.pop(); upper.push(q); }
  upper.pop(); lower.pop();
  return lower.concat(upper);
}

function drawGrid(g, w, h) {
  const z = MAP.zoom;
  if (MODES[MAP.mode].grid && MODES[MAP.mode].grid()) {
    g.strokeStyle = "rgba(60,141,188,.16)";
    g.lineWidth = 1 / z;
    g.font = `${10 / z}px Segoe UI, Arial`;
    g.fillStyle = "rgba(60,141,188,.45)";
    for (let lon = -180; lon <= 180; lon += 30) {
      const a = project(80, lon), b = project(-60, lon);
      g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke();
      g.fillText(`${lon}°`, a.x + 3 / z, a.y + 12 / z);
    }
    for (let lat = -60; lat <= 80; lat += 20) {
      const a = project(lat, -180), b = project(lat, 180);
      g.setLineDash(lat === 0 ? [] : [2 / z, 6 / z]);
      g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke();
      g.fillText(`${lat}°`, a.x + 3 / z, a.y - 3 / z);
    }
    g.setLineDash([]);
    return;
  }
  const step = 40, left = (-w / 2 - MAP.panX) / z, top = (-h / 2 - MAP.panY) / z;
  if (z < 0.45) return;
  g.fillStyle = "rgba(128,128,128,.13)";
  for (let x = Math.floor(left / step) * step; x < left + w / z; x += step) {
    for (let y = Math.floor(top / step) * step; y < top + h / z; y += step) g.fillRect(x - 0.8 / z, y - 0.8 / z, 1.6 / z, 1.6 / z);
  }
}

function lit(n, near) {
  if (MAP.path) return MAP.path.nodes.has(n) ? 1 : 0.12;
  if (!near) return 1;
  const d = near.get(n);
  return d === undefined ? 0.1 : d <= 1 ? 1 : 0.6;
}

function edgeLight(e, near) {
  if (MAP.path) return MAP.path.edges.has(e) ? 1 : 0.05;
  if (!near) return e.alpha ?? 0.85;
  const da = near.get(e.a), db = near.get(e.b);
  if (da === undefined || db === undefined) return 0.04;
  return Math.min(da, db) === 0 ? 1 : 0.45;
}

function drawShape(g, n) {
  g.beginPath();
  if (n.shape === "hex") {
    for (let i = 0; i < 6; i++) {
      const a = Math.PI / 6 + (i * Math.PI) / 3;
      g[i ? "lineTo" : "moveTo"](n.x + n.r * Math.cos(a), n.y + n.r * Math.sin(a));
    }
    g.closePath();
  } else g.arc(n.x, n.y, n.r, 0, Math.PI * 2);
}

function drawMap() {
  const canvas = $("#graph");
  const { g, w, h } = sizedCanvas(canvas, Math.max(460, window.innerHeight - 270));
  const z = MAP.zoom, bg = css("--log-bg") || "#fff", text = css("--text");
  g.clearRect(0, 0, w, h);
  g.save();
  g.translate(w / 2 + MAP.panX, h / 2 + MAP.panY);
  g.scale(z, z);
  drawGrid(g, w, h);
  const near = MAP.near || (MAP.hover ? bfs(MAP.hover, 1).deg : null);

  if (MODES[MAP.mode].hulls && MODES[MAP.mode].hulls()) {
    const groups = {};
    for (const n of MAP.nodes) if (n.group != null) (groups[n.group] ||= []).push(n);
    for (const [gid, members] of Object.entries(groups)) {
      if (members.length < 3) continue;
      const pts = members.flatMap(n => Array.from({ length: 8 }, (_, i) => [n.x + (n.r + 16) * Math.cos(i * Math.PI / 4), n.y + (n.r + 16) * Math.sin(i * Math.PI / 4)]));
      const shape = hull(pts), color = GROUP_COLORS[gid % GROUP_COLORS.length];
      const on = near || MAP.path ? (members.some(n => lit(n, near) === 1) ? 1 : 0.3) : 1;
      g.globalAlpha = 0.1 * on;
      g.fillStyle = color; g.strokeStyle = color;
      g.lineJoin = "round"; g.lineWidth = 22 / z;
      g.beginPath(); shape.forEach(([x, y], i) => g[i ? "lineTo" : "moveTo"](x, y)); g.closePath();
      g.fill(); g.stroke();
      g.globalAlpha = 0.35 * on; g.lineWidth = 1.2 / z; g.stroke();
    }
    g.globalAlpha = 1;
  }

  for (const e of MAP.edges) {
    const light = edgeLight(e, near);
    if (light <= 0.02) continue;
    const onPath = MAP.path && MAP.path.edges.has(e);
    g.globalAlpha = light;
    g.strokeStyle = onPath ? "#f5b400" : e.color;
    g.lineWidth = (onPath ? 4 : e.width || 1) / z;
    g.setLineDash(onPath ? [10 / z, 7 / z] : e.dash ? e.dash.map(v => v / z) : []);
    g.lineDashOffset = onPath ? -MAP.t * 0.8 / z : 0;
    if (onPath) { g.shadowColor = "#f5b400"; g.shadowBlur = 10; }
    g.beginPath();
    g.moveTo(e.a.x, e.a.y);
    if (e.curve) {
      const mx = (e.a.x + e.b.x) / 2, my = (e.a.y + e.b.y) / 2, dx = e.b.x - e.a.x, dy = e.b.y - e.a.y;
      g.quadraticCurveTo(mx - dy * e.bend, my + dx * e.bend, e.b.x, e.b.y);
    } else g.lineTo(e.b.x, e.b.y);
    g.stroke();
    g.shadowBlur = 0;
  }
  g.setLineDash([]);
  g.lineDashOffset = 0;

  const find = MAP.find;
  for (const n of MAP.nodes) {
    const light = lit(n, near), focus = n === MAP.hover || n === MAP.pick, found = find && n.name.toLowerCase().includes(find);
    g.globalAlpha = light;
    if (focus || found) { g.shadowColor = found ? "#f39c12" : n.color; g.shadowBlur = 22; }
    g.fillStyle = n.color;
    drawShape(g, n); g.fill();
    g.shadowBlur = 0;
    const shine = g.createRadialGradient(n.x - n.r * 0.35, n.y - n.r * 0.4, n.r * 0.1, n.x, n.y, n.r * 1.05);
    shine.addColorStop(0, "rgba(255,255,255,.55)");
    shine.addColorStop(0.55, "rgba(255,255,255,.08)");
    shine.addColorStop(1, "rgba(0,0,0,.18)");
    g.fillStyle = shine;
    drawShape(g, n); g.fill();
    g.strokeStyle = n.ring || (found ? "#f39c12" : "rgba(255,255,255,.85)");
    g.lineWidth = (n.ring || found ? 3 : 1.2) / z;
    drawShape(g, n); g.stroke();
    if (n.kind === "her") {
      const pulse = n.r + 5 + 3 * Math.sin(MAP.t / 18);
      g.strokeStyle = "rgba(60,141,188,.45)"; g.lineWidth = 2 / z;
      g.beginPath(); g.arc(n.x, n.y, pulse, 0, Math.PI * 2); g.stroke();
    }
    if (near && near.get(n) === 2 && !MAP.path) {
      g.strokeStyle = "rgba(128,128,128,.6)"; g.setLineDash([3 / z, 3 / z]); g.lineWidth = 1.2 / z;
      g.beginPath(); g.arc(n.x, n.y, n.r + 4, 0, Math.PI * 2); g.stroke(); g.setLineDash([]);
    }
    if (n.star) {
      g.fillStyle = "#f5b400"; g.font = `${Math.max(9, n.r * 0.9) / z}px Segoe UI Symbol, Arial`;
      g.textAlign = "center"; g.fillText("★", n.x + n.r * 0.8, n.y - n.r * 0.6);
    }
    if (n.text) {
      g.fillStyle = "#fff"; g.font = `600 ${Math.max(9, n.r * 0.62)}px Segoe UI, Arial`;
      g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText(n.text, n.x, n.y + 1);
      g.textBaseline = "alphabetic";
    }
    const show = n.label || n.r >= 10 || z > 1.6 || focus || found || (near && near.get(n) <= 1) || (MAP.path && MAP.path.nodes.has(n));
    if (show && light > 0.3) {
      const size = (n.kind === "country" ? 12 : n.kind === "her" ? 13 : 11) / z;
      g.font = `${n.kind === "person" ? "" : "600 "}${size}px Segoe UI, Arial`;
      g.textAlign = "center";
      g.lineWidth = 3 / z; g.strokeStyle = bg; g.lineJoin = "round";
      const y = n.kind === "country" ? n.y + n.r + 13 / z : n.y - n.r - 5 / z;
      g.strokeText(n.name, n.x, y);
      g.fillStyle = text;
      g.fillText(n.name, n.x, y);
    }
  }
  g.restore();
  g.globalAlpha = 1;
}

function mapLoop() {
  if (current !== "graph") { MAP.running = false; return; }
  MAP.t++;
  for (let i = 0; i < 2; i++) stepMap();
  drawMap();
  requestAnimationFrame(mapLoop);
}

function startMap() {
  MAP.alpha = Math.max(MAP.alpha, 0.6);
  if (!MAP.running) { MAP.running = true; requestAnimationFrame(mapLoop); }
}

function mapPoint(ev) {
  const rect = $("#graph").getBoundingClientRect();
  return { x: (ev.clientX - rect.left - rect.width / 2 - MAP.panX) / MAP.zoom, y: (ev.clientY - rect.top - rect.height / 2 - MAP.panY) / MAP.zoom };
}

function mapNodeAt(p) {
  for (let i = MAP.nodes.length - 1; i >= 0; i--) {
    const n = MAP.nodes[i];
    if ((n.x - p.x) ** 2 + (n.y - p.y) ** 2 <= (n.r + 3 / MAP.zoom) ** 2) return n;
  }
  return null;
}

function centerOn(nodes) {
  if (!nodes.length) return;
  const xs = nodes.map(n => n.x), ys = nodes.map(n => n.y);
  const rect = $("#graph").getBoundingClientRect();
  const spanX = Math.max(...xs) - Math.min(...xs) + 160, spanY = Math.max(...ys) - Math.min(...ys) + 160;
  MAP.zoom = clamp(Math.min(rect.width / spanX, rect.height / spanY), 0.3, 2.5);
  MAP.panX = -((Math.max(...xs) + Math.min(...xs)) / 2) * MAP.zoom;
  MAP.panY = -((Math.max(...ys) + Math.min(...ys)) / 2) * MAP.zoom;
}

(() => {
  const canvas = $("#graph"), tip = $("#g-tip");
  canvas.addEventListener("mousedown", ev => {
    const n = mapNodeAt(mapPoint(ev));
    MAP.drag = { node: n, x: ev.clientX, y: ev.clientY, panX: MAP.panX, panY: MAP.panY, moved: false };
  });
  window.addEventListener("mousemove", ev => {
    if (current !== "graph") return;
    const p = mapPoint(ev);
    if (MAP.drag) {
      const dx = ev.clientX - MAP.drag.x, dy = ev.clientY - MAP.drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) MAP.drag.moved = true;
      const n = MAP.drag.node;
      if (n && !n.fixed) { n.x = p.x; n.y = p.y; n.vx = n.vy = 0; startMap(); }
      else if (!n) { MAP.panX = MAP.drag.panX + dx; MAP.panY = MAP.drag.panY + dy; }
      return;
    }
    const n = ev.target === canvas ? mapNodeAt(p) : null;
    MAP.hover = n;
    canvas.style.cursor = n ? "pointer" : "grab";
    const html = n ? MODES[MAP.mode].tip(n) : "";
    if (html) {
      tip.classList.remove("hidden");
      const rect = canvas.parentElement.getBoundingClientRect();
      tip.style.left = `${ev.clientX - rect.left + 14}px`;
      tip.style.top = `${ev.clientY - rect.top + 10}px`;
      tip.innerHTML = html;
    } else tip.classList.add("hidden");
  });
  window.addEventListener("mouseup", () => {
    const drag = MAP.drag;
    MAP.drag = null;
    if (!drag || drag.moved) return;
    MAP.path = null;
    MAP.pick = drag.node && drag.node !== MAP.pick ? drag.node : null;
    focusOn(MAP.pick);
  });
  canvas.addEventListener("dblclick", ev => {
    const n = mapNodeAt(mapPoint(ev));
    if (n && n.kind === "person") location.hash = `memory/${n.id}`;
  });
  canvas.addEventListener("wheel", ev => {
    ev.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left - rect.width / 2, my = ev.clientY - rect.top - rect.height / 2;
    const zoom = clamp(MAP.zoom * (ev.deltaY < 0 ? 1.12 : 1 / 1.12), 0.15, 5);
    MAP.panX = mx - ((mx - MAP.panX) * zoom) / MAP.zoom;
    MAP.panY = my - ((my - MAP.panY) * zoom) / MAP.zoom;
    MAP.zoom = zoom;
  }, { passive: false });

  $("#map-tabs").addEventListener("click", e => {
    const b = e.target.closest("[data-map]");
    if (b) location.hash = b.dataset.map === "her" ? "graph" : `graph/${b.dataset.map}`;
  });
  $$(".map-controls input").forEach(i => i.addEventListener("change", () => { if (i.id !== "s-from" && i.id !== "s-to") buildMap(); }));
  $("#map-info").addEventListener("click", e => {
    if (e.target.closest("[data-m-close]")) { MAP.pick = null; focusOn(null); }
  });
  $("#g-find").addEventListener("input", e => {
    MAP.find = e.target.value.trim().toLowerCase();
    const hit = MAP.find && MAP.nodes.find(n => n.name.toLowerCase().includes(MAP.find));
    if (hit) { MAP.panX = -hit.x * MAP.zoom; MAP.panY = -hit.y * MAP.zoom; }
  });
  $("#g-reset").addEventListener("click", () => {
    MAP.zoom = MAP.mode === "countries" ? 0.6 : 1; MAP.panX = MAP.panY = 0;
    MAP.pos[MAP.mode] = {}; MAP.pick = MAP.path = MAP.near = null;
    buildMap();
  });
  $("#s-path-form").addEventListener("submit", e => {
    e.preventDefault();
    const named = v => MAP.nodes.find(n => n.kind === "person" && n.name.toLowerCase() === v.trim().toLowerCase());
    const from = named($("#s-from").value), to = named($("#s-to").value);
    if (!from || !to) { toast("pick two people from the list"); return; }
    const path = findPath(from, to);
    if (!path) { MAP.path = null; toast(`${from.name} and ${to.name} aren't connected, as far as she knows`); return; }
    MAP.pick = null; MAP.near = null; MAP.path = path;
    const steps = path.list.map((n, i) => i ? `<span class="muted">→ ${esc(relationLabel(path.list[i - 1], n))} →</span> ${esc(n.name)}` : esc(n.name));
    const info = $("#map-info");
    info.innerHTML = `<button class="ghost mini m-close" data-m-close>×</button><b>${path.list.length - 1} step${path.list.length === 2 ? "" : "s"} apart</b><div class="m-path">${steps.join(" ")}</div>`;
    info.classList.remove("hidden");
    centerOn(path.list);
  });
})();

pages.graph = arg => { setMode(MODES[arg] ? arg : "her"); };
