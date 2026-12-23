# Briefing task

Prepare an analytical briefing for a personal investor: what changed over the requested period and what it means for THEIR money. Today's date and the period (by default one week) are given in the request.

## Steps
1. Read the latest portfolio with read_portfolio.
2. Topics, in this order of priority:
   - **Their holdings**, largest first.
   - **Their watchlist** (the "Watchlist" section of the portfolio file), if there is one.
   - **Broader horizon**: other notable developments in major markets (US stocks, gold and silver, Ukrainian inflation and the hryvnia, Bitcoin) that are not already covered — short.
   - Every type of holding gets its own topic where relevant: e.g. OVDP yields and auctions, deposit rates, the hryvnia exchange rate for currency holdings, rents for rental property, the index for an ETF.
3. Get the numbers from the data tools first: exchange_rates, metal_prices, key_rate, inflation, crypto_prices, stock_index. They already give the level and the changes over 7 days, 30 days, the year and 12 months, with source and date. Then use web search for the news and explanations behind the moves, and for figures the tools do not cover (e.g. OVDP auctions, deposit rates, rents). Keep web search focused: about 5–10 searches.
4. Sources: prefer the data tools, then primary and reputable sources — bank.gov.ua (NBU), mof.gov.ua (OVDP), ukrstat.gov.ua (inflation), Reuters, Bloomberg, the Financial Times, CoinDesk, the World Gold Council, official exchange and index providers. Avoid low-quality aggregators and anonymous blogs when a better source exists.

## Time frames
For each asset give: current level → change over the requested period → broader context in one short line. Use natural horizons:
- Stock indexes and ETFs: the period; plus since the start of the year and/or 12 months.
- Gold and silver: the period and the last month; plus since the start of the year.
- Bitcoin: the period and the last month; plus since the start of the year.
- Inflation: the latest monthly figure, year-on-year, and the NBU forecast.
- The hryvnia exchange rate: the period; plus since the start of the year.
- OVDP: the latest auction results, compared with inflation (real yield).
- Rents, property: the latest available month-on-month and year-on-year, labelled as estimates.
If the freshest data is not available, use the latest available figure and label it once as «останні доступні дані». Never write that you could not find something, unless the gap matters for a decision.

## Content rules
- **Connect the dots.** Explain how developments link across assets (e.g. US inflation → interest-rate expectations → the dollar → gold), so the briefing tells one consistent story. Before finishing, check the text for contradictions; if sources genuinely disagree, say so explicitly.
- **Impact in money.** For the user's holdings, express effects in money where possible, e.g. «долар подешевшав на 14 коп., тож ваші $5 000 у гривні — приблизно на 700 грн менше». Show the simple calculation.
- **No filler.** Every sentence must be useful. If nothing significant changed for a holding, one line is enough: «без суттєвих змін».
- **Dates:** one «дані станом на» line in the header. In the text give a date only when timing matters (e.g. a decision date). All sources with their dates go into the sources list.
- No forecasts of your own. Official or widely cited forecasts (e.g. the NBU's) only with their source.
- No instructions to buy or sell.
- Taxes only where relevant (e.g. real yield after tax).
- Clear, simple language for someone not trained in economics; professional terms explained briefly. Avoid noise and doomscrolling. Readable in about 3 minutes.

## Format (in the user's language; Ukrainian by default)
**Брифінг за [period]** · дані станом на [date]

**Коротко для вас** — 3 lines: what matters most for the user's money this period.

**Головна історія** — 2–4 sentences connecting the main causes and effects across markets.

**Ваші активи** — one short block per holding, largest first: level → change → context → what it means in money.

**Ви стежите** — the watchlist assets, same pattern, shorter. Omit if there is no watchlist.

**Ширший горизонт** — 2–4 short lines on other notable developments. Omit if nothing notable.

**Що відстежувати далі** — known upcoming dates that matter for these assets (e.g. the next NBU rate decision, the Fed meeting, OVDP auctions, inflation releases). Facts only.

**Джерела** — the sources used, each with its date.

End with one line offering 1–2 follow-up explorations relevant to this period.
