"""Console interface: talk to the investment companion in the terminal.

Run (from the project folder):  python -m interfaces.console
"""

import asyncio
import os
import queue
import sys
import threading

from companion import portfolio
from companion.agent import BRIEFING_PERIODS, CompanionSession, read_prompt
from companion.config import PROJECT_ROOT, load_settings, model_name

GRAY, CYAN, GREEN, RED, BOLD, RESET = "\033[90m", "\033[96m", "\033[92m", "\033[91m", "\033[1m", "\033[0m"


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


class ConsoleOutput:
    """Callbacks that show the agent's output in the terminal."""

    def __init__(self, reader: InputReader) -> None:
        self.reader = reader
        self.label_shown = False

    async def ask_user(self, question: portfolio.Question) -> str:
        """Shows a question from the agent's tools: removed lines in red, added in green."""
        print(f"\n{BOLD}{question.title}:{RESET} {question.summary}")
        for kind, line in question.changes:
            print(f"{RED}  − прибрати: {line}{RESET}" if kind == "-" else f"{GREEN}  + додати:   {line}{RESET}")
        answer = await self.reader.read_message(f"{CYAN}{question.prompt} ({'/'.join(question.options)}): {RESET}")
        print()
        return answer or ""

    async def on_thinking(self) -> None:
        self.label_shown = False
        print(f"{GRAY}(думаю...){RESET}", flush=True)

    async def on_text(self, text: str) -> None:
        prefix = "" if self.label_shown else f"{GREEN}Помічник:{RESET} "
        print(prefix + text + "\n", flush=True)
        self.label_shown = True

    async def on_activity(self, description: str) -> None:
        print(f"{GRAY}({description}){RESET}", flush=True)

    async def on_error(self, message: str) -> None:
        print(f"{RED}Помилка: {message}{RESET}\n", flush=True)


async def main() -> int:
    if problem := load_settings():
        print(f"{RED}{problem}{RESET}")
        return 1

    portfolio.ensure_exists()
    print(f"{GRAY}(model: {model_name() or 'default'}){RESET}\n")
    print(read_prompt("intro.md").rstrip() + "\n")

    reader = InputReader()
    out = ConsoleOutput(reader)
    session = CompanionSession(ask_user=out.ask_user, on_text=out.on_text, on_activity=out.on_activity,
                               on_error=out.on_error, on_thinking=out.on_thinking)
    try:
        await session.start()
        while True:
            text = await reader.read_message(f"{CYAN}Ви:{RESET} ")
            if text is None:
                break
            if not text:
                continue
            command = text.lower().split()[0]
            if command == "/exit":
                break
            if command == "/portfolio":
                print(f"{GRAY}{portfolio.PORTFOLIO_FILE.name}:{RESET}\n" + portfolio.read().rstrip() + "\n")
                continue
            if command == "/briefing":
                words = text.lower().split()
                period = words[1] if len(words) > 1 else "week"
                if period not in BRIEFING_PERIODS:
                    print(f"{GRAY}(можна: /briefing або /briefing month){RESET}\n")
                    continue
                if path := await session.briefing(period):
                    print(f"{GRAY}(брифінг збережено: {path.relative_to(PROJECT_ROOT)}){RESET}\n")
                continue
            if command == "/reset":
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
