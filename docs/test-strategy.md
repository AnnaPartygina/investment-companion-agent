# Test strategy

Testing an AI agent needs more than classic unit tests: the same question can get a differently worded answer every time, and part of the system depends on live external data. The strategy uses four levels.

| Level | What it checks | How | Cost | When |
|---|---|---|---|---|
| **Unit tests** — `tests/unit_tests.py` | Deterministic code: portfolio file detection, labelled diff, the save confirmation flow, calculation of changes, parsing of NBU and FRED data | Plain assertions, no network | Free, ~1 s | Every push (CI) |
| **Bot flow tests** — `tests/bot_tests.py` | The Telegram bot's behaviour: access control, formatted answers, status line, Так / Ні buttons, typed answers, busy-agent handling, briefing splitting and saving | The real bot code driven by a simulated Telegram and a simulated agent | Free, ~1 s | Every push (CI, as part of the unit tests) |
| **Data source checks** — `tests/data_check.py` | Each live source still responds in the expected format | Real requests to NBU, CoinGecko, FRED | Free, ~10 s | Weekly (CI) and on demand |
| **Behaviour tests (evals)** — `tests/evals.py` | The agent's behaviour in scripted conversations | Real agent; a cheaper judge model checks plain-language criteria; exact checks in code where possible | Small API cost per run | After every prompt or model change |
| **Exploratory user testing** | Everything else: tone, usefulness, surprises | The author uses the agent for her own portfolio | — | Continuously |

## From a bug to a regression test

Every problem found in exploratory testing is logged in the [user-test log](user-test-log.md) and, where possible, turned into a behaviour test case in `tests/cases.py`. A case is a short scripted conversation:

- a starting portfolio (empty or a sample one),
- the user's messages, including what the user types at the "save changes?" prompt,
- **criteria** in plain language, checked by the judge model — behaviour, not exact wording,
- **exact checks** in code where possible, e.g. "the portfolio file was not changed", "no change was proposed".

Example: when the agent once ignored a question typed at the save prompt, the fix came with a case that types a question there and checks that (a) the agent answers it and (b) the file stays unchanged.

## Current coverage

| Area | Unit tests | Evals |
|---|---|---|
| Portfolio file and confirmation | 10 | 2 |
| Data calculations and parsing | 10 | 1 |
| Telegram formatting and splitting | 13 | — |
| Telegram bot flows (simulated) | 17 | — |
| Tone and scope (no warnings, no lectures, no forecasts, no app instructions, access) | — | 5 |
| Decisions and taxes | — | 2 |
| Current data and honest fallback | — | 1 |
| Watchlist | — | 1 |
| Briefing (slow, many searches) | — | 1 |

## Dealing with non-determinism

- Criteria describe **behaviour**, never exact phrases.
- `--repeat N` runs a case several times to tell a real regression from an unlucky run.
- A failure is first checked against the criterion itself: in the first run, one failure was a criterion that was too strict (the agent listed asset types as neutral examples), so the criterion was refined, not the prompt.
- Each run saves a report with the full conversations (`tests/reports/`, latest 20 kept), so failures can be inspected.

## Comparing prompt versions

`python -m tests.evals --system companion/prompts/archive/<old-version>.md` runs the same cases on an older prompt. This was used to verify a prompt refactor, which also uncovered two rules that an earlier edit had accidentally deleted.

## Continuous integration

- `.github/workflows/ci.yml` — unit tests on every push and pull request.
- `.github/workflows/data-sources.yml` — weekly check of the live data sources, plus a manual trigger.
- `.github/workflows/evals.yml` — behaviour tests, manual trigger only (they cost money); needs an `ANTHROPIC_API_KEY` repository secret.

## Known gaps

- The console input handling (combining pasted lines, holding typed-ahead text) was verified with scripted dry runs, not automated tests. The equivalent Telegram behaviour is covered by the bot flow tests.
- The bot flow tests simulate Telegram; behaviour against the real Telegram API is checked manually.
- Evals use a judge model, which can itself be wrong; reports are reviewed when a case fails.
- Live data sources can change format or rate-limit; the agent falls back to web search, and the weekly check reports it.
