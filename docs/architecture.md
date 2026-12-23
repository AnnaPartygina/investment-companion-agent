# Architecture

## Overview

```mermaid
flowchart LR
    U([User in the console]) <--> APP[app.py<br/>console, commands, input handling]
    APP --> SDK[Claude Agent SDK<br/>agent loop, conversation memory]
    SDK <--> M[(Claude model)]
    APP -. loads .-> P[prompts/<br/>system.md, assets.md, briefing.md]
    SDK --> PT[portfolio.py<br/>read / update with confirmation]
    SDK --> DT[data_tools.py<br/>NBU · FRED · CoinGecko]
    SDK --> WS[Web search + web fetch]
    PT <--> F[(my-portfolio.md<br/>owned by the user)]
    APP --> B[(briefings/date.md)]
```

The model is only the reasoning engine. Everything that makes the product — instructions, tools, memory, the confirmation step, data sources — is in this repository.

## Components

| Component | Responsibility |
|---|---|
| `app.py` | Console loop and commands (`/briefing [month]`, `/portfolio`, `/reset`, `/exit`); combines pasted multi-line answers into one message; shows what the agent is doing ("шукаю…", "дані: курси НБУ"); saves briefings; shows the session cost. |
| `prompts/system.md` | The agent's behaviour: role, scope, tone, decisions, current data, taxes, portfolio file rules. |
| `prompts/assets.md` | Reference knowledge: 16 asset classes, taxes for individuals in Ukraine, background on access to foreign markets. |
| `prompts/briefing.md` | The briefing task, loaded only for `/briefing`. |
| `portfolio.py` | Tools `read_portfolio` and `update_portfolio`. Updates show a labelled diff and are saved only on "так". |
| `data_tools.py` | Tools returning exact figures with changes over 7 days, 30 days, the year and 12 months, plus source and date. |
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
| Console app | Web chat, Telegram bot | Fastest to build and test; the logic is separate, so another interface can be added later. |
| Portfolio as a Markdown file | Database, JSON files, Google Sheet | Readable and editable by the user, zero setup; doubles as the agent's memory. |
| Confirmation enforced in code | Asking politely in the prompt | A prompt only asks; code guarantees. |
| Free official data APIs for numbers | Web search for everything | Exact, with history, cheaper; search only for news and the "why". |
| Briefing module loaded by the app | SDK "skills" loaded by the agent | Same effect, simpler and fully predictable. |
| Behaviour tests with a judge model | Comparing exact wording | Model replies vary in wording; tests check behaviour and meaning. |
