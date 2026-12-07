"use strict";

const state = {
  sessions: [],
  tool: "all",
  status: "all",
  query: "",
  collapsed: new Set(loadCollapsed()),
};

const $ = (sel) => document.querySelector(sel);
const STATUS_ORDER = { active: 0, idle: 1, closed: 2 };
const TOOL_LABEL = { claude: "Claude", codex: "Codex" };

// ---------- data ----------

async function load() {
  try {
    const res = await fetch("/api/sessions", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.sessions = data.sessions;
    render();
  } catch (err) {
    $("#summary").textContent = `Could not load sessions (${err.message}). Is the server running?`;
  }
}

function listen() {
  const events = new EventSource("/api/events");
  events.addEventListener("changed", load);
  // EventSource reconnects by itself if the server restarts.
}

// ---------- rendering ----------

function matches(s) {
  if (state.tool !== "all" && s.tool !== state.tool) return false;
  if (state.status === "open" && s.status === "closed") return false;
  if (state.status === "closed" && s.status !== "closed") return false;
  if (state.query) {
    const hay = `${s.project_name} ${s.project_path} ${s.title} ${s.last_message}`.toLowerCase();
    if (!hay.includes(state.query)) return false;
  }
  return true;
}

function groupByProject(sessions) {
  const groups = new Map();
  for (const s of sessions) {
    const key = s.project_path || "(unknown)";
    if (!groups.has(key)) groups.set(key, { path: key, name: s.project_name, sessions: [] });
    groups.get(key).sessions.push(s);
  }
  for (const g of groups.values()) {
    g.sessions.sort(
      (a, b) => STATUS_ORDER[a.status] - STATUS_ORDER[b.status] || (b.last_activity ?? 0) - (a.last_activity ?? 0)
    );
    g.latest = Math.max(...g.sessions.map((s) => s.last_activity ?? 0));
    g.open = g.sessions.filter((s) => s.status !== "closed").length;
  }
  // Projects with open sessions first, then most recently used.
  return [...groups.values()].sort((a, b) => (b.open > 0) - (a.open > 0) || b.latest - a.latest);
}

function render() {
  const all = state.sessions;
  const active = all.filter((s) => s.status === "active").length;
  const idle = all.filter((s) => s.status === "idle").length;
  const projects = new Set(all.map((s) => s.project_path)).size;
  $("#summary").innerHTML = "";
  $("#summary").append(
    bold(all.length), ` sessions in `, bold(projects), ` projects · `,
    bold(active), ` working · `, bold(idle), ` waiting`
  );

  const container = $("#projects");
  container.replaceChildren();
  const groups = groupByProject(all.filter(matches));
  $("#empty").hidden = groups.length > 0;

  for (const g of groups) {
    const node = $("#project-tpl").content.firstElementChild.cloneNode(true);
    const head = node.querySelector(".project-head");
    node.querySelector(".project-name").textContent = g.name;
    node.querySelector(".project-path").textContent = g.path;
    node.querySelector(".project-meta").textContent =
      `${g.sessions.length} session${g.sessions.length === 1 ? "" : "s"}` + (g.open ? ` · ${g.open} open` : "");
    head.setAttribute("aria-expanded", String(!state.collapsed.has(g.path)));
    head.addEventListener("click", () => toggleProject(g.path, head));

    const list = node.querySelector(".sessions");
    for (const s of g.sessions) list.append(renderSession(s));
    container.append(node);
  }
}

function renderSession(s) {
  const li = $("#session-tpl").content.firstElementChild.cloneNode(true);
  const status = li.querySelector(".status");
  status.textContent = s.status;
  status.classList.add(s.status);

  const tool = li.querySelector(".tool");
  tool.textContent = TOOL_LABEL[s.tool] ?? s.tool;
  tool.classList.add(s.tool);

  li.querySelector(".title").textContent = s.title;
  li.querySelector(".title").title = s.title;

  const when = li.querySelector(".when");
  if (s.last_activity) {
    const d = new Date(s.last_activity * 1000);
    when.dateTime = d.toISOString();
    when.title = d.toLocaleString();
    when.textContent = relativeTime(s.last_activity);
  }

  if (s.last_message) {
    li.querySelector(".who").textContent =
      s.last_message_role === "user" ? "You: " : `${TOOL_LABEL[s.tool] ?? "Agent"}: `;
    li.querySelector(".text").textContent = s.last_message;
  } else {
    li.querySelector(".message").hidden = true;
  }

  li.querySelector(".branch").textContent = s.git_branch && s.git_branch !== "HEAD" ? s.git_branch : "";
  li.querySelector(".sid").textContent = s.session_id;
  li.querySelector(".sid").title = "Session ID";
  return li;
}

function bold(value) {
  const b = document.createElement("b");
  b.textContent = String(value);
  return b;
}

function relativeTime(epochSeconds) {
  const diff = Date.now() / 1000 - epochSeconds;
  if (diff < 45) return "just now";
  const steps = [[60, "min", 60], [24, "h", 3600], [7, "d", 86400], [4.35, "w", 604800], [12, "mo", 2629800]];
  for (const [limit, unit, size] of steps) {
    const n = Math.round(diff / size);
    if (n < limit) return `${Math.max(n, 1)}${unit === "min" ? " min" : unit} ago`;
  }
  return new Date(epochSeconds * 1000).toLocaleDateString();
}

// ---------- controls ----------

function toggleProject(path, head) {
  const collapsed = head.getAttribute("aria-expanded") === "true";
  head.setAttribute("aria-expanded", String(!collapsed));
  collapsed ? state.collapsed.add(path) : state.collapsed.delete(path);
  try { localStorage.setItem("sb.collapsed", JSON.stringify([...state.collapsed])); } catch {}
}

function loadCollapsed() {
  try { return JSON.parse(localStorage.getItem("sb.collapsed") || "[]"); } catch { return []; }
}

function wireSegmented(attr, key) {
  document.querySelectorAll(`[data-${attr}]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(`[data-${attr}]`).forEach((b) => b.classList.toggle("on", b === btn));
      state[key] = btn.dataset[attr];
      render();
    });
  });
}

$("#search").addEventListener("input", (e) => {
  state.query = e.target.value.trim().toLowerCase();
  render();
});
wireSegmented("tool", "tool");
wireSegmented("status", "status");
setInterval(render, 30_000); // keep "x min ago" fresh

load();
listen();
