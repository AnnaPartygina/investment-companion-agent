"""Helpers for the Telegram interface: formatting, splitting long messages, settings.

Pure functions (no network), so they are covered by unit tests.
"""

import html
import re

from companion.portfolio import Question

TELEGRAM_LIMIT = 4096   # Telegram's maximum message length
CHUNK_LIMIT = 3500      # raw text per message, leaving room for formatting tags


# ---------- Markdown → Telegram HTML ----------

_SEPARATOR_ROW = re.compile(r"^\|?(\s*:?-{2,}:?\s*\|)+\s*:?-*:?\s*\|?$")


def _table_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _format_table(rows: list[str]) -> str:
    """A Markdown table as aligned monospace text (Telegram has no tables)."""
    cells = [_table_cells(r) for r in rows if not _SEPARATOR_ROW.match(r.strip())]
    cells = [[re.sub(r"\*\*(.+?)\*\*", r"\1", c) for c in row] for row in cells]   # no bold inside <pre>
    width = max(len(row) for row in cells)
    cells = [row + [""] * (width - len(row)) for row in cells]
    widths = [max(len(row[i]) for row in cells) for i in range(width)]
    lines = ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip() for row in cells]
    return "<pre>" + html.escape("\n".join(lines), quote=False) + "</pre>"


def _inline(text: str) -> str:
    """Bold, italic, inline code and links within one line."""
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                  lambda m: f'<a href="{m.group(2).replace(chr(34), "%22")}">{m.group(1)}</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?![\s*])(.+?)(?<![\s*])\*(?![\w*])", r"<i>\1</i>", text)
    return text


def markdown_to_telegram_html(markdown: str) -> str:
    """Converts the agent's Markdown into the HTML subset Telegram supports."""
    out: list[str] = []
    lines = markdown.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):                       # code block
            block, i = [], i + 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            out.append("<pre>" + html.escape("\n".join(block), quote=False) + "</pre>")
            i += 1
            continue
        if stripped.startswith("|"):                         # table
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(_format_table(rows))
            continue
        if heading := re.match(r"^\s*#{1,6}\s+(.*)$", line):
            out.append(f"<b>{_inline(heading.group(1))}</b>")
        elif bullet := re.match(r"^(\s*)[-*]\s+(.*)$", line):
            out.append(f"{bullet.group(1)}• {_inline(bullet.group(2))}")
        elif re.fullmatch(r"\s*(-{3,}|\*{3,})\s*", line):    # horizontal rule
            out.append("")
        else:
            out.append(_inline(line))
        i += 1
    return "\n".join(out)


# ---------- splitting long messages ----------

def _blocks(markdown: str) -> list[str]:
    """Paragraphs, keeping code blocks and tables in one piece."""
    blocks, current, in_code = [], [], False
    for line in markdown.split("\n"):
        if line.strip().startswith("```"):
            in_code = not in_code
        is_break = not line.strip() and not in_code
        if is_break:
            if current:
                blocks.append("\n".join(current))
                current = []
        else:
            current.append(line)
    if current:
        blocks.append("\n".join(current))
    return blocks


def _hard_split(text: str, limit: int) -> list[str]:
    parts, current = [], ""
    for line in text.split("\n"):
        while len(line) > limit:                             # a single very long line
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:limit])
            line = line[limit:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit:
            parts.append(current)
            current = line
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def split_markdown(markdown: str, limit: int = CHUNK_LIMIT) -> list[str]:
    """Splits text into messages under `limit` characters, at paragraph boundaries where possible."""
    chunks, current = [], ""
    for block in _blocks(markdown):
        pieces = [block] if len(block) <= limit else _hard_split(block, limit)
        for piece in pieces:
            candidate = f"{current}\n\n{piece}" if current else piece
            if len(candidate) > limit:
                chunks.append(current)
                current = piece
            else:
                current = candidate
    if current:
        chunks.append(current)
    return [c for c in chunks if c.strip()]


# ---------- questions and settings ----------

MAX_CHANGE_LINES = 10


def readable_line(line: str) -> str:
    """A changed line of the portfolio file in plain words: table rows without the | separators."""
    line = line.strip()
    if line.startswith("|"):
        return " · ".join(cell for cell in _table_cells(line) if cell)
    return re.sub(r"^[-*]\s+", "", line)


def question_to_html(question: Question) -> str:
    """A question from the agent's tools (e.g. "save these changes?") as a Telegram message:
    a bold title, the agent's summary, the exact changes in plain words, then the question."""
    parts = [f"<b>{html.escape(question.title, quote=False)}</b>"]
    if question.summary:
        parts.append(html.escape(question.summary, quote=False))
    if question.changes:
        shown = question.changes[:MAX_CHANGE_LINES]
        lines = [("➖ " if kind == "-" else "➕ ") + readable_line(line) for kind, line in shown]
        if len(question.changes) > MAX_CHANGE_LINES:
            lines.append(f"… і ще {len(question.changes) - MAX_CHANGE_LINES}")
        parts.append("\n" + html.escape("\n".join(lines), quote=False))
    parts.append("\n" + html.escape(question.prompt, quote=False))
    return "\n".join(parts)


def parse_allowed_users(value: str | None) -> set[int]:
    """'123, 456' → {123, 456}. Invalid entries are ignored."""
    users = set()
    for item in (value or "").replace(";", ",").split(","):
        item = item.strip()
        if item.lstrip("-").isdigit():
            users.add(int(item))
    return users
