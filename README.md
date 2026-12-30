# Investment Companion Agent

An AI agent for people in Ukraine who already invest their own savings. It knows your portfolio, explains what changed in Ukraine and the world **for your money**, and helps you think through where to put spare money — with exact official data, sources, taxes and transparent maths. It never predicts prices and never decides for you.

Built end to end as a personal product: problem discovery → requirements → architecture → implementation with an AI coding agent → a test strategy for an LLM agent → CI.

> **Not financial advice.** This is a personal project. It provides information to support your own decisions.

## The problem

Investing in Ukraine means following noisy, generic news: inflation, the hryvnia, the National Bank's key rate, US markets, gold, crypto. The hard part is knowing **what matters for my portfolio** and **what to do with the next spare money**. → [Product brief](docs/product-brief.md)

## What it does

- **Knows your portfolio.** A plain Markdown file you own ([example](examples/my-portfolio.example.md)): holdings, optional intended split, watchlist, notes. The agent can fill it in through a short conversation and proposes updates as a diff; **nothing is saved without your "так"**.
- **Briefings for your money.** `/briefing` (or `/briefing month`): your holdings first, then your watchlist, then the broader picture. Each asset as level → change → broader context → impact in hryvnia; one connected story; upcoming dates to watch; sources with dates.
- **Exact data.** National Bank of Ukraine exchange rates, gold and silver, key rate and inflation; S&P 500 and other indexes (FRED); crypto (CoinGecko) — with changes over 7 days, 30 days, the year and 12 months. Web search for news and explanations.
- **Help with decisions, not orders.** "Should I buy gold?" gets 2–3 concrete things to explore; comparisons state the tax for every option (e.g. deposit interest 23%, OVDP 0%).

The agent talks in Ukrainian by default (or in the language you write in). → [Requirements with acceptance criteria](docs/requirements.md)

## How it's built

**One agent, several ways to talk to it.** The core holds everything the agent knows and does; interfaces are thin "front doors" on top of it.

```
companion/                the core
  agent.py                agent setup + a conversation session any interface can drive
  prompts/                the agent's behaviour, asset & tax knowledge, the briefing task
  portfolio.py            read / update the portfolio file (diff + confirmation enforced in code)
  data_tools.py           exact figures with history, source and date
interfaces/
  console.py              the terminal interface
  telegram_bot.py         the Telegram bot (save confirmation as buttons, long briefings split)
  telegram_format.py      Markdown → Telegram formatting, message splitting
tests/                    unit tests, live data checks, behaviour tests (evals)
.github/workflows/        CI
```

Claude Agent SDK (Python) · Claude model · NBU, FRED and CoinGecko open data. → [Architecture and key decisions](docs/architecture.md)

## Quality

Testing an AI agent needs more than unit tests — the same question gets a differently worded answer each time. → [Test strategy](docs/test-strategy.md)

- **50 automated checks on every push:** unit tests for deterministic code (portfolio file, confirmation flow, data calculations, Telegram formatting) and **bot flow tests** that drive the real Telegram bot code with a simulated Telegram and a simulated agent (access control, buttons, busy-agent handling, long briefings).
- **Live data checks** for every data source — run weekly.
- **13 behaviour tests (evals):** scripted conversations checked by a judge model against plain-language criteria (behaviour, not wording), plus exact checks in code (e.g. "the file was not changed").
- **Every problem found in user testing becomes a test case.** → [User-test log](docs/user-test-log.md) (16 findings: problem → root cause → fix → regression protection)

## How this project was made

I own the product end to end: the problem (my own investing routine), requirements, architecture decisions, testing and iteration. The code was written with **Claude as an AI pair-programmer**, while I made the product and design decisions, tested the agent on my own portfolio and turned every finding into a fix and a test.

Along the way the product **pivoted**: the first idea was a goal-based planner for beginners. Testing showed that a plan with numbers requires forecasting returns — which nobody can do honestly — so the product was refocused on existing investors.

## Try it

Requirements: Python 3.10+, a [Claude API key](https://console.anthropic.com).

```
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
cp .env.example .env                   # then paste your API key into .env
```

Run with the made-up example portfolio:
```
PORTFOLIO_FILE=examples/my-portfolio.example.md python -m interfaces.console
```
or with your own: `python -m interfaces.console` creates `my-portfolio.md` on the first run.

Commands: `/briefing` (`/briefing month`), `/portfolio`, `/reset`, `/exit`. The session cost is shown on exit.

### Telegram bot

1. In Telegram, message **@BotFather**, send `/newbot`, choose a name and a username ending in `bot`.
2. Add the token to `.env`: `TELEGRAM_BOT_TOKEN=…`
3. Start the bot: `python -m interfaces.telegram_bot`
4. Message your bot. It answers only allowed users: the first time, it replies with your Telegram ID. Add it to `.env` as `TELEGRAM_ALLOWED_USERS=<your id>` and restart the bot.

Commands: `/briefing` (`/briefing month`), `/portfolio`, `/reset`, `/cost`, `/help`. Proposed portfolio changes show the exact change in plain words, with a green **Так** and a red **Ні** button. The bot runs while your computer is on; hosting it on a server is the next step. Web search costs about $10 per 1,000 searches plus tokens; it must be allowed in the Claude Console (Settings → Capabilities), which is the default.

## Tests

```
python -m tests.unit_tests     # free: unit tests + simulated Telegram bot flows
python -m tests.data_check     # free: checks the live data sources
python -m tests.evals          # small API cost: behaviour tests; --slow adds the briefing case
```

`tests.evals` options: `--only gold taxes` runs matching cases, `--system <file>` tests another prompt version (e.g. one from `companion/prompts/archive/`), `--repeat 3` runs each case several times. Reports with all conversations are saved in `tests/reports/` (latest 20 kept).

## Privacy

Your portfolio (`my-portfolio.md`), briefings (`briefings/`), test reports and API key (`.env`) stay on your machine and are excluded from git. The portfolio content is sent to the Claude API during a session, like your chat messages.

## Roadmap

- **Now:** the Telegram bot (built); next, hosting it on a server with automatic deployment (CD), including a weekly briefing pushed every Monday.
- **Then:** a calculator tool (after-tax yields, impact in hryvnia) and idea comparison ("what else could I do with my USD OVDP?"); "since your last briefing"; drift check against the intended split.
- **Later, if there's demand:** multiple users (per-user portfolios, usage limits, privacy), possibly a web interface.

## Data sources

National Bank of Ukraine open data (bank.gov.ua) · FRED, Federal Reserve Bank of St. Louis · Data provided by [CoinGecko](https://www.coingecko.com). Tax facts as of November 2026; rules change.

## Licence

[PolyForm Noncommercial 1.0.0](LICENSE.md): free to use, study and change for noncommercial purposes such as personal use, learning or research. Commercial use requires a separate agreement with the author.

---

🇺🇦 **Коротко українською:** ІІ-агент для тих, хто вже інвестує: пам'ятає ваш портфель, пояснює, що змінилося для ваших грошей, і допомагає вирішити, куди спрямувати вільні кошти — з офіційними даними НБУ, джерелами, податками і без прогнозів.
