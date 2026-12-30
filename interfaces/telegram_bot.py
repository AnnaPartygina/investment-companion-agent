"""Telegram interface: talk to the investment companion in Telegram.

Run (from the project folder):  python -m interfaces.telegram_bot

Needs in .env:
  TELEGRAM_BOT_TOKEN       from @BotFather
  TELEGRAM_ALLOWED_USERS   your Telegram user ID (comma-separated for several people).
                           Message the bot once: it replies with your ID if it isn't allowed yet.

The bot answers only allowed users, because every conversation costs API money.
"""

import asyncio
import logging
import os
import sys

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from companion import portfolio
from companion.agent import BRIEFING_PERIODS, CompanionSession, read_prompt
from companion.config import PROJECT_ROOT, load_settings, model_name
from interfaces.telegram_format import (
    markdown_to_telegram_html,
    parse_allowed_users,
    question_to_html,
    split_markdown,
)

log = logging.getLogger("telegram_bot")

ANSWER_TIMEOUT_SECONDS = 600          # how long a "save these changes?" question waits for an answer
TYPING_INTERVAL_SECONDS = 4           # Telegram shows "typing…" for ~5 seconds per signal
BUTTON_STYLES = {"так": "success", "ні": "danger"}   # green / red (Bot API 9.4; older apps show them plain)
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)
COMMANDS = [
    ("briefing", "Брифінг за тиждень (/briefing month — за місяць)"),
    ("portfolio", "Показати портфель"),
    ("reset", "Почати розмову спочатку"),
    ("cost", "Вартість поточної розмови"),
    ("help", "Що я вмію"),
]


class ChatState:
    """One Telegram chat: its conversation with the agent, plus what the chat is waiting for."""

    def __init__(self, bot, chat_id: int) -> None:
        self.bot = bot
        self.chat_id = chat_id
        self.lock = asyncio.Lock()                 # one agent request at a time per chat
        self.pending: asyncio.Future[str] | None = None   # an open "save?" question
        self.waiting: list[str] = []               # messages sent while the agent was busy
        self.status_message = None                 # the "⏳ шукаю: …" line, edited as work goes on
        self.started = False
        self.session = CompanionSession(ask_user=self.ask_user, on_text=self.on_text,
                                        on_activity=self.on_activity, on_error=self.on_error)

    # ----- sending -----

    async def send(self, markdown: str, reply_markup=None) -> None:
        """Sends the agent's Markdown as Telegram messages: formatted, split under the size limit."""
        chunks = split_markdown(markdown)
        for i, chunk in enumerate(chunks):
            markup = reply_markup if i == len(chunks) - 1 else None
            await self._send_html(markdown_to_telegram_html(chunk), fallback=chunk, reply_markup=markup)

    async def _send_html(self, html_text: str, fallback: str, reply_markup=None):
        try:
            return await self.bot.send_message(self.chat_id, html_text, parse_mode=ParseMode.HTML,
                                               link_preview_options=NO_PREVIEW, reply_markup=reply_markup)
        except BadRequest:                         # formatting rejected: send as plain text instead
            return await self.bot.send_message(self.chat_id, fallback, link_preview_options=NO_PREVIEW,
                                               reply_markup=reply_markup)

    async def clear_status(self) -> None:
        if self.status_message is not None:
            try:
                await self.status_message.delete()
            except TelegramError:
                pass
            self.status_message = None

    # ----- callbacks from the agent -----

    async def on_text(self, text: str) -> None:
        await self.clear_status()
        await self.send(text)

    async def on_activity(self, description: str) -> None:
        line = f"⏳ {description}"
        try:
            if self.status_message is None:
                self.status_message = await self.bot.send_message(self.chat_id, line,
                                                                  link_preview_options=NO_PREVIEW)
            else:
                await self.status_message.edit_text(line, link_preview_options=NO_PREVIEW)
        except TelegramError:
            pass                                   # the status line is a nicety; never fail on it

    async def on_error(self, message: str) -> None:
        await self.clear_status()
        await self.bot.send_message(self.chat_id, f"⚠️ Помилка: {message}")

    async def ask_user(self, question: portfolio.Question) -> str:
        """Shows the question with buttons. A typed reply counts too (e.g. a question instead of yes/no)."""
        await self.clear_status()
        loop = asyncio.get_running_loop()
        self.pending = loop.create_future()
        buttons = InlineKeyboardMarkup([[InlineKeyboardButton(option.capitalize(), callback_data=f"answer:{option}",
                                                              style=BUTTON_STYLES.get(option))
                                         for option in question.options]])
        await self._send_html(question_to_html(question), fallback=question.title, reply_markup=buttons)
        try:
            return await asyncio.wait_for(self.pending, timeout=ANSWER_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            return ""                              # no answer: treated as "no", nothing is saved
        finally:
            self.pending = None

    # ----- running agent requests -----

    def waiting_for_user(self) -> bool:
        return self.pending is not None and not self.pending.done()

    async def _keep_typing(self) -> None:
        """Repeats "typing…" while the agent works, but not while a question waits for the user."""
        while True:
            if not self.waiting_for_user():
                try:
                    await self.bot.send_chat_action(self.chat_id, ChatAction.TYPING)
                except TelegramError:
                    pass
            await asyncio.sleep(TYPING_INTERVAL_SECONDS)

    async def run(self, work) -> None:
        """Runs one agent request (a coroutine), then any messages that arrived meanwhile."""
        async with self.lock:
            typing = asyncio.create_task(self._keep_typing())
            try:
                await work
                while self.waiting:                # messages sent while the agent was busy, as one message
                    text = "\n".join(self.waiting)
                    self.waiting.clear()
                    await self.session.ask(text)
            except Exception as exc:               # keep the bot alive; tell the user
                log.exception("Agent request failed")
                await self.on_error(str(exc) or exc.__class__.__name__)
            finally:
                typing.cancel()
                await self.clear_status()

    async def ensure_started(self) -> None:
        """Starts a conversation quietly: the first request is answered directly, without a greeting."""
        if not self.started:
            await self.session.start(greet=False)
            self.started = True

    async def restart(self) -> None:
        """/start and /reset: a fresh conversation that the agent opens with a greeting."""
        await self.session.start(greet=True)
        self.started = True

    async def handle_text(self, text: str) -> None:
        await self.ensure_started()
        await self.session.ask(text)

    async def handle_briefing(self, period: str) -> None:
        await self.ensure_started()
        path = await self.session.briefing(period)
        if path:
            await self.bot.send_message(self.chat_id, f"🗂 Брифінг збережено: {path.relative_to(PROJECT_ROOT)}")


# ---------- access control ----------

async def chat_state(update: Update, context: ContextTypes.DEFAULT_TYPE) -> ChatState | None:
    """The chat's state for allowed users; for anyone else, a reply with their ID and None."""
    user = update.effective_user
    if user is None or update.effective_chat is None:
        return None
    if user.id not in context.bot_data["allowed"]:
        log.warning("Message from a user who is not allowed: id=%s username=%s", user.id, user.username)
        if update.effective_message:
            await update.effective_message.reply_text(
                "Це приватний бот.\n\n"
                f"Ваш Telegram ID: {user.id}\n"
                "Якщо це ваш бот, додайте у файл .env рядок\n"
                f"TELEGRAM_ALLOWED_USERS={user.id}\n"
                "і перезапустіть бота.")
        return None
    states: dict[int, ChatState] = context.bot_data["states"]
    chat_id = update.effective_chat.id
    if chat_id not in states:
        states[chat_id] = ChatState(context.bot, chat_id)
    return states[chat_id]


# ---------- handlers ----------

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not (state := await chat_state(update, context)):
        return
    await state.send(read_prompt("intro_telegram.md"))
    if state.lock.locked():
        return
    await state.run(state.restart())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not (state := await chat_state(update, context)):
        return
    await state.send(read_prompt("intro_telegram.md"))


async def portfolio_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not (state := await chat_state(update, context)):
        return
    await state.send(f"**{portfolio.PORTFOLIO_FILE.name}**\n\n```\n{portfolio.read().rstrip()}\n```")


async def cost_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not (state := await chat_state(update, context)):
        return
    await update.effective_message.reply_text(f"Вартість поточної розмови: ${state.session.cost_usd:.4f}")


async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not (state := await chat_state(update, context)):
        return
    if state.lock.locked():
        await update.effective_message.reply_text("Зачекайте, я ще відповідаю на попереднє повідомлення.")
        return
    await update.effective_message.reply_text("Починаю розмову спочатку.")
    await state.run(state.restart())


async def briefing_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not (state := await chat_state(update, context)):
        return
    period = (context.args[0].lower() if context.args else "week")
    if period not in BRIEFING_PERIODS:
        await update.effective_message.reply_text("Можна: /briefing або /briefing month")
        return
    if state.lock.locked():
        await update.effective_message.reply_text("Зачекайте, я ще відповідаю на попереднє повідомлення.")
        return
    await update.effective_message.reply_text("Готую брифінг, це займе хвилину-дві…")
    await state.run(state.handle_briefing(period))


async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not (state := await chat_state(update, context)):
        return
    text = update.effective_message.text
    if state.waiting_for_user():
        state.pending.set_result(text)             # a typed answer to an open question
        return
    if state.lock.locked():
        state.waiting.append(text)
        await update.effective_message.reply_text("Я ще відповідаю — візьму це до уваги одразу після.")
        return
    await state.run(state.handle_text(text))


async def button_pressed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not (state := await chat_state(update, context)):
        await query.answer()
        return
    option = (query.data or "").removeprefix("answer:")
    if state.waiting_for_user():
        state.pending.set_result(option)
        await query.answer(f"Обрано: {option}")
    else:
        await query.answer("Це питання вже неактуальне.")
    try:
        await query.edit_message_reply_markup(reply_markup=None)   # remove the buttons
    except TelegramError:
        pass


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Telegram error: %s", context.error)


# ---------- start-up ----------

async def post_init(app: Application) -> None:
    await app.bot.set_my_commands([BotCommand(name, description) for name, description in COMMANDS])
    me = await app.bot.get_me()
    allowed = app.bot_data["allowed"]
    print(f"Bot @{me.username} is running (model: {model_name() or 'default'}). Press Ctrl+C to stop.")
    if not allowed:
        print("No allowed users yet: send the bot any message, it will reply with your Telegram ID.")


async def post_shutdown(app: Application) -> None:
    total = 0.0
    for state in app.bot_data["states"].values():
        total += state.session.cost_usd
        await state.session.close()
    print(f"Stopped. Cost of this run: ${total:.4f}")


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)      # don't log every Telegram request

    if problem := load_settings():
        print(problem)
        return 1
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        print("TELEGRAM_BOT_TOKEN is not set. Get a token from @BotFather and add it to .env.")
        return 1

    portfolio.ensure_exists()
    app = (Application.builder().token(token)
           .concurrent_updates(True)                # so button presses arrive while the agent is working
           .post_init(post_init).post_shutdown(post_shutdown).build())
    app.bot_data["allowed"] = parse_allowed_users(os.getenv("TELEGRAM_ALLOWED_USERS"))
    app.bot_data["states"] = {}

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("portfolio", portfolio_command))
    app.add_handler(CommandHandler("cost", cost_command))
    app.add_handler(CommandHandler("reset", reset_command))
    app.add_handler(CommandHandler("briefing", briefing_command))
    app.add_handler(CallbackQueryHandler(button_pressed, pattern=r"^answer:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message))
    app.add_error_handler(on_error)

    app.run_polling(allowed_updates=Update.ALL_TYPES)
    return 0


if __name__ == "__main__":
    sys.exit(main())
