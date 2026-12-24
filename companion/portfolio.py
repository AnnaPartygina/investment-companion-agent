"""The portfolio file (my-portfolio.md): the agent's memory, owned by the user.

The agent can read it at any time. It can change it only through update_portfolio,
which shows the user exactly what would change and saves only after they confirm.
"""

import difflib
import os
from collections.abc import Awaitable, Callable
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

GRAY, GREEN, RED, BOLD, RESET = "\033[90m", "\033[92m", "\033[91m", "\033[1m", "\033[0m"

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


def colored_diff(old: str, new: str) -> str:
    """Shows only the changed lines: removed in red, added in green."""
    lines = []
    for line in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0):
        if line.startswith(("---", "+++", "@@")) or not line[1:].strip():
            continue                          # skip headers and blank-line-only changes
        if line.startswith("-"):
            lines.append(f"{RED}  − прибрати: {line[1:].strip()}{RESET}")
        elif line.startswith("+"):
            lines.append(f"{GREEN}  + додати:   {line[1:].strip()}{RESET}")
    return "\n".join(lines)


def _text(result: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": result}]}


def build_server(ask_user: Callable[[str], Awaitable[str]]):
    """Creates the portfolio tools. `ask_user` asks a question in the console and returns the answer."""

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
        "user's language. The user sees the difference and decides; the result tells you whether it was saved.",
        {"new_content": str, "summary": str},
    )
    async def update_portfolio(args: dict[str, Any]) -> dict[str, Any]:
        old = read()
        new = args["new_content"].rstrip() + "\n"
        if new == old:
            return _text("No changes: the file already has this content.")

        print(f"\n{BOLD}Пропоную оновити my-portfolio.md:{RESET} {args.get('summary', '')}")
        print(colored_diff(old, new))
        answer = (await ask_user("Зберегти ці зміни? (так/ні): ")).strip()

        if answer.lower() in YES_ANSWERS:
            PORTFOLIO_FILE.write_text(new, encoding="utf-8")
            print(f"{GRAY}(збережено){RESET}\n")
            return _text("Saved. The file now has the new content.")

        print(f"{GRAY}(не збережено){RESET}\n")
        if not answer or answer.lower() in NO_ANSWERS:
            return _text("The user declined. Nothing was saved. Ask what they would like to correct.")
        # The user wrote something else (e.g. a question): pass it on so it is not lost.
        return _text(
            f"Not saved. Instead of yes/no, the user wrote: «{answer}». "
            "Respond to that first. Propose the change again later only if it still makes sense."
        )

    return create_sdk_mcp_server(name=SERVER_NAME, tools=[read_portfolio, update_portfolio])
