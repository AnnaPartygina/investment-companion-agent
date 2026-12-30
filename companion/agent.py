"""The agent: its configuration and a conversation session that any interface can drive.

An interface (console, Telegram bot) creates a CompanionSession and passes callbacks:
- ask_user(question) -> answer   shows a portfolio.Question (e.g. "save these changes?") and returns the answer
- on_text(text)                  the agent wrote something
- on_activity(description)       the agent is using a tool ("шукаю: …"), so long research doesn't look frozen
- on_error(message)              something went wrong
- on_thinking()                  the agent started working on a message (optional)
"""

from collections.abc import Awaitable, Callable
from datetime import date
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

from companion import data_tools, portfolio
from companion.config import BRIEFINGS, PROJECT_ROOT, PROMPTS, model_name

WEB_TOOLS = ["WebSearch", "WebFetch"]

# Briefing periods: what the user can ask for → (period for the agent, file name suffix)
BRIEFING_PERIODS = {
    "week": ("one week (the last 7 days)", ""),
    "тиждень": ("one week (the last 7 days)", ""),
    "month": ("one month (the last 30 days)", "-month"),
    "місяць": ("one month (the last 30 days)", "-month"),
}

AskUser = Callable[[portfolio.Question], Awaitable[str]]
Notify = Callable[[str], Awaitable[None]]


# ---------- prompts ----------

def read_prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def build_system_prompt() -> str:
    """The agent's instructions plus its reference knowledge (the asset guide)."""
    return f"{read_prompt('system.md')}\n\n---\n\n{read_prompt('assets.md')}"


def build_kickoff() -> str:
    """Hidden first message: today's date and the portfolio file. The user never sees it."""
    content = portfolio.read()
    state = "has holdings" if portfolio.has_holdings(content) else "has NO holdings yet"
    return (
        f"[Start of the conversation. Today is {date.today():%Y-%m-%d}. "
        "The user has just read the introduction; do not repeat it. "
        f"The portfolio file {state}. Its current content:\n\n{content}\n\n"
        "Start the conversation as your instructions say.]"
    )


def build_quiet_preface() -> str:
    """Context for a conversation that starts with the user's own request (no greeting).
    Sent together with the user's first message."""
    content = portfolio.read()
    return (
        f"[Start of the conversation. Today is {date.today():%Y-%m-%d}. "
        f"The user's portfolio file, for context:\n\n{content}\n\n"
        "The user's first message follows. Answer it directly: no greeting, no portfolio summary.]"
    )


def build_briefing_request(period: str = "week") -> str:
    """The briefing module, loaded only when a briefing is requested."""
    period_text = BRIEFING_PERIODS[period][0]
    return (f"[The user asked for a briefing. Today is {date.today():%Y-%m-%d}. Period: {period_text}.]\n\n"
            f"{read_prompt('briefing.md')}")


# ---------- agent configuration ----------

def build_options(ask_user: AskUser) -> ClaudeAgentOptions:
    """Everything that defines the agent's behaviour lives here and in prompts/."""
    return ClaudeAgentOptions(
        system_prompt=build_system_prompt(),
        model=model_name(),
        tools=WEB_TOOLS,                            # the only built-in tools: web search and reading web pages
        mcp_servers={
            portfolio.SERVER_NAME: portfolio.build_server(ask_user),
            data_tools.SERVER_NAME: data_tools.build_server(),
        },
        allowed_tools=portfolio.TOOL_NAMES + data_tools.TOOL_NAMES + WEB_TOOLS,   # allowed without extra prompts
        setting_sources=[],                         # don't load Claude Code settings from this computer
        cwd=str(PROJECT_ROOT),
    )


DATA_TOOL_LABELS = {"exchange_rates": "курси НБУ", "metal_prices": "ціни металів (НБУ)",
                    "key_rate": "облікова ставка НБУ", "inflation": "інфляція",
                    "crypto_prices": "ціни криптовалют", "stock_index": "фондовий індекс"}


def describe_activity(block: ToolUseBlock) -> str | None:
    """A short description of what the agent is doing, or None if it's not worth showing."""
    name, data = block.name, block.input or {}
    if name == "WebSearch":
        return f"шукаю: {data.get('query', '')}"
    if name == "WebFetch":
        return f"читаю: {data.get('url', '')}"
    if name.endswith("read_portfolio"):
        return "читаю портфель..."
    if name.startswith(f"mcp__{data_tools.SERVER_NAME}__"):
        tool_name = name.split("__")[-1]
        details = data.get("currencies") or data.get("metals") or data.get("coins") or data.get("index") or ""
        details = ", ".join(details) if isinstance(details, list) else details
        return f"дані: {DATA_TOOL_LABELS.get(tool_name, tool_name)}{' — ' + details if details else ''}"
    return None


async def _nothing() -> None:
    return None


# ---------- a conversation ----------

class CompanionSession:
    """One conversation with the agent. The SDK keeps the conversation memory."""

    def __init__(self, ask_user: AskUser, on_text: Notify, on_activity: Notify, on_error: Notify,
                 on_thinking: Callable[[], Awaitable[None]] = _nothing) -> None:
        self.ask_user = ask_user
        self.on_text = on_text
        self.on_activity = on_activity
        self.on_error = on_error
        self.on_thinking = on_thinking
        self.client: ClaudeSDKClient | None = None
        self.cost_usd = 0.0
        self._preface: str | None = None           # context waiting to go with the first message

    async def start(self, greet: bool = True) -> None:
        """Starts a fresh conversation.

        greet=True:  the agent opens it (asks its first question or summarises the portfolio).
        greet=False: no opening message; the portfolio context goes with the user's first request,
                     which the agent answers directly (e.g. a briefing as the very first action).
        """
        await self.close()
        self.client = ClaudeSDKClient(options=build_options(self.ask_user))
        await self.client.connect()
        if greet:
            await self.ask(build_kickoff())
        else:
            self._preface = build_quiet_preface()

    async def ask(self, text: str) -> str:
        """Sends a message; reports the reply through the callbacks and returns its full text."""
        assert self.client is not None, "call start() first"
        if self._preface:
            text, self._preface = f"{self._preface}\n\n{text}", None
        await self.on_thinking()
        await self.client.query(text)

        parts: list[str] = []
        async for message in self.client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    # Text is reported as it arrives, so it appears before any confirmation question.
                    if isinstance(block, TextBlock) and block.text.strip():
                        parts.append(block.text.strip())
                        await self.on_text(block.text.strip())
                    elif isinstance(block, ToolUseBlock):
                        description = describe_activity(block)
                        if description:
                            await self.on_activity(description)
            elif isinstance(message, ResultMessage):
                self.cost_usd += message.total_cost_usd or 0.0
                if message.is_error:
                    errors = "; ".join(message.errors or []) or message.result or message.subtype
                    hint = " Check ANTHROPIC_API_KEY in your .env file." if "auth" in errors.lower() else ""
                    await self.on_error(f"{errors}{hint}")
                    return ""
        return "\n\n".join(parts)

    async def briefing(self, period: str = "week") -> Path | None:
        """Runs the briefing and saves it to briefings/<date>.md (or <date>-month.md). Returns the file."""
        text = await self.ask(build_briefing_request(period))
        if not text:
            return None
        BRIEFINGS.mkdir(exist_ok=True)
        path = BRIEFINGS / f"{date.today():%Y-%m-%d}{BRIEFING_PERIODS[period][1]}.md"
        path.write_text(text + "\n", encoding="utf-8")
        return path

    async def close(self) -> None:
        if self.client is not None:
            await self.client.disconnect()
            self.client = None
