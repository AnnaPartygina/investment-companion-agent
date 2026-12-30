"""Telegram bot flows, tested with a simulated Telegram and a simulated agent (no network, free).

Run:  python -m tests.bot_tests   (also run as part of tests.unit_tests)
"""

import asyncio
import os
import tempfile
from pathlib import Path

import companion.agent as agent
from companion import portfolio
from interfaces import telegram_bot as tb

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, condition: bool) -> None:
    (PASSED if condition else FAILED).append(name)
    print(("  ✅ " if condition else "  ❌ ") + name)


# ---------- a simulated Telegram ----------

class FakeMessage:
    def __init__(self, bot, text, reply_markup=None):
        self.bot, self.text, self.reply_markup, self.deleted = bot, text, reply_markup, False

    async def edit_text(self, text, **kwargs):
        self.text = text
        self.bot.edits.append(text)

    async def delete(self):
        self.deleted = True


class FakeBot:
    def __init__(self):
        self.sent: list[FakeMessage] = []
        self.edits: list[str] = []
        self.chat_actions = 0

    async def send_message(self, chat_id, text, **kwargs):
        message = FakeMessage(self, text, kwargs.get("reply_markup"))
        self.sent.append(message)
        return message

    async def send_chat_action(self, chat_id, action):
        self.chat_actions += 1

    def texts(self):
        return [m.text for m in self.sent]


class FakeUser:
    def __init__(self, user_id):
        self.id, self.username = user_id, f"user{user_id}"


class FakeChat:
    def __init__(self, chat_id):
        self.id = chat_id


class FakeIncoming:
    def __init__(self, bot, text):
        self.bot, self.text = bot, text

    async def reply_text(self, text, **kwargs):
        return await self.bot.send_message(0, text, **kwargs)


class FakeQuery:
    def __init__(self, data):
        self.data, self.answered, self.markup_removed = data, None, False

    async def answer(self, text=None):
        self.answered = text or ""

    async def edit_message_reply_markup(self, reply_markup=None):
        self.markup_removed = reply_markup is None


class FakeUpdate:
    def __init__(self, bot, user_id, text=None, query=None):
        self.effective_user, self.effective_chat = FakeUser(user_id), FakeChat(user_id)
        self.effective_message = FakeIncoming(bot, text)
        self.callback_query = query


class FakeContext:
    def __init__(self, bot, bot_data, args=None):
        self.bot, self.bot_data, self.args = bot, bot_data, args or []


# ---------- a simulated agent ----------

class AM:
    def __init__(self, content): self.content = content
class TB:
    def __init__(self, text): self.text = text
class TU:
    def __init__(self, name, data): self.name, self.input = name, data
class RM:
    def __init__(self): self.total_cost_usd, self.is_error = 0.01, False


class FakeClient:
    """Answers like the agent: opening message, briefings, or 'Відповідь на: <message>'."""
    received: list[str] = []
    delay = 0.0

    def __init__(self, options): pass
    async def connect(self): pass
    async def disconnect(self): pass

    async def query(self, message):
        self.last = message
        FakeClient.received.append(message)

    async def receive_response(self):
        await asyncio.sleep(FakeClient.delay)
        if "Briefing task" in self.last:
            yield AM([TU("WebSearch", {"query": "S&P 500"}), TU("mcp__data__exchange_rates", {"currencies": ["USD"]})])
            long_text = "\n\n".join(f"**Розділ {i}**\n" + "текст " * 200 for i in range(6))
            yield AM([TB(long_text)])
        elif "Start the conversation as your instructions say" in self.last:     # the greeting request
            yield AM([TB("Вітаю! Яка ваша мета?")])
        else:
            yield AM([TU("mcp__data__exchange_rates", {"currencies": ["USD", "EUR"]}),
                      TB(f"**Відповідь** на: {self.last.splitlines()[-1]}")])   # the user's own text
        yield RM()


# ---------- the tests ----------

async def run() -> None:
    tmp = Path(tempfile.mkdtemp())
    portfolio.PORTFOLIO_FILE = tmp / "my-portfolio.md"
    portfolio.ensure_exists()
    agent.BRIEFINGS = tmp / "briefings"
    tb.PROJECT_ROOT = tmp
    agent.ClaudeSDKClient = FakeClient
    agent.AssistantMessage, agent.TextBlock, agent.ToolUseBlock, agent.ResultMessage = AM, TB, TU, RM

    bot = FakeBot()
    bot_data = {"allowed": {111, 222, 333}, "states": {}}
    ctx = FakeContext(bot, bot_data)

    print("Telegram bot (simulated Telegram and agent)")

    # 1. a stranger
    await tb.text_message(FakeUpdate(bot, 999, "привіт"), ctx)
    check("a stranger gets their ID and instructions", "999" in bot.texts()[-1] and "TELEGRAM_ALLOWED_USERS" in bot.texts()[-1])
    check("a stranger never reaches the agent", FakeClient.received == [] and 999 not in bot_data["states"])

    # 2. a normal question from the owner
    bot.sent.clear()
    await tb.text_message(FakeUpdate(bot, 111, "скільки коштує долар?"), ctx)
    texts = bot.texts()
    check("a first question is answered directly, without a greeting or summary (test log #14)",
          not any("Вітаю" in t for t in texts) and len(FakeClient.received) == 1
          and "Answer it directly" in FakeClient.received[0] and "скільки коштує долар?" in FakeClient.received[0])
    check("the answer arrives formatted", any("<b>Відповідь</b> на: скільки коштує долар?" in t for t in texts))
    status = [m for m in bot.sent if m.text.startswith("⏳")]
    check("a status line shows the work and is removed afterwards",
          bool(status) and status[0].text.startswith("⏳ дані: курси НБУ") and all(m.deleted for m in status))

    # 3. the save question answered with a button
    state = bot_data["states"][111]
    bot.sent.clear()
    question = portfolio.Question(title="Пропоную оновити портфель", summary="Додано готівку",
                                  changes=[("+", "| Готівка | 100 | USD | вдома | |")])
    answer_task = asyncio.create_task(state.ask_user(question))
    await asyncio.sleep(0.05)
    shown = bot.sent[-1]
    buttons = [(b.text, b.style) for row in shown.reply_markup.inline_keyboard for b in row] if shown.reply_markup else []
    check("the save question shows readable changes with a green Так and a red Ні",
          "➕ Готівка · 100 · USD · вдома" in shown.text and buttons == [("Так", "success"), ("Ні", "danger")])
    query = FakeQuery("answer:так")
    await tb.button_pressed(FakeUpdate(bot, 111, query=query), ctx)
    check("pressing Так answers the question and removes the buttons",
          await answer_task == "так" and query.markup_removed)

    # 3b. no "typing…" while the bot waits for the user's answer
    tb.TYPING_INTERVAL_SECONDS = 0.01
    waiting_task = asyncio.create_task(state.run(state.ask_user(question)))
    await asyncio.sleep(0.05)
    actions_when_asked = bot.chat_actions
    await asyncio.sleep(0.2)
    actions_while_waiting = bot.chat_actions - actions_when_asked
    await tb.button_pressed(FakeUpdate(bot, 111, query=FakeQuery("answer:ні")), ctx)
    await waiting_task
    tb.TYPING_INTERVAL_SECONDS = 4
    check('no "typing…" while a question waits for the user', actions_while_waiting == 0)

    # 4. a typed reply instead of a button
    answer_task = asyncio.create_task(state.ask_user(question))
    await asyncio.sleep(0.05)
    received_before = len(FakeClient.received)
    await tb.text_message(FakeUpdate(bot, 111, "а може краще ОВДП?"), ctx)
    check("a typed reply becomes the answer (not a new message to the agent)",
          await answer_task == "а може краще ОВДП?" and len(FakeClient.received) == received_before)
    query = FakeQuery("answer:ні")
    await tb.button_pressed(FakeUpdate(bot, 111, query=query), ctx)
    check("an old button press is handled politely", query.answered == "Це питання вже неактуальне.")

    # 5. messages sent while the agent is busy
    FakeClient.delay = 0.3
    received_before = len(FakeClient.received)
    first = asyncio.create_task(tb.text_message(FakeUpdate(bot, 111, "перше"), ctx))
    await asyncio.sleep(0.05)
    await tb.text_message(FakeUpdate(bot, 111, "друге"), ctx)
    await tb.text_message(FakeUpdate(bot, 111, "третє"), ctx)
    await first
    FakeClient.delay = 0.0
    sent_to_agent = FakeClient.received[received_before:]
    check("messages sent while busy are combined into one follow-up", sent_to_agent == ["перше", "друге\nтретє"])

    # 6. briefings
    bot.sent.clear()
    await tb.briefing_command(FakeUpdate(bot, 111, "/briefing year"), FakeContext(bot, bot_data, ["year"]))
    check("a wrong briefing period gets a hint", bot.texts()[-1] == "Можна: /briefing або /briefing month")
    bot.sent.clear()
    await tb.briefing_command(FakeUpdate(bot, 111, "/briefing month"), FakeContext(bot, bot_data, ["month"]))
    long_parts = [t for t in bot.texts() if "Розділ" in t]
    check("a long briefing is split into several messages under Telegram's limit",
          len(long_parts) > 1 and all(len(t) < 4096 for t in long_parts))
    check("the briefing is saved", any("2" in t and "-month.md" in t for t in bot.texts())
          and len(list((tmp / "briefings").glob("*-month.md"))) == 1)

    # a briefing as the very first action in a new chat (test log #14)
    bot.sent.clear()
    received_before = len(FakeClient.received)
    await tb.briefing_command(FakeUpdate(bot, 222, "/briefing"), FakeContext(bot, bot_data))
    first_request = FakeClient.received[received_before:]
    check("/briefing as the first action gives only the briefing (no greeting or portfolio summary)",
          not any("Вітаю" in t for t in bot.texts()) and len(first_request) == 1
          and "Briefing task" in first_request[0] and "Answer it directly" in first_request[0])

    # /start still greets
    bot.sent.clear()
    await tb.start_command(FakeUpdate(bot, 333, "/start"), FakeContext(bot, bot_data))
    check("/start shows the intro and the agent greets", any("Команди" in t for t in bot.texts())
          and any("Вітаю! Яка ваша мета?" in t for t in bot.texts()))

    # /cost and /portfolio
    bot.sent.clear()
    await tb.cost_command(FakeUpdate(bot, 111, "/cost"), ctx)
    await tb.portfolio_command(FakeUpdate(bot, 111, "/portfolio"), ctx)
    check("/cost and /portfolio answer", bot.texts()[0].startswith("Вартість поточної розмови: $")
          and "<pre>" in bot.texts()[1] and "## Holdings" in bot.texts()[1])


def main() -> int:
    asyncio.run(run())
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
