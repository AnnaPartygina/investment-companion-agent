# Product brief

## Problem

People in Ukraine who invest their own savings — in government bonds (OVDP), bank deposits, foreign-currency cash, stock ETFs, property, gold or crypto — have to follow a lot of noisy, generic news: inflation, the hryvnia exchange rate, the National Bank's key rate, US markets, metals, crypto. It is hard to tell **what actually matters for my portfolio** and **what to do with the next spare money**.

## Target user

Someone who **already invests** in several instruments, in Ukraine and/or abroad, adds money roughly once a month, and wants to stay informed and adjust their portfolio without doomscrolling. Not a professional investor, not a beginner who needs a plan.

## Alternatives the user has today

| Alternative | What's missing |
|---|---|
| News sites and Telegram channels | Generic, noisy, not tied to what I own |
| Bank and broker apps | Show one provider's products, not the whole picture |
| A general chatbot with a weekly scheduled task (what the author used) | Doesn't remember the portfolio in a structured way; numbers come from search snippets; no consistent format |
| A financial advisor | Costly; not available every week for small questions |

## Solution

A personal **investment companion agent** in the console that:

1. **Knows the portfolio** through a file the user owns (`my-portfolio.md`: holdings, optional intended split, watchlist, notes). The agent reads it and proposes updates; nothing is saved without the user's confirmation.
2. **Briefs on what changed for the user's money** (`/briefing`, `/briefing month`): holdings first, then the watchlist, then the broader picture; each asset as level → change → broader context → impact in money.
3. **Answers anytime** ("I have $500 — where could it go?") with current data, sources and taxes, without deciding for the user.
4. **Uses exact official data** (National Bank of Ukraine, FRED, CoinGecko) with history, source and date — and web search for news and explanations.

## Proof of demand

The author used a weekly briefing from a general chatbot for her own portfolio and acted on it. This product makes that routine portfolio-aware, consistent and owned.

## Scope

**In scope:** knowing the portfolio, briefings, answering questions with current data, comparing options after tax.

**Out of scope:** setting financial goals or building long-term plans, forecasting returns, legal or tax advice beyond general facts, instructions for opening accounts or using banking/brokerage apps.

## The pivot

The first idea was a **goal-based planner for beginners** ("save for a flat in 5 years"). Testing the planning stage showed that a plan with numbers requires forecasting returns, which nobody can do honestly — and that a planner is a separate product. The product was refocused on **existing investors**, a narrower problem the author has herself and could validate immediately.

## Success criteria (MVP)

- A user can describe their portfolio in a short conversation, and it is saved correctly.
- A weekly briefing references the user's own holdings, with exact numbers, sources and impact in money.
- "Where could my $X go?" answers use current data, state taxes for every option, and never predict prices.

## Roadmap

| Stage | What | Status |
|---|---|---|
| 1 | Portfolio file with confirmed updates | ✅ Done |
| 1.5 | Behaviour tests + prompt clean-up | ✅ Done |
| 2 | Briefing on demand | ✅ Done |
| 3a | Data tools (exact figures with history) | ✅ Done |
| 3b | Calculator (after-tax yields, impact in hryvnia) + idea comparison | Next |
| 4 | Weekly rhythm, "since your last briefing", drift check vs intended split | Planned |
| — | Core + interfaces structure (console stays) | ✅ Done |
| 5a | Telegram bot for the author (runs on her computer) | ✅ Built |
| 5b | Hosting on a server with automatic deployment (CD) and a weekly push briefing | Next |
| 6 | If a partner (e.g. an investment course author) is interested: pilot with a few users — per-user portfolios, usage limits, privacy | Idea |
