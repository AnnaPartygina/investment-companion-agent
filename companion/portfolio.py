"""The portfolio file (my-portfolio.md): the agent's memory, owned by the user.

The agent can read it at any time. It can change it only through update_portfolio,
which shows the user exactly what would change and saves only after they confirm.
"""

import difflib
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from claude_agent_sdk import create_sdk_mcp_server, tool

from companion.config import PROJECT_ROOT, PROMPTS
# The portfolio file to use. Set PORTFOLIO_FILE to try the app with another file,
# e.g. PORTFOLIO_FILE=examples/my-portfolio.example.md python -m interfaces.console
PORTFOLIO_FILE = Path(os.getenv("PORTFOLIO_FILE") or PROJECT_ROOT / "my-portfolio.md")
TEMPLATE_FILE = PROMPTS / "portfolio_template.md"

SERVER_NAME = "portfolio"
TOOL_NAMES = [f"mcp__{SERVER_NAME}__read_portfolio", f"mcp__{SERVER_NAME}__update_portfolio"]



@dataclass
class Question:
    """A question the agent's tools ask the user. Each interface shows it its own way
    (coloured lines in the console, a message with buttons in Telegram)."""
    title: str                                        # e.g. "Пропоную оновити портфель"
    summary: str = ""                                 # the agent's one-line description of the change
    changes: list[tuple[str, str]] = field(default_factory=list)   # ("-", removed line) / ("+", added line)
    prompt: str = "Зберегти ці зміни?"
    options: tuple[str, str] = ("так", "ні")

YES_ANSWERS = {"так", "т", "yes", "y", "+", "ок", "ok", "да", "зберегти", "зберігай"}
NO_ANSWERS = {"ні", "н", "no", "n", "-", "не треба", "не зберігай"}


def ensure_exists() -> None:
    """Creates my-portfolio.md from the template the first time the app runs."""
    if not PORTFOLIO_FILE.exists():
        PORTFOLIO_FILE.write_text(TEMPLATE_FILE.read_text(encoding="utf-8"), encoding="utf-8")


def read() -> str:
    ensure_exists()
    return PORTFOLIO_FILE.read_text(encoding="utf-8")


def has_holdings(text: str) -> bool:
    """True if the Holdings table has at least one filled-in row."""
    in_holdings = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_holdings = line.strip().lower() == "## holdings"
            continue
        if in_holdings and line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            is_header = cells and cells[0].lower() == "instrument"
            is_separator = all(set(c) <= set("-: ") for c in cells)
            if not is_header and not is_separator and any(cells):
                return True
    return False


def diff_lines(old: str, new: str) -> list[tuple[str, str]]:
    """Only the changed lines: ("-", removed) and ("+", added); blank-line-only changes are skipped."""
    changes = []
    for line in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0):
        if line.startswith(("---", "+++", "@@")) or not line[1:].strip():
            continue
        if line[0] in "-+":
            changes.append((line[0], line[1:].strip()))
    return changes


def _text(result: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": result}]}


def build_server(ask_user: Callable[[Question], Awaitable[str]]):
    """Creates the portfolio tools. `ask_user` shows a Question to the user and returns their answer."""

    @tool(
        "read_portfolio",
        "Read the current content of the user's portfolio file (my-portfolio.md). "
        "Use it when you need the latest version, e.g. if the user may have edited the file.",
        {},
    )
    async def read_portfolio(args: dict[str, Any]) -> dict[str, Any]:
        return _text(read())

    @tool(
        "update_portfolio",
        "Propose a change to the user's portfolio file. Pass the COMPLETE new file content "
        "(keep the structure and the user's wording) and a one-line summary of the change in the "
        "user's language, in plain words about their investments (e.g. «Додати готівку 1 000 EUR»), "
        "never naming files, tables or sections. "
        "The user sees the difference and decides; the result tells you whether it was saved.",
        {"new_content": str, "summary": str},
    )
    async def update_portfolio(args: dict[str, Any]) -> dict[str, Any]:
        old = read()
        new = args["new_content"].rstrip() + "\n"
        if new == old:
            return _text("No changes: the file already has this content.")

        question = Question(title="Пропоную оновити портфель", summary=args.get("summary", ""),
                            changes=diff_lines(old, new))
        answer = (await ask_user(question)).strip()

        if answer.lower() in YES_ANSWERS:
            PORTFOLIO_FILE.write_text(new, encoding="utf-8")
            return _text("Saved. The file now has the new content. Tell the user briefly that it is saved.")

        if not answer or answer.lower() in NO_ANSWERS:
            return _text("The user declined. Nothing was saved. Ask what they would like to correct.")
        # The user wrote something else (e.g. a question): pass it on so it is not lost.
        return _text(
            f"Not saved. Instead of yes/no, the user wrote: «{answer}». "
            "Respond to that first. Propose the change again later only if it still makes sense."
        )

    return create_sdk_mcp_server(name=SERVER_NAME, tools=[read_portfolio, update_portfolio])
