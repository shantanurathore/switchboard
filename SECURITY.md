# Security

Switchboard runs a small web server on your computer, and that server can **start `claude` and
`codex` and type into them**. Both tools can read files and run shell commands. So whoever controls
a Switchboard terminal effectively controls your user account. This document explains who
might try to take that control and how the code stops them.

- [Threat model](#threat-model)
- [The attacks, and how each is blocked](#the-attacks-and-how-each-is-blocked)
- [Defense layers at a glance](#defense-layers-at-a-glance)
- [Data handling](#data-handling)
- [What Switchboard does not protect against](#what-switchboard-does-not-protect-against)
- [How the protections are tested](#how-the-protections-are-tested)
- [Rules for contributors](#rules-for-contributors)
- [Reporting a vulnerability](#reporting-a-vulnerability)

---

## Threat model

**What we protect**
1. The ability to start, type into, or stop a Claude Code / Codex terminal. This is the most
   valuable thing to an attacker, because it amounts to running commands as you.
2. Your session data: project folder names, session titles, the last message of each conversation.
3. The tools' own files in `~/.claude` and `~/.codex`. Switchboard must never change or damage them.

**Who we defend against**
| Attacker | Realistic? | Notes |
|---|---|---|
| **A website you visit**, running JavaScript in your browser | **Yes, the main threat** | Your browser runs on the same machine as the server, so it *can* reach `127.0.0.1`. |
| Another device on your network (coffee-shop Wi-Fi, office LAN) | Yes | Blocked at the network level. |
| A program already running on your computer as you | Out of scope | It can already do everything Switchboard can; see [below](#what-switchboard-does-not-protect-against). |

The key point: **"localhost only" is not enough on its own.** A page on `evil.example` can't
reach your machine directly, but your browser will happily send requests *from* that page *to*
`http://127.0.0.1:8765`. The rest of this document covers how Switchboard tells your own dashboard
apart from those requests.

---

## The attacks, and how each is blocked

### 1. Another device on the network connects to the server
**Attack:** someone on the same Wi-Fi connects to your laptop's IP address on port 8765.

**Defense:** the server binds to `127.0.0.1` (the loopback interface) only, never `0.0.0.0`
(`switchboard/__main__.py`). The operating system doesn't accept connections to it from outside
the machine.

### 2. A website sends commands to the server (cross-site request forgery)
**Attack:** a page you have open runs
`fetch("http://127.0.0.1:8765/api/terminals", {method: "POST", body: ...})` to launch a terminal.
The browser's same-origin policy stops the page from *reading* the reply, but the request itself
still gets sent and would still take effect.

**Defense: a secret token.**
- Each time the server starts it generates a random 256-bit token (`secrets.token_urlsafe(32)`).
- The token is written into the dashboard page itself (a `<meta>` tag). The page sends it in the
  `X-Switchboard-Token` header on every request that changes something.
- Another website **can't learn the token**: reading the dashboard page from another origin is
  exactly what the same-origin policy forbids.
- A custom header also forces a browser "preflight" check for cross-site requests. Switchboard never
  approves preflights, because it sends no CORS headers, so the request isn't sent at all.
- Tokens are compared with `secrets.compare_digest` (constant time), so the token can't be guessed
  a character at a time by measuring response times.
- The token lives only in server memory and changes on every restart. Nothing is written to disk.

Every endpoint that starts, stops or writes anything uses the `require_auth` dependency
(`switchboard/api.py`).

### 3. A website connects to a terminal directly (cross-site WebSocket hijacking)
**Attack:** this is the dangerous one. **Browsers don't apply CORS or preflights to WebSockets.**
Any page can open `ws://127.0.0.1:8765/api/terminals/<id>/ws`, and if the server accepted it, the
page could read your terminal and type commands into Claude, including answering "yes" to its
permission prompts.

**Defense: token *and* Origin check, before the connection is accepted.**
- The WebSocket must carry the token (`?token=` in the URL, because browsers can't set custom
  headers on WebSockets).
- The `Origin` header must be missing or exactly `http://<the host the browser connected to>`.
  Browsers always set `Origin` on WebSockets and page scripts **cannot forge it**, so a connection
  started by `evil.example` says `Origin: http://evil.example` and gets refused.
- Both checks happen *before* `accept()`, so a refused connection fails at the handshake (HTTP 403)
  and never sees a byte of terminal output.
- Terminal ids are random UUIDs, as a further obstacle, but the token and Origin check don't rely on them being secret.

The same Origin check also applies to the token-protected HTTP requests (defense in depth).

### 4. A website reads your sessions via DNS rebinding
**Attack:** the attacker controls `evil.example`. You open it, and then they change its DNS record
to point at `127.0.0.1`. Now the browser thinks `http://evil.example:8765` is the *same site* as
the page, so the same-origin policy no longer protects you. The page can read `/api/sessions`
(your project names and recent messages), and even read the dashboard page and take the token.

**Defense: a Host header allowlist.** Even after rebinding, the browser still sends
`Host: evil.example:8765`. Starlette's `TrustedHostMiddleware` rejects every request whose Host isn't
`127.0.0.1` or `localhost` with **400 Bad Request**, before any route runs. The page and the token
are never served under a foreign name.

### 5. A website frames the dashboard (clickjacking)
**Attack:** a page embeds the dashboard in an invisible `<iframe>` over its own content ("click
here to claim your prize"), so your clicks land on Resume or + Claude and your typing goes into a
terminal. The real dashboard page carries the real token, so the token check alone wouldn't help.

**Defense: anti-framing headers on every response** (`SecurityHeadersMiddleware` in `api.py`):
- `Content-Security-Policy: frame-ancestors 'none'` and `X-Frame-Options: DENY`: browsers refuse
  to show the dashboard inside any other page.
- `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer` as general hardening.

### 6. A valid request that tries to run something else (command injection)
**Attack:** a request that gets past the checks above, or a bug in the page, tries to launch an
arbitrary program, add flags such as `--dangerously-skip-permissions`, or smuggle shell syntax
(`; rm -rf ~`) through the session id or folder.

**Defense: the server builds every command itself** (`switchboard/launch.py`):
- **Allowlist:** only `claude` and `codex` can be started, in three modes (`new`, `resume`, `fork`), each
  mapped to a fixed argument list. The client never supplies arguments.
- **No shell.** Programs are started directly with an argument list, so `;`, `|`, `$()` and the like are
  just characters. (On Windows, npm's `.cmd` wrappers need `cmd /c`; the arguments are still fixed
  and quoted with `subprocess.list2cmdline`.)
- **Session ids must be UUIDs** (strict regex), so nothing else can ride along in that field.
- **For resume and fork, the folder comes from Switchboard's own session index**, never from the
  request. A forged request can't point a resumed session at a different folder.
- New sessions may only start in a folder that already exists.
- Variables that Claude Code sets for its own child processes (`CLAUDECODE`, `CLAUDE_CODE_ENTRYPOINT`) are
  removed from the environment, so a launched CLI doesn't behave as if it were nested inside another.

### 7. Corrupting a session's history
**Risk:** a session already open in another terminal gets resumed, so two processes write to one
transcript.

**Defense:** resuming a session that's active or idle elsewhere returns **409 Conflict**, and the UI
offers **Fork** instead, which starts a new session id and leaves the original untouched.

### 8. Abusing the terminal channel itself
- Terminal input must be JSON of a known shape (`{"type": "input", "data": <string>}` or
  `{"type": "resize", ...}`); anything else is ignored.
- Resize values are checked (1–999); request bodies are validated with Pydantic (rows 5–500, cols 20–500).
- Scrollback kept for each terminal is capped at 512 KB, so a noisy process can't fill memory.

---

## Defense layers at a glance

```
browser on evil.example ──► 127.0.0.1:8765
        │
        ├─ [1] bound to loopback only ............ other machines can't connect
        ├─ [4] Host allowlist .................... DNS rebinding → 400
        ├─ [5] anti-framing headers .............. can't be put in an iframe
        ├─ [2] token required to change anything . forged requests → 403
        ├─ [3] Origin check (HTTP + WebSocket) ... cross-site sockets → 403 at handshake
        └─ [6] fixed command allowlist, no shell . even valid requests can only run
                                                   claude/codex resume|fork|new
```

| Endpoint | Host check | Token | Origin check |
|---|---|---|---|
| `GET /` (page, contains the token) | ✅ | — | (protected by same-origin policy + framing headers) |
| `GET /api/sessions`, `/api/events`, `/api/tools`, `/api/terminals`, `/api/context` | ✅ | — | read-only; other origins can't read replies (no CORS) |
| `GET /api/context/file` (a project's notes) | ✅ | ✅ | ✅ |
| `GET /api/briefing` (progress.md summaries + git state of known projects) | ✅ | ✅ | ✅ |
| `POST /api/open-folder` (show a project folder in Finder/Explorer; known session folders only) | ✅ | ✅ | ✅ |
| `POST /api/terminals` | ✅ | ✅ | ✅ |
| `DELETE /api/terminals/{id}` | ✅ | ✅ | ✅ |
| `WS /api/terminals/{id}/ws` | ✅ | ✅ (query) | ✅ |

---

## Data handling
- **Read-only on the tools' data.** `~/.claude` and `~/.codex` are only read. The Codex SQLite index is
  opened with `mode=ro`. Switchboard never reads the `.key` files in `~/.claude/sessions`.
- **No outside network calls.** There are no analytics and no CDN: xterm.js is shipped in `static/vendor/`
  (version-pinned, checked against npm's integrity hashes when added).
- **Own data:** a parse cache in your user app-data folder (`~/Library/Application Support/Switchboard`
  on macOS, `%LOCALAPPDATA%\Switchboard` on Windows). It holds summaries of your sessions (titles, last
  messages), so treat it with the same care as the transcripts themselves. Deleting it is always safe.
- **Project notes panel** (`context.py`). Reading files by request is the classic path-traversal risk, so it is narrow:
  the folder must be exactly the working folder of a session Switchboard already found (anything else is 404), the name must
  be one of five fixed names (`progress.md`, `CLAUDE.md`, `AGENTS.md`, `README.md`, `changes.md`; anything else, including
  `..`, is 400), a symlink that leads outside the project is ignored, and files over 512 KB aren't read. It needs the token,
  like the write endpoints. The files are treated as untrusted when rendered: raw HTML is shown as text, links are limited to
  http(s)/mailto/#, and images are shown as their alt text, so a README badge can't make the browser call out.
- **Terminal output** stays in server memory (scrollback) and disappears when the server stops.

---

## What Switchboard does not protect against
Being clear about these is part of the design:
- **Malware already running as you.** Any local program can fetch the dashboard page and read the
  token, but it could equally run `claude` itself or read your files directly. Switchboard grants it
  nothing new. Operating systems don't separate programs run by the same user.
- **Malicious browser extensions** with "read all sites" permission can read the dashboard page
  like any other page.
- **Other users on a shared computer** can connect to `127.0.0.1`. They still need the token, which
  only appears in the page, so they can't control terminals, but they could read the session list.
  Switchboard is designed for single-user machines.
- **What the AI tools do.** Inside a terminal, `claude` and `codex` behave exactly as in any other
  terminal, with their own permission prompts and settings. Switchboard doesn't loosen or tighten them.
- **Traffic is plain HTTP.** It never leaves the machine (loopback), so there's no network to eavesdrop on.
- The token appears in the WebSocket URL, so it can show up in the server's own console log, on your machine only.
  It changes every run.

---

## How the protections are tested
Automated tests (`pytest`) exercise each rejection, so a future change can't quietly remove one:

| Test | What it proves |
|---|---|
| `test_core.py::test_api_lists_sessions_and_rejects_foreign_hosts` | A foreign `Host` gets 400 (DNS rebinding). |
| `test_core.py::test_every_response_forbids_framing` | Every response, including rejections, has the anti-framing headers and no CORS. |
| `test_api_terminals.py::test_page_embeds_token` | The page carries the per-run token. |
| `test_api_terminals.py::test_create_requires_token_and_same_origin` | No token, a wrong token, or a foreign Origin → 403. |
| `test_api_terminals.py::test_websocket_requires_token_and_same_origin` | The same for WebSockets, refused at the handshake. |
| `test_api_terminals.py::test_resume_closed_session_uses_session_folder_and_reuses_terminal` | The folder comes from the index, not the request. |
| `test_api_terminals.py::test_resume_open_session_is_blocked_but_fork_works` | 409 for open sessions; Fork works. |
| `test_context.py::test_api_file_rules` | Notes: no token or foreign Origin → 403, unknown folder → 404, unlisted name or `..` → 400. |
| `test_context.py::test_raw_html_is_escaped_and_unsafe_links_dropped` | Notes render scripts as text, drop `javascript:`/`file:` links, and don't load images. |
| `test_context.py::test_symlink_leaving_the_project_is_ignored` | A `progress.md` symlinked to a file outside the project isn't served. |
| `test_context.py::test_open_folder_only_for_known_projects` | Open-folder needs the token and same Origin, and refuses folders no session ran in. |
| `test_launch.py::test_build_rejects_bad_input` | Unknown tools/modes and non-UUID session ids are refused. |
| `test_launch.py::test_child_env_strips_parent_claude_markers` | The child environment is cleaned. |

They were also checked by hand against the live server with the real `claude` CLI (see `progress.md`, Session 3).

---

## Rules for contributors
1. Any new endpoint that **starts, stops or writes anything** must use `Depends(require_auth)`.
   WebSocket handlers must check the token and Origin themselves, **before** `accept()`.
2. **Never** add CORS headers, a wildcard Host, or a `--host 0.0.0.0` option without a full
   security review.
3. All commands are built in `launch.py`. Never pass client-supplied strings as arguments, and never use `shell=True`.
4. Data the client sends about a known session (its folder, its tool) is never trusted: look it up in the store.
5. Add a test for every new rejection path.
6. No third-party scripts and no CDNs. Vendor files under `static/vendor/` are pinned and checked against
   their integrity hashes before they're added.

---

## Reporting a vulnerability
Please **don't open a public issue** for security problems. Use GitHub's private
**"Report a vulnerability"** button on the repository's **Security** tab. Include steps to reproduce and
the affected version or commit.
