"use strict";

const TOKEN = document.querySelector('meta[name="switchboard-token"]').content;

const state = {
  sessions: [],
  terminals: new Map(), // terminal id -> { info, term, fit, ws, pane, tab }
  activeTerminal: null,
  tools: { claude: true, codex: true },
  tool: "all",
  status: "all",
  query: "",
  range: "all", // all | today | yesterday | week | quiet
  sort: loadPref("sb.sort", "newest"), // newest | oldest
  confirmResumeAll: false,
  collapsed: new Set(loadCollapsed()),
  contextIndex: {}, // project path -> context file names present (from /api/context)
  context: null, // open notes panel: { path, name, file }
  view: "briefing", // briefing | sessions (always opens on the briefing)
  briefing: {}, // project path -> { progress, git } (from /api/briefing)
};

const RANGE_TEXT = {
  today: "worked on today",
  yesterday: "worked on yesterday",
  week: "worked on in the last 7 days",
  quiet: `in projects quiet for ${QUIET_DAYS}+ days`,
};

const $ = (sel) => document.querySelector(sel);
const STATUS_ORDER = { active: 0, idle: 1, closed: 2 };
const TOOL_LABEL = { claude: "Claude", codex: "Codex" };

// ---------- server calls ----------

async function api(method, url, body) {
  const res = await fetch(url, {
    method,
    cache: "no-store",
    headers: { "Content-Type": "application/json", "X-Switchboard-Token": TOKEN },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const err = new Error(typeof detail === "string" ? detail : detail?.message || `HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return data;
}

async function load() {
  try {
    const [sessions, terminals, context, brief] = await Promise.all([
      api("GET", "/api/sessions"),
      api("GET", "/api/terminals"),
      api("GET", "/api/context").catch(() => ({ projects: {} })),
      api("GET", "/api/briefing").catch(() => ({ projects: state.briefing })),
    ]);
    state.sessions = sessions.sessions;
    state.contextIndex = context.projects;
    state.briefing = brief.projects;
    syncTerminals(terminals);
    render();
  } catch (err) {
    $("#summary").textContent = `Could not load sessions (${err.message}). Is the server running?`;
  }
}

function listen() {
  const events = new EventSource("/api/events");
  events.addEventListener("changed", load);
}

function notify(message, kind = "info") {
  const el = $("#notice");
  el.textContent = message;
  el.className = `notice ${kind}`;
  el.hidden = !message;
  clearTimeout(notify.timer);
  if (message) notify.timer = setTimeout(() => (el.hidden = true), 8000);
}

// ---------- briefing: where each project left off ----------

function setView(view) {
  state.view = view;
  document.querySelectorAll("[data-view]").forEach((b) => {
    b.classList.toggle("on", b.dataset.view === view);
    b.setAttribute("aria-selected", String(b.dataset.view === view));
  });
  $("#briefing").hidden = view !== "briefing";
  $("#projects").hidden = view !== "sessions";
  $("#controls").hidden = view !== "sessions";
  render();
}

function isNothing(text) {
  return !text || /^(nothing|none|n\/a|-)\b\.?/i.test(text.trim());
}

function renderBriefing(now, quiet) {
  const container = $("#briefing");
  const cards = groupByProject(state.sessions).map((g) => {
    const info = state.briefing[g.path] || {};
    const latest = g.sessions.reduce((a, b) => ((b.last_activity ?? 0) > (a.last_activity ?? 0) ? b : a));
    const working = g.sessions.filter((s) => s.status === "active").length;
    const idle = g.sessions.filter((s) => s.status === "idle").length;
    const waiting = isNothing(info.progress?.waiting) ? null : info.progress.waiting;
    return { g, info, latest, working, idle, waiting, needsYou: Boolean(waiting) || idle > 0 };
  });
  cards.sort((a, b) => b.needsYou - a.needsYou || (b.working > 0) - (a.working > 0) || b.g.latest - a.g.latest);
  container.replaceChildren(...cards.map((c) => renderBrief(c, now, quiet)));
  if (!cards.length) container.replaceChildren(Object.assign(document.createElement("p"), { className: "empty", textContent: "No projects yet." }));
}

function fillList(section, items, max = 3) {
  const ul = section.querySelector("ul");
  ul.replaceChildren(...items.slice(0, max).map((t) => Object.assign(document.createElement("li"), { textContent: t })));
  section.hidden = !items.length;
}

function renderBrief({ g, info, latest, working, idle, waiting, needsYou }, now, quiet) {
  const node = $("#brief-tpl").content.firstElementChild.cloneNode(true);
  const p = info.progress;
  node.classList.toggle("needs-you", needsYou);
  node.classList.toggle("quiet", quiet.has(g.path));
  node.querySelector(".brief-name").textContent = g.name;
  node.querySelector(".brief-name").title = g.path;
  const when = node.querySelector(".brief-when");
  when.textContent = latest.last_activity ? `left ${relativeTime(latest.last_activity)}` : "";
  when.title = latest.last_activity ? new Date(latest.last_activity * 1000).toLocaleString() : "";

  const chips = node.querySelector(".brief-chips");
  const chip = (cls, text) => Object.assign(document.createElement("span"), { className: `status ${cls}`, textContent: text });
  if (working) chips.append(chip("active", `${working} working`));
  if (idle) chips.append(chip("idle", `${idle} waiting on you`));
  if (!working && !idle) chips.append(chip("closed", "no open session"));

  if (waiting) {
    const w = node.querySelector(".brief-waiting");
    w.hidden = false;
    w.querySelector("span").textContent = waiting;
  }
  if (p) {
    node.querySelector(".brief-heading").textContent = p.heading || "";
    fillList(node.querySelector(".brief-done"), p.done);
    fillList(node.querySelector(".brief-next"), p.next);
    const open = node.querySelector(".brief-open");
    fillList(open, p.open_items);
    open.querySelector("h3").textContent = `Open items (${p.open_count})`;
    if (latest.last_activity && latest.last_activity - p.mtime > 3600) {
      const stale = node.querySelector(".brief-stale");
      stale.hidden = false;
      stale.textContent = `progress.md was last updated ${relativeTime(p.mtime)}; the session kept going after that.`;
    }
  }
  // The agent's own last words: the live status update (and the only one without a progress.md).
  if (latest.last_message) {
    const last = node.querySelector(".brief-last");
    last.hidden = false;
    const who = latest.last_message_role === "user" ? "You" : TOOL_LABEL[latest.tool];
    last.querySelector("h3").textContent = `Last message · ${who}`;
    last.querySelector("p").textContent = latest.last_message.replace(/\*\*|__/g, "");
  }
  const git = info.git;
  if (git) {
    const parts = [git.branch || "detached"];
    parts.push(git.changed ? `${git.changed} changed` : "clean");
    if (git.ahead) parts.push(`${git.ahead} not pushed`);
    if (git.behind) parts.push(`${git.behind} behind`);
    if (git.last_commit) parts.push(`last commit ${relativeTime(git.last_commit.at)}: ${git.last_commit.subject}`);
    const line = node.querySelector(".brief-git");
    line.hidden = false;
    line.textContent = `git: ${parts.join(" · ")}`;
    line.classList.toggle("dirty", git.changed > 0 || git.ahead > 0);
  }

  wireSessionAction(node.querySelector(".action"), latest);
  node.querySelector(".action").title ||= `${TOOL_LABEL[latest.tool]}: ${latest.title}`;
  const notesBtn = node.querySelector(".context-btn");
  notesBtn.hidden = !state.contextIndex[g.path]?.length;
  notesBtn.addEventListener("click", () => openContext(g.path, g.name));
  const folderBtn = node.querySelector(".folder-btn");
  folderBtn.hidden = g.path === "(unknown)";
  folderBtn.title = `Open folder: ${g.path}`;
  folderBtn.addEventListener("click", () =>
    api("POST", "/api/open-folder", { project: g.path }).catch((err) => notify(err.message, "error"))
  );
  return node;
}

async function refreshBriefing() {
  if (state.view !== "briefing" || document.hidden) return;
  try {
    state.briefing = (await api("GET", "/api/briefing")).projects;
    render();
  } catch {}
}

// ---------- project notes panel ----------

async function openContext(path, projectName, name) {
  const files = state.contextIndex[path] || [];
  if (!files.length) return;
  if (!name) name = state.context?.path === path ? state.context.name : files[0];
  state.context = { path, projectName, name, file: null };
  $("#context").hidden = false;
  document.body.classList.add("context-open");
  renderContext();
  render();
  try {
    const file = await api("GET", `/api/context/file?project=${encodeURIComponent(path)}&name=${encodeURIComponent(name)}`);
    if (state.context?.path === path && state.context.name === name) {
      state.context.file = file;
      renderContext();
    }
  } catch (err) {
    if (state.context?.path === path && state.context.name === name) {
      state.context.file = { error: err.message };
      renderContext();
    }
  }
}

function closeContext() {
  state.context = null;
  $("#context").hidden = true;
  document.body.classList.remove("context-open");
  render();
}

function renderContext() {
  const ctx = state.context;
  if (!ctx) return;
  $("#context-name").textContent = ctx.projectName;
  $("#context-name").title = ctx.path;
  const tabs = $("#context-tabs");
  tabs.replaceChildren();
  for (const name of state.contextIndex[ctx.path] || []) {
    const b = document.createElement("button");
    b.textContent = name;
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", String(name === ctx.name));
    b.classList.toggle("on", name === ctx.name);
    b.addEventListener("click", () => openContext(ctx.path, ctx.projectName, name));
    tabs.append(b);
  }
  const body = $("#context-body");
  const meta = $("#context-meta");
  const f = ctx.file;
  if (!f) {
    meta.textContent = "";
    body.replaceChildren(Object.assign(document.createElement("p"), { className: "muted", textContent: "Loading…" }));
  } else if (f.error) {
    meta.textContent = "";
    body.replaceChildren(Object.assign(document.createElement("p"), { className: "muted", textContent: `Could not load ${ctx.name}: ${f.error}` }));
  } else {
    meta.textContent = `Updated ${relativeTime(f.mtime)} · ${fmtSize(f.size)}`;
    meta.title = new Date(f.mtime * 1000).toLocaleString();
    if (f.too_large) {
      body.replaceChildren(Object.assign(document.createElement("p"), { className: "muted", textContent: `${ctx.name} is too large to show here (${fmtSize(f.size)}).` }));
    } else {
      // Server-rendered with raw HTML disabled and links limited to http(s)/mailto/# (see context.py).
      body.innerHTML = f.html;
      body.querySelectorAll("a[href^='http'], a[href^='mailto']").forEach((a) => {
        a.target = "_blank";
        a.rel = "noopener noreferrer";
      });
      body.scrollTop = 0;
    }
  }
}

function fmtSize(bytes) {
  return bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(bytes < 10240 ? 1 : 0)} KB`;
}

// ---------- session list ----------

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

function groupByProject(sessions, order = "newest") {
  const dir = order === "oldest" ? -1 : 1;
  const groups = new Map();
  for (const s of sessions) {
    const key = s.project_path || "(unknown)";
    if (!groups.has(key)) groups.set(key, { path: key, name: s.project_name, sessions: [] });
    groups.get(key).sessions.push(s);
  }
  for (const g of groups.values()) {
    g.sessions.sort(
      (a, b) => STATUS_ORDER[a.status] - STATUS_ORDER[b.status] || dir * ((b.last_activity ?? 0) - (a.last_activity ?? 0))
    );
    g.latest = Math.max(...g.sessions.map((s) => s.last_activity ?? 0));
    g.open = g.sessions.filter((s) => s.status !== "closed").length;
  }
  const list = [...groups.values()];
  if (order === "oldest") return list.sort((a, b) => a.latest - b.latest);
  return list.sort((a, b) => (b.open > 0) - (a.open > 0) || b.latest - a.latest);
}

function render() {
  const all = state.sessions;
  const active = all.filter((s) => s.status === "active").length;
  const idle = all.filter((s) => s.status === "idle").length;
  const projects = new Set(all.map((s) => s.project_path)).size;
  $("#summary").replaceChildren(
    bold(all.length), " sessions in ", bold(projects), " projects · ",
    bold(active), " working · ", bold(idle), " waiting"
  );
  renderUsage(all);

  const now = Date.now();
  const quiet = quietProjects(all, now);
  const visible = all.filter((s) => matches(s) && inRange(s, state.range, now, quiet));
  if (state.range !== "all") {
    const projectCount = new Set(visible.map((s) => s.project_path)).size;
    $("#summary").append(
      " · showing ", bold(visible.length), ` ${RANGE_TEXT[state.range]} (`, bold(projectCount),
      ` project${projectCount === 1 ? "" : "s"})`
    );
    const shown = sumUsage(visible);
    if (shown.cost != null) {
      const span = bold(`${costText(shown.cost, shown.partial)} est.`);
      span.title = "Lifetime cost of the sessions shown (not only the part within this time range).";
      $("#summary").append(" · ", span);
    }
  }
  if (state.view === "briefing") renderBriefing(now, quiet);
  $("#sort").textContent = state.sort === "oldest" ? "↑ Oldest first" : "↓ Newest first";
  renderResumeAll(visible);

  const container = $("#projects");
  container.replaceChildren();
  const groups = groupByProject(visible, state.sort);
  $("#empty").hidden = groups.length > 0 || state.view !== "sessions";
  $("#empty").textContent =
    state.range === "quiet" ? `No project has gone quiet: everything was touched in the last ${QUIET_DAYS} days.`
    : state.range !== "all" ? `No sessions ${RANGE_TEXT[state.range]}.`
    : "No sessions match.";

  for (const g of groups) {
    const node = $("#project-tpl").content.firstElementChild.cloneNode(true);
    const toggle = node.querySelector(".project-toggle");
    node.querySelector(".project-name").textContent = g.name;
    node.querySelector(".project-path").textContent = g.path;
    toggle.title = g.path;
    const usage = sumUsage(g.sessions);
    const meta = node.querySelector(".project-meta");
    meta.textContent =
      `${g.sessions.length} session${g.sessions.length === 1 ? "" : "s"}` + (g.open ? ` · ${g.open} open` : "");
    const projectCost = node.querySelector(".project-cost");
    projectCost.textContent = costText(usage.cost, usage.partial) || (usage.tokens ? `${fmtTokens(usage.tokens)} tok` : "");
    projectCost.title = `${usage.tokens.toLocaleString("en-US")} tokens in these sessions` +
      (usage.cost != null ? "\nEstimated at public API prices; on a subscription you don't pay this." : "");
    toggle.setAttribute("aria-expanded", String(!state.collapsed.has(g.path)));
    node.classList.toggle("collapsed", state.collapsed.has(g.path));
    node.style.setProperty("--n", Math.min(g.sessions.length, 4));
    toggle.addEventListener("click", () => toggleProject(g.path, node, toggle));

    const notes = state.contextIndex[g.path];
    const notesBtn = node.querySelector(".context-btn");
    notesBtn.hidden = !notes?.length;
    notesBtn.classList.toggle("on", state.context?.path === g.path);
    notesBtn.addEventListener("click", () => openContext(g.path, g.name));

    const folderBtn = node.querySelector(".folder-btn");
    folderBtn.hidden = g.path === "(unknown)";
    folderBtn.title = `Open folder: ${g.path}`;
    folderBtn.addEventListener("click", () =>
      api("POST", "/api/open-folder", { project: g.path }).catch((err) => notify(err.message, "error"))
    );

    node.querySelectorAll("[data-new]").forEach((btn) => {
      const tool = btn.dataset.new;
      btn.disabled = !state.tools[tool];
      if (!state.tools[tool]) btn.title = `${TOOL_LABEL[tool]} CLI not found on this machine`;
      btn.addEventListener("click", () => startTerminal({ tool, mode: "new", project_path: g.path }));
    });

    const list = node.querySelector(".sessions");
    for (const s of g.sessions) list.append(renderSession(s));
    container.append(node);
  }
}

function terminalForSession(s) {
  for (const t of state.terminals.values()) {
    if (t.info.tool === s.tool && t.info.session_id === s.session_id && !t.info.exited) return t;
  }
  return null;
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
  if (s.forked_from) {
    const fork = li.querySelector(".fork");
    const parent = state.sessions.find((o) => o.tool === s.tool && o.session_id === s.forked_from);
    fork.hidden = false;
    fork.title = `Forked from ${parent ? `"${parent.title}"` : s.forked_from}`;
  }
  li.querySelector(".sid").textContent = s.session_id.slice(0, 8);
  li.querySelector(".sid").title = `Session ID ${s.session_id}`;

  const tokens = tokenTotal(s.tokens);
  const usage = li.querySelector(".card-usage");
  if (tokens) {
    usage.title = usageTooltip(s);
    li.querySelector(".cost").textContent = costText(s.cost_usd, s.cost_partial);
    li.querySelector(".tokens").textContent = `${fmtTokens(tokens)} tokens`;
  } else {
    usage.hidden = true;
  }

  wireSessionAction(li.querySelector(".action"), s);
  return li;
}

/** Show / Resume / Fork for one session, on a card or a briefing. */
function wireSessionAction(action, s) {
  const mine = terminalForSession(s);
  if (mine) {
    action.textContent = "Show";
    action.classList.add("primary");
    action.addEventListener("click", () => focusTerminal(mine.info.id));
  } else if (s.status === "closed") {
    action.textContent = "Resume";
    action.classList.add("primary");
    action.disabled = !state.tools[s.tool];
    action.addEventListener("click", () =>
      startTerminal({ tool: s.tool, mode: "resume", session_id: s.session_id })
    );
  } else {
    action.textContent = "Fork";
    action.title = "Open in another terminal. Fork continues it as a new session, leaving the original untouched.";
    action.disabled = !state.tools[s.tool];
    action.addEventListener("click", () =>
      startTerminal({ tool: s.tool, mode: "fork", session_id: s.session_id })
    );
  }
}

// ---------- usage header ----------

function renderUsage(all) {
  const el = $("#usage");
  const total = sumUsage(all);
  const parts = [];
  if (total.cost != null) {
    const cost = bold(costText(total.cost, total.partial));
    cost.className = "usage-cost";
    parts.push(cost, " est. API cost");
  }
  if (total.tokens) parts.push(parts.length ? " · " : "", bold(fmtTokens(total.tokens)), " tokens");
  const limits = latestLimits(all, Date.now());
  if (limits.length) {
    parts.push(" · Codex plan: ");
    limits.forEach((w, i) => {
      const b = bold(`${Math.round(w.percent)}%`);
      if (w.resetsAt) b.title = `Resets ${new Date(w.resetsAt * 1000).toLocaleString()}`;
      parts.push(i ? ", " : "", b, ` of ${w.label}`);
    });
  }
  el.replaceChildren(...parts);
  el.title = "Cost is tokens × public API prices: what this work would cost on the API. " +
    "On a Claude or ChatGPT subscription you don't pay it. Codex models have no price here, so they count tokens only.";
  el.hidden = parts.length === 0;
}

// ---------- resume all ----------

function resumeAllCandidates(visible) {
  return resumeAllPlan(visible.filter((s) => state.tools[s.tool] && !terminalForSession(s)));
}

function renderResumeAll(visible) {
  const plan = resumeAllCandidates(visible);
  const show = state.range !== "all" && plan.open.length > 0;
  if (!show) state.confirmResumeAll = false;
  const n = plan.open.length;
  const btn = $("#resume-all");
  btn.hidden = !show || state.confirmResumeAll;
  btn.textContent = `Resume all (${n})`;
  btn.title = plan.skipped
    ? `Opens the ${n} most recent closed sessions shown (${plan.skipped} more are not opened; the limit is ${RESUME_ALL_LIMIT}).`
    : "Opens a terminal for each closed session shown. Open sessions are left alone.";
  $("#resume-all-confirm").hidden = !show || !state.confirmResumeAll;
  $("#resume-all-question").textContent =
    `Open ${n} terminal${n === 1 ? "" : "s"}?` + (plan.skipped ? ` (${plan.skipped} older not included)` : "");
}

async function resumeAll() {
  const now = Date.now();
  const quiet = quietProjects(state.sessions, now);
  const visible = state.sessions.filter((s) => matches(s) && inRange(s, state.range, now, quiet));
  const plan = resumeAllCandidates(visible);
  state.confirmResumeAll = false;
  renderResumeAll(visible);
  let opened = 0;
  for (const s of plan.open) {
    if (await startTerminal({ tool: s.tool, mode: "resume", session_id: s.session_id }, { quiet: true })) opened++;
  }
  const failed = plan.open.length - opened;
  notify(
    `Opened ${opened} session${opened === 1 ? "" : "s"}.` +
      (failed ? ` ${failed} could not be opened (it may have been opened elsewhere meanwhile).` : "") +
      (plan.skipped ? ` ${plan.skipped} older not opened (limit ${RESUME_ALL_LIMIT}).` : ""),
    failed ? "error" : "info"
  );
}

// ---------- terminals ----------

async function startTerminal(request, { quiet = false } = {}) {
  try {
    const { terminal } = await api("POST", "/api/terminals", { rows: 30, cols: 100, ...request });
    openTerminal(terminal);
    focusTerminal(terminal.id);
    if (!quiet) notify("");
    load();
    return true;
  } catch (err) {
    if (!quiet) notify(err.message, "error");
    return false;
  }
}

function syncTerminals(list) {
  const seen = new Set();
  for (const info of list) {
    seen.add(info.id);
    if (state.terminals.has(info.id)) {
      const t = state.terminals.get(info.id);
      t.info = { ...info, exited: t.info.exited || info.exited };
      updateTab(t);
    } else {
      openTerminal(info); // e.g. after reloading the page: reattach
    }
  }
  for (const id of [...state.terminals.keys()]) {
    if (!seen.has(id)) disposeTerminal(id);
  }
  if (!state.activeTerminal && state.terminals.size) focusTerminal([...state.terminals.keys()][0]);
}

function terminalLabel(info) {
  const session = state.sessions.find((s) => s.tool === info.tool && s.session_id === info.session_id);
  const project = info.project_path.split(/[\\/]/).filter(Boolean).pop() || info.project_path;
  const source = state.sessions.find((s) => s.tool === info.tool && s.session_id === info.source_session_id);
  const what = session ? session.title
    : info.mode === "fork" ? `fork of ${source ? source.title : "session"}`
    : "new session";
  return `${TOOL_LABEL[info.tool]} · ${project} · ${what}`;
}

function openTerminal(info) {
  if (state.terminals.has(info.id)) return state.terminals.get(info.id);

  const pane = document.createElement("div");
  pane.className = "pane";
  pane.hidden = true;
  $("#dock-body").append(pane);

  const term = new Terminal({
    cursorBlink: true,
    fontSize: 13,
    fontFamily: 'ui-monospace, "SF Mono", Menlo, Consolas, "Cascadia Mono", monospace',
    scrollback: 5000,
    theme: { background: "#0f1115", foreground: "#e6e8eb" },
  });
  const fit = new FitAddon.FitAddon();
  term.loadAddon(fit);
  term.open(pane);

  const tab = document.createElement("div");
  tab.className = "tab";
  tab.setAttribute("role", "tab");
  const label = document.createElement("button");
  label.className = "tab-label";
  label.addEventListener("click", () => focusTerminal(info.id));
  const close = document.createElement("button");
  close.className = "tab-close";
  close.title = "End this terminal";
  close.textContent = "×";
  close.addEventListener("click", () => closeTerminal(info.id));
  tab.append(label, close);
  $("#tabs").append(tab);

  const t = { info, term, fit, pane, tab, label, ws: null };
  state.terminals.set(info.id, t);
  updateTab(t);
  connect(t);
  $("#dock").hidden = false;
  document.body.classList.add("has-dock");
  return t;
}

function connect(t) {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(
    `${proto}://${location.host}/api/terminals/${t.info.id}/ws?token=${encodeURIComponent(TOKEN)}`
  );
  ws.binaryType = "arraybuffer";
  t.ws = ws;

  ws.onopen = () => sendResize(t);
  ws.onmessage = (ev) => {
    if (typeof ev.data === "string") {
      const msg = JSON.parse(ev.data);
      if (msg.type === "exit") {
        t.info.exited = true;
        t.term.write(`\r\n\x1b[2m[process exited${msg.code != null ? ` with code ${msg.code}` : ""}]\x1b[0m\r\n`);
        updateTab(t);
        load();
      }
    } else {
      t.term.write(new Uint8Array(ev.data));
    }
  };
  ws.onclose = () => {
    if (state.terminals.get(t.info.id) === t && !t.info.exited) {
      t.term.write("\r\n\x1b[2m[disconnected from Switchboard]\x1b[0m\r\n");
    }
  };
  t.term.onData((data) => {
    if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "input", data }));
  });
}

function sendResize(t) {
  if (t.pane.hidden || $("#dock").classList.contains("minimized")) return;
  try { t.fit.fit(); } catch { return; }
  if (t.ws?.readyState === WebSocket.OPEN) {
    t.ws.send(JSON.stringify({ type: "resize", rows: t.term.rows, cols: t.term.cols }));
  }
}

function updateTab(t) {
  t.label.textContent = terminalLabel(t.info);
  t.label.title = `${t.info.project_path}${t.info.exited ? " (exited)" : ""}`;
  t.tab.classList.toggle("exited", !!t.info.exited);
  t.tab.classList.add(t.info.tool);
}

function focusTerminal(id) {
  const target = state.terminals.get(id);
  if (!target) return;
  state.activeTerminal = id;
  for (const [tid, t] of state.terminals) {
    const on = tid === id;
    t.pane.hidden = !on;
    t.tab.classList.toggle("on", on);
    t.tab.setAttribute("aria-selected", String(on));
  }
  setMinimized(false);
  requestAnimationFrame(() => {
    sendResize(target);
    target.term.focus();
  });
}

async function closeTerminal(id) {
  const t = state.terminals.get(id);
  if (!t) return;
  if (!t.info.exited && !confirm("End this terminal? Any running turn will be stopped. The session can be resumed later.")) {
    return;
  }
  try {
    await api("DELETE", `/api/terminals/${id}`);
  } catch (err) {
    if (err.status !== 404) return notify(err.message, "error");
  }
  disposeTerminal(id);
  load();
}

function disposeTerminal(id) {
  const t = state.terminals.get(id);
  if (!t) return;
  state.terminals.delete(id);
  t.ws?.close();
  t.term.dispose();
  t.pane.remove();
  t.tab.remove();
  if (state.activeTerminal === id) {
    state.activeTerminal = null;
    const next = [...state.terminals.keys()].pop();
    if (next) focusTerminal(next);
  }
  if (!state.terminals.size) {
    $("#dock").hidden = true;
    document.body.classList.remove("has-dock");
  }
}

function setMinimized(min) {
  $("#dock").classList.toggle("minimized", min);
  $("#dock-toggle").setAttribute("aria-expanded", String(!min));
  $("#dock-toggle").title = min ? "Show terminals" : "Minimize terminals";
  document.body.classList.toggle("dock-min", min);
}

$("#dock-toggle").addEventListener("click", () => {
  const min = !$("#dock").classList.contains("minimized");
  setMinimized(min);
  if (!min && state.activeTerminal) focusTerminal(state.activeTerminal);
});
let refitTimer;
new ResizeObserver(() => {
  // Debounced: dragging the dock edge would otherwise send a PTY resize on every frame.
  clearTimeout(refitTimer);
  refitTimer = setTimeout(() => {
    const t = state.terminals.get(state.activeTerminal);
    if (t) sendResize(t);
  }, 60);
}).observe($("#dock-body"));

// ---------- dock height: drag the top edge, remembered per browser ----------

const DOCK_MIN = 140;
const dockMax = () => Math.max(DOCK_MIN, window.innerHeight - 90);

function setDockHeight(px, save = true) {
  const handle = $("#dock-resize");
  if (px == null) {
    document.documentElement.style.removeProperty("--dock-h");
    if (save) try { localStorage.removeItem("sb.dockH"); } catch {}
    handle.removeAttribute("aria-valuenow");
    return;
  }
  const h = Math.round(Math.min(Math.max(px, DOCK_MIN), dockMax()));
  document.documentElement.style.setProperty("--dock-h", `${h}px`);
  handle.setAttribute("aria-valuenow", String(h));
  if (save) try { localStorage.setItem("sb.dockH", String(h)); } catch {}
}

function currentDockHeight() {
  return $("#dock").getBoundingClientRect().height;
}

(() => {
  const handle = $("#dock-resize");
  const saved = Number(loadPref("sb.dockH", 0));
  if (saved) setDockHeight(saved, false);

  handle.addEventListener("pointerdown", (e) => {
    if ($("#dock").classList.contains("minimized")) return;
    e.preventDefault();
    try { handle.setPointerCapture(e.pointerId); } catch {}
    const startY = e.clientY;
    const startH = currentDockHeight();
    document.body.classList.add("dock-resizing");
    const move = (ev) => setDockHeight(startH + (startY - ev.clientY), false);
    const up = () => {
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", up);
      handle.removeEventListener("pointercancel", up);
      document.body.classList.remove("dock-resizing");
      setDockHeight(currentDockHeight());
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", up);
    handle.addEventListener("pointercancel", up);
  });
  handle.addEventListener("dblclick", () => setDockHeight(null));
  handle.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
    e.preventDefault();
    const step = e.shiftKey ? 120 : 40;
    setDockHeight(currentDockHeight() + (e.key === "ArrowUp" ? step : -step));
  });
  window.addEventListener("resize", () => {
    const h = Number(loadPref("sb.dockH", 0));
    if (h) setDockHeight(h, false); // re-clamp to the new window size
  });
})();

// ---------- helpers ----------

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

function toggleProject(path, node, toggle) {
  const collapse = toggle.getAttribute("aria-expanded") === "true";
  toggle.setAttribute("aria-expanded", String(!collapse));
  node.classList.toggle("collapsed", collapse);
  collapse ? state.collapsed.add(path) : state.collapsed.delete(path);
  try { localStorage.setItem("sb.collapsed", JSON.stringify([...state.collapsed])); } catch {}
}

function loadPref(key, fallback) {
  try { return localStorage.getItem(key) || fallback; } catch { return fallback; }
}

function loadCollapsed() {
  try { return JSON.parse(localStorage.getItem("sb.collapsed") || "[]"); } catch { return []; }
}

function wireSegmented(attr, key) {
  document.querySelectorAll(`[data-${attr}]`).forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(`[data-${attr}]`).forEach((b) => b.classList.toggle("on", b === btn));
      state[key] = btn.dataset[attr];
      state.confirmResumeAll = false;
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
wireSegmented("range", "range");
$("#sort").addEventListener("click", () => {
  state.sort = state.sort === "oldest" ? "newest" : "oldest";
  try { localStorage.setItem("sb.sort", state.sort); } catch {}
  render();
});
$("#resume-all").addEventListener("click", () => { state.confirmResumeAll = true; render(); });
$("#context-close").addEventListener("click", closeContext);
document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
setInterval(refreshBriefing, 15_000); // picks up progress.md and git changes between session events
$("#context-refresh").addEventListener("click", () => {
  const ctx = state.context;
  if (ctx) api("GET", "/api/context").then((c) => { state.contextIndex = c.projects; openContext(ctx.path, ctx.projectName, ctx.name); }).catch(() => {});
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && state.context && !e.target.closest?.(".dock")) closeContext();
});
$("#resume-all-no").addEventListener("click", () => { state.confirmResumeAll = false; render(); });
$("#resume-all-yes").addEventListener("click", resumeAll);
setInterval(render, 30_000);

api("GET", "/api/tools").then((tools) => { state.tools = tools; render(); }).catch(() => {});
load();
listen();
