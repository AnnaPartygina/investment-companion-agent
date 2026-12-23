# Requirements

User stories with acceptance criteria. Criteria marked 🧪 are covered by automated tests (see [test strategy](test-strategy.md)).

## Portfolio

**R1. As an investor, I want to describe my portfolio in a short conversation, so that I don't have to fill in a form.**
- If the portfolio file is empty, the agent offers to fill it in together, or to let me fill in the file myself.
- It asks one question at a time and doesn't comment on or warn about my choices while collecting information. 🧪
- It saves once I've listed my holdings, not after every answer.

**R2. As an investor, I want to stay in control of my data, so that the agent never changes it behind my back.**
- Every change is shown as a labelled diff (what is removed, what is added) before saving. 🧪
- The file is saved only if I answer "так"; "ні" or an empty answer leaves it unchanged. 🧪
- If I type a question instead of yes/no, nothing is saved and the agent answers my question. 🧪
- Only decided things are saved; if I sound unsure, the agent helps me decide first. 🧪
- I can edit the file myself at any time; the agent reads the latest version.

**R3. As an investor, I want to follow assets I don't own yet, so that briefings cover them too.**
- The portfolio file has a Watchlist section.
- When I ask about an asset I don't own, the agent offers to add it to the watchlist. 🧪

## Briefings

**R4. As an investor, I want a briefing about what changed for my money, so that I don't have to follow all the news myself.**
- `/briefing` covers the last week, `/briefing month` the last month.
- Order: my holdings (largest first) → my watchlist → the broader picture. 🧪
- Each asset: current level → change over the period → broader context (e.g. since the start of the year) → impact in money where possible. 🧪
- One connected story without contradictions; upcoming dates worth watching. 🧪
- No "couldn't find" noise, no filler, no own predictions, no buy/sell instructions. 🧪
- Each briefing is saved to `briefings/<date>.md`.

## Answers and decisions

**R5. As an investor, I want current, trustworthy numbers, so that I can rely on them.**
- Exchange rates, metals, the NBU key rate, inflation, crypto and major stock indexes come from data tools with source and date. 🧪
- Other current figures come from web search, with source and date.
- If a figure can't be found, the agent says so in 1–2 sentences and points where to check, never filling the gap with remembered numbers. 🧪

**R6. As an investor, I want help with decisions without being told what to do.**
- For "should I buy X?" the agent frames the decision as mine in a helpful way (never as a refusal) and offers 2–3 concrete things to explore. 🧪
- When comparing options, it states the tax for every option and compares income after tax. 🧪
- It never forecasts prices or returns. 🧪

## Scope and tone

**R7.** The agent doesn't give instructions for opening accounts or using banks, brokers or apps. 🧪
**R8.** The agent isn't categorical about access to foreign markets for residents of Ukraine. 🧪
**R9.** The agent answers in the user's language (Ukrainian by default), briefly and without lectures.

## Non-functional

| # | Requirement |
|---|---|
| N1 | **Privacy:** personal data (portfolio, briefings, test reports) and the API key never leave the user's machine except in requests to the model; all are excluded from git. |
| N2 | **Cost transparency:** the session cost is shown on exit; spend limits are set in the Claude Console. |
| N3 | **Resilience:** if a data source fails, the agent falls back to web search automatically. |
| N4 | **Maintainability:** behaviour lives in editable prompt files; anything that must be exact lives in code. |
| N5 | **Regression safety:** every problem found in user testing becomes an automated test case. |
