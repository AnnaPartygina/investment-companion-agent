# Architecture

## Overview

```mermaid
flowchart LR
    U([User]) <--> APP[interfaces/<br/>console.py · telegram_bot.py]
    APP --> CORE[companion/agent.py<br/>CompanionSession]
    CORE --> SDK[Claude Agent SDK<br/>agent loop, conversation memory]
    SDK <--> M[(Claude model)]
    CORE -. loads .-> P[companion/prompts/<br/>system.md, assets.md, briefing.md]
    SDK --> PT[portfolio.py<br/>read / update with confirmation]
    SDK --> DT[data_tools.py<br/>NBU · FRED · CoinGecko]
    SDK --> WS[Web search + web fetch]
    PT <--> F[(my-portfolio.md<br/>owned by the user)]
    CORE --> B[(briefings/date.md)]
```

The model is only the reasoning engine. Everything that makes the product — instructions, tools, memory, the confirmation step, data sources — is in this repository.

## Components

The code is split into a **core** (`companion/`) and thin **interfaces** (`interfaces/`). The core knows nothing about how output is shown: an interface drives a `CompanionSession` and passes callbacks for text, activity, errors and questions to the user. The console prints them; the Telegram bot sends them as messages and shows the save confirmation as buttons. Questions from tools are structured (`portfolio.Question`: title, changed lines, options), so each interface renders them in its own way.

| Component | Responsibility |
|---|---|
| `companion/agent.py` | Agent configuration (prompts, tools, model) and `CompanionSession`: starts a conversation, sends messages, reports text and tool activity through callbacks, runs and saves briefings, tracks cost. |
| `companion/prompts/system.md` | The agent's behaviour: role, scope, tone, decisions, current data, taxes, portfolio file rules. |
| `companion/prompts/assets.md` | Reference knowledge: 16 asset classes, taxes for individuals in Ukraine, background on access to foreign markets. |
| `companion/prompts/briefing.md` | The briefing task, loaded only when a briefing is requested. |
| `companion/portfolio.py` | Tools `read_portfolio` and `update_portfolio`. Updates show a labelled diff and are saved only on "так". |
| `companion/data_tools.py` | Tools returning exact figures with changes over 7 days, 30 days, the year and 12 months, plus source and date. |
| `companion/config.py` | Paths and settings (user data lives in the project folder, outside the package). |
| `interfaces/console.py` | Terminal interface: commands (`/briefing [month]`, `/portfolio`, `/reset`, `/exit`), combining pasted multi-line answers into one message, showing activity and the session cost. |
| `interfaces/telegram_bot.py` | Telegram interface: answers only allowed users (others get their ID and instructions); one session per chat, started quietly (only `/start` and `/reset` open with a greeting; otherwise the first request is answered directly); save confirmation as Так / Ні buttons (a typed reply also counts); a "⏳" status line edited while the agent works; messages sent while it is busy are combined into one follow-up; commands `/briefing [month]`, `/portfolio`, `/reset`, `/cost`, `/help`. |
| `interfaces/telegram_format.py` | Converts the agent's Markdown to Telegram's HTML subset (tables as aligned monospace), splits long messages under Telegram's 4,096-character limit, reads allowed users. |
| `tests/` | Unit tests, live data checks, behaviour tests (see [test strategy](test-strategy.md)). |

## Data sources

| Tool | Source | Notes |
|---|---|---|
| `exchange_rates`, `metal_prices`, `key_rate`, `inflation` | National Bank of Ukraine open API | Free, no registration. The NBU labels each CPI row with the month after the one it describes; verified against published figures. |
| `crypto_prices` | CoinGecko | Free tier: up to 365 days of history. |
| `stock_index` | FRED (Federal Reserve Bank of St. Louis) | S&P 500, Nasdaq, Dow Jones, Nikkei 225. |
| Web search / fetch | Via the Claude API | News, explanations, figures the tools don't cover (deposit rates, OVDP auctions, rents). |

If a data tool fails, it returns an error that tells the agent to use web search instead.

## Design principles

- **Prompts for judgement, code for guarantees.** Tone and reasoning live in editable prompt files. Anything that must always happen or must be exact lives in code: saving only after confirmation, fetching numbers, calculating changes.
- **The user owns the data.** The portfolio is a plain Markdown file the user can read and edit; the agent proposes changes, the user decides.
- **Facts, never predictions.** Every current number has a source and a date; forecasts only when attributed (e.g. the NBU's own).
- **Task modules on demand.** Instructions for a specific task (the briefing) are added only when that task runs, keeping the main prompt small.

## Key decisions

| Decision | Alternatives considered | Why |
|---|---|---|
| Claude Agent SDK (Python) | Own agent loop in C#; local model via Ollama | Built-in agent loop, memory, web search: least code, focus on the product. Small local models handled multi-step tool use poorly. |
| Console app first | Web chat, Telegram bot | Fastest to build and test. |
| Core + thin interfaces (`companion/` + `interfaces/`) | Separate projects per interface; one combined app | One brain, tested once; the console stays for development while a Telegram bot is added; no duplicated logic. |
| Telegram bot as the next interface | Web app | No frontend or login to build, built-in push messages for the weekly briefing, popular in Ukraine. |
| Portfolio as a Markdown file | Database, JSON files, Google Sheet | Readable and editable by the user, zero setup; doubles as the agent's memory. |
| Confirmation enforced in code | Asking politely in the prompt | A prompt only asks; code guarantees. |
| Free official data APIs for numbers | Web search for everything | Exact, with history, cheaper; search only for news and the "why". |
| Briefing module loaded by the app | SDK "skills" loaded by the agent | Same effect, simpler and fully predictable. |
| Behaviour tests with a judge model | Comparing exact wording | Model replies vary in wording; tests check behaviour and meaning. |
