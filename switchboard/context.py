"""Project context: find a project's notes (progress.md, CLAUDE.md, ...) and render them safely.

Only a fixed list of file names, only in folders the dashboard already knows as session working
folders (the API checks that), and never through a symlink that leads outside the project.
Rendering treats the files as untrusted: raw HTML is shown as text, links are limited to
http(s)/mailto/#anchors, and images become their alt text (loading them would be an outside
network call, e.g. README badges).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml

# Display order: where the project stands first, then agent instructions, then the rest.
CONTEXT_FILES = ("progress.md", "CLAUDE.md", "AGENTS.md", "README.md", "changes.md")
MAX_BYTES = 512 * 1024
_SAFE_SCHEMES = ("http://", "https://", "mailto:", "#")
# "- [ ] item" / "- [x] item" (GitHub task lists, used by progress.md's Open items).
_TASK = re.compile(r"<li>(\s*<p>)?\[([ xX])\] ")


class ContextError(Exception):
    """The requested file isn't one of CONTEXT_FILES, or isn't safely readable."""


def _validate_link(url: str) -> bool:
    return url.strip().lower().startswith(_SAFE_SCHEMES)


def _make_renderer() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False})
    md.enable(["table", "strikethrough"])
    md.validateLink = _validate_link

    def image_as_text(_renderer, tokens, idx, options, env):
        alt = md.renderer.renderInlineAsText(tokens[idx].children or [], options, env)
        return f'<span class="img-alt">[image: {escapeHtml(alt)}]</span>'

    md.add_render_rule("image", image_as_text)
    return md


_md = _make_renderer()


def _entries(project: Path) -> dict[str, Path]:
    """Map each CONTEXT_FILES name to the real file in `project` (case-insensitive match)."""
    wanted = {name.lower(): name for name in CONTEXT_FILES}
    found: dict[str, Path] = {}
    try:
        children = list(project.iterdir())
    except OSError:
        return found
    for child in sorted(children):
        canonical = wanted.get(child.name.lower())
        if canonical and canonical not in found and _inside(project, child) and child.is_file():
            found[canonical] = child
    return found


def _inside(project: Path, path: Path) -> bool:
    """True if `path` (after following symlinks) is still inside `project`."""
    try:
        return path.resolve().is_relative_to(project.resolve())
    except OSError:
        return False


def _task_box(m: re.Match) -> str:
    done = m.group(2) != " "
    box = '<span class="task-box" aria-hidden="true">' + ("☑" if done else "☐") + "</span> "
    return f'<li class="task{" done" if done else ""}">{m.group(1) or ""}{box}'


def list_files(project: Path) -> list[str]:
    """The CONTEXT_FILES present in `project`, in display order."""
    found = _entries(project)
    return [name for name in CONTEXT_FILES if name in found]


def read_file(project: Path, name: str) -> dict[str, Any]:
    """Render one context file.

    Raises ContextError for names not on the list, FileNotFoundError if the file is absent.
    """
    if name not in CONTEXT_FILES:
        raise ContextError(f"Not a context file: {name!r}")
    path = _entries(project).get(name)
    if path is None:
        raise FileNotFoundError(name)
    stat = path.stat()
    result: dict[str, Any] = {"name": name, "mtime": stat.st_mtime, "size": stat.st_size}
    if stat.st_size > MAX_BYTES:
        result["html"] = None
        result["too_large"] = True
        return result
    text = path.read_text(encoding="utf-8", errors="replace")
    result["html"] = _TASK.sub(_task_box, _md.render(text))
    result["too_large"] = False
    return result
