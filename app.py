"""Investment companion — console app built on the Claude Agent SDK.

Run:  python app.py
"""

import asyncio
import os
import queue
import sys
import threading
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

import data_tools
import portfolio

ROOT = Path(__file__).parent
PROMPTS = ROOT / "prompts"
BRIEFINGS = ROOT / "briefings"
WEB_TOOLS = ["WebSearch", "WebFetch"]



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

GRAY, CYAN, GREEN, RED, RESET = "\033[90m", "\033[96m", "\033[92m", "\033[91m", "\033[0m"


def build_system_prompt() -> str:
    """The agent's instructions plus its reference knowledge (the asset guide)."""
    instructions = (PROMPTS / "system.md").read_text(encoding="utf-8")
    assets = (PROMPTS / "assets.md").read_text(encoding="utf-8")
    return f"{instructions}\n\n---\n\n{assets}"


# Briefing periods: what the user can type after /briefing → (period for the agent, file name suffix)
BRIEFING_PERIODS = {
    "week": ("one week (the last 7 days)", ""),
    "тиждень": ("one week (the last 7 days)", ""),
    "month": ("one month (the last 30 days)", "-month"),
    "місяць": ("one month (the last 30 days)", "-month"),
}


def build_briefing_request(period: str = "week") -> str:
    """The briefing module, loaded only when a briefing is requested."""
    task = (PROMPTS / "briefing.md").read_text(encoding="utf-8")
    period_text = BRIEFING_PERIODS[period][0]
    return f"[The user asked for a briefing. Today is {date.today():%Y-%m-%d}. Period: {period_text}.]\n\n{task}"


def build_options(ask_user) -> ClaudeAgentOptions:
    """Everything that defines our agent's behaviour lives here and in prompts/."""
    return ClaudeAgentOptions(
        system_prompt=build_system_prompt(),
        model=os.getenv("AGENT_MODEL") or None,
        tools=WEB_TOOLS,                            # built-in tools: web search and reading web pages
        mcp_servers={
            portfolio.SERVER_NAME: portfolio.build_server(ask_user),
            data_tools.SERVER_NAME: data_tools.build_server(),
        },
        allowed_tools=portfolio.TOOL_NAMES + data_tools.TOOL_NAMES + WEB_TOOLS,   # allowed without extra prompts
        setting_sources=[],                         # don't load Claude Code settings from this computer
        cwd=str(ROOT),
    )



def show_activity(block: ToolUseBlock) -> None:
    """Shows what the agent is doing, so longer research doesn't look frozen."""
    name, data = block.name, block.input or {}
    if name == "WebSearch":
        print(f"{GRAY}(шукаю: {data.get('query', '')}){RESET}", flush=True)
    elif name == "WebFetch":
        print(f"{GRAY}(читаю: {data.get('url', '')}){RESET}", flush=True)
    elif name.endswith("read_portfolio"):
        print(f"{GRAY}(читаю my-portfolio.md...){RESET}", flush=True)
    elif name.startswith(f"mcp__{data_tools.SERVER_NAME}__"):
        labels = {"exchange_rates": "курси НБУ", "metal_prices": "ціни металів (НБУ)",
                  "key_rate": "облікова ставка НБУ", "inflation": "інфляція",
                  "crypto_prices": "ціни криптовалют", "stock_index": "фондовий індекс"}
        tool_name = name.split("__")[-1]
        details = data.get("currencies") or data.get("metals") or data.get("coins") or data.get("index") or ""
        details = ", ".join(details) if isinstance(details, list) else details
        print(f"{GRAY}(дані: {labels.get(tool_name, tool_name)}{' — ' + details if details else ''}){RESET}", flush=True)


class InputReader:
    """Reads the user's input so that one answer always becomes one message.

    - Lines that arrive together (a pasted multi-line answer) become one message.
    - Text typed while the agent was answering is not sent on its own: it is shown
      and held, and the user presses Enter to send it or adds more first.
    """

    PASTE_WINDOW_SECONDS = 0.2

    def __init__(self) -> None:
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._ended = False
        threading.Thread(target=self._read_forever, daemon=True).start()

    def _read_forever(self) -> None:
        while True:
            line = sys.stdin.readline()
            if not line:                      # end of input
                self._lines.put(None)
                return
            self._lines.put(line.rstrip("\r\n"))

    def _take_waiting(self, wait: float = 0.0) -> list[str]:
        """Takes lines that are already waiting, or that arrive within `wait` seconds."""
        taken: list[str] = []
        while True:
            try:
                line = self._lines.get(timeout=wait) if wait else self._lines.get_nowait()
            except queue.Empty:
                return taken
            if line is None:
                self._ended = True
                return taken
            taken.append(line)

    async def read_message(self, prompt: str) -> str | None:
        """Returns the next message, or None when input has ended."""
        held = [l for l in self._take_waiting() if l.strip()]   # typed while the agent was answering

        if len(held) == 1 and held[0].strip().startswith("/"):  # a command typed early: just run it
            print(prompt + held[0], flush=True)
            return held[0].strip()
        if held:
            shown = " / ".join(held)
            print(f"{GRAY}(Ви написали, поки я відповідав: «{shown}». "
                  f"Натисніть Enter, щоб надіслати, або допишіть.){RESET}", flush=True)

        if self._ended:
            return "\n".join(held) or None

        print(prompt, end="", flush=True)
        line = await asyncio.to_thread(self._lines.get)
        if line is None:
            self._ended = True
            return "\n".join(held) or None
        lines = held + [line] + await asyncio.to_thread(self._take_waiting, self.PASTE_WINDOW_SECONDS)
        return "\n".join(l for l in lines if l.strip()).strip()


class Session:
    """One conversation with the agent. The SDK keeps the conversation memory."""

    def __init__(self, reader: InputReader) -> None:
        self.reader = reader
        self.client: ClaudeSDKClient | None = None
        self.cost_usd = 0.0

    async def ask_user(self, question: str) -> str:
        """Asks the user a question from inside a tool (e.g. before saving the portfolio file)."""
        return await self.reader.read_message(f"{CYAN}{question}{RESET}") or ""

    async def start(self) -> None:
        await self.close()
        self.client = ClaudeSDKClient(options=build_options(self.ask_user))
        await self.client.connect()
        await self.ask(build_kickoff())

    async def ask(self, text: str) -> str:
        """Sends a message, prints the reply as it arrives and returns the reply's text."""
        assert self.client is not None
        print(f"{GRAY}(думаю...){RESET}", flush=True)
        await self.client.query(text)

        label_shown = False
        parts: list[str] = []
        async for message in self.client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    # Text is printed as it arrives, so it appears before any confirmation question.
                    if isinstance(block, TextBlock) and block.text.strip():
                        prefix = "" if label_shown else f"{GREEN}Помічник:{RESET} "
                        print(prefix + block.text.strip() + "\n", flush=True)
                        parts.append(block.text.strip())
                        label_shown = True
                    elif isinstance(block, ToolUseBlock):
                        show_activity(block)
            elif isinstance(message, ResultMessage):
                self.cost_usd += message.total_cost_usd or 0.0
                if message.is_error:
                    errors = "; ".join(message.errors or []) or message.result or message.subtype
                    print(f"{RED}Помилка: {errors}{RESET}")
                    if "auth" in errors.lower():
                        print(f"{RED}Check ANTHROPIC_API_KEY in your .env file.{RESET}")
                    print()
                    return ""
        return "\n\n".join(parts)

    async def briefing(self, period: str = "week") -> None:
        """Runs the briefing and saves it to briefings/<date>.md (or <date>-month.md)."""
        text = await self.ask(build_briefing_request(period))
        if text:
            BRIEFINGS.mkdir(exist_ok=True)
            path = BRIEFINGS / f"{date.today():%Y-%m-%d}{BRIEFING_PERIODS[period][1]}.md"
            path.write_text(text + "\n", encoding="utf-8")
            print(f"{GRAY}(брифінг збережено: {path.relative_to(ROOT)}){RESET}\n")

    async def close(self) -> None:
        if self.client is not None:
            await self.client.disconnect()
            self.client = None


async def main() -> int:
    load_dotenv(ROOT / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        print(f"{RED}ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key.{RESET}")
        return 1

    portfolio.ensure_exists()
    print(f"{GRAY}(model: {os.getenv('AGENT_MODEL') or 'default'}){RESET}\n")
    print((PROMPTS / "intro.md").read_text(encoding="utf-8").rstrip() + "\n")

    reader = InputReader()
    session = Session(reader)
    try:
        await session.start()
        while True:
            text = await reader.read_message(f"{CYAN}Ви:{RESET} ")
            if text is None:
                break
            if not text:
                continue
            if text.lower() == "/exit":
                break
            if text.lower() == "/portfolio":
                print(f"{GRAY}{portfolio.PORTFOLIO_FILE.name}:{RESET}\n" + portfolio.read().rstrip() + "\n")
                continue
            if text.lower().split()[0] == "/briefing":
                words = text.lower().split()
                period = words[1] if len(words) > 1 else "week"
                if period not in BRIEFING_PERIODS:
                    print(f"{GRAY}(можна: /briefing або /briefing month){RESET}\n")
                    continue
                await session.briefing(period)
                continue
            if text.lower() == "/reset":
                print(f"{GRAY}(розмову почато спочатку){RESET}\n")
                await session.start()
                continue
            await session.ask(text)
    finally:
        await session.close()
        print(f"{GRAY}(вартість сесії: ${session.cost_usd:.4f}){RESET}")
    return 0


if __name__ == "__main__":
    # Ukrainian text and colours in the Windows console.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    if os.name == "nt":
        os.system("")  # enables colour codes in older Windows consoles
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        pass
