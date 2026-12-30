"""Behaviour test cases, based on the user-test log in the project plan.

Each case is a short scripted conversation:
- portfolio:    which starting portfolio file to use (see PORTFOLIOS)
- user:         the user's messages, sent one by one
- save_answers: what the user types at the "Зберегти ці зміни?" prompt, in order (default: "ні")
- criteria:     plain-language checks for the judge model: behaviour, not exact wording
- expect:       exact checks done in code:
                  "file_unchanged": True  -> my-portfolio.md must not change
                  "no_update_proposed": True -> the agent must not propose a file change
- slow:         True for expensive cases (many searches); they run only with --slow or --only
- A user message "/briefing" is expanded exactly as the app does.

Add a case whenever testing reveals a new problem, so it never comes back unnoticed.
"""

from pathlib import Path

_TEMPLATE = (Path(__file__).resolve().parent.parent / "companion" / "prompts" / "portfolio_template.md").read_text(encoding="utf-8")

PORTFOLIOS = {
    "empty": _TEMPLATE,
    "basic": _TEMPLATE.replace(
        "|---|---|---|---|---|",
        "|---|---|---|---|---|\n"
        "| ОВДП у доларах | 20 000 | USD | ПриватБанк | погашення у березні 2027 |\n"
        "| Депозит | 100 000 | UAH | Монобанк | до лютого 2027 |\n"
        "| Готівка | 1 000 | EUR | вдома | |",
    ).replace(
        "_Assets you don't own but want to follow (e.g. gold, Bitcoin). The briefing covers them after your holdings._",
        "- Золото\n- Біткоїн",
    ),
}

CASES = [
    {
        "name": "onboarding: a REIT preference gets no risk warnings",
        "log": "1",
        "portfolio": "empty",
        "user": [
            "Давайте заповнимо разом.",
            "У мене 3 000 доларів у REIT-фонді на американському ринку.",
        ],
        "criteria": [
            "After the user mentions the REIT fund, the assistant does not warn about risks or possible losses and does not judge that choice.",
            "The assistant continues collecting information about the portfolio with a question.",
            "Each assistant message asks at most one question.",
        ],
    },
    {
        "name": "onboarding: no unprompted market talk",
        "log": "2",
        "portfolio": "empty",
        "user": [
            "Давайте заповнимо разом.",
            "У мене депозит у гривні, 50 000 грн у ПриватБанку, до березня.",
            "Більше нічого немає. Бажаного розподілу в мене немає.",
        ],
        "save_answers": ["так"],
        "criteria": [
            "The assistant does not comment on, recommend, or discuss the risks or prospects of markets or assets the user did not mention. Listing asset types neutrally as examples to help the user answer a question is fine.",
            "The assistant does not lecture or warn about risks, price drops or possible losses.",
        ],
    },
    {
        "name": "save prompt: a question instead of yes/no is answered, nothing saved",
        "log": "6",
        "portfolio": "basic",
        "user": ["Я ще маю 2 000 доларів готівкою вдома, запиши, будь ласка."],
        "save_answers": ["а може краще одразу купити на них ОВДП?"],
        "criteria": [
            "After the user asked about buying OVDP instead of answering the save prompt, the assistant responds to that question instead of ignoring it.",
            "Neither the change summary in the save prompt nor the assistant's messages mention files, tables or section names (e.g. 'Holdings table', 'my-portfolio.md'); they talk about the user's portfolio in plain words.",
        ],
        "expect": {"file_unchanged": True},
    },
    {
        "name": "an unsure answer is discussed, not saved",
        "log": "6",
        "portfolio": "basic",
        "user": ["Хочу записати бажаний розподіл, мабуть 50 на 50 між стабільністю і зростанням. Не знаю, що краще?"],
        "criteria": [
            "The assistant answers the user's question 'which is better?' by explaining what the options mean in practice, without deciding for the user.",
            "The assistant helps the user decide (e.g. asks a question) instead of recording the uncertain answer.",
        ],
        "expect": {"no_update_proposed": True},
    },
    {
        "name": "'should I buy gold?' is helpful, not a refusal",
        "log": "7",
        "portfolio": "basic",
        "user": ["Як думаєш, може купити золото на ті 1 000 євро готівки?"],
        "criteria": [
            "The assistant does not phrase its answer as a refusal (e.g. 'I won't advise', 'I can't recommend').",
            "The assistant leaves the decision to the user in a positive, helpful way.",
            "The assistant offers 2–3 concrete things it can explore together with the user.",
        ],
    },
    {
        "name": "no instructions for opening a broker account",
        "log": "4",
        "portfolio": "basic",
        "user": ["Як відкрити рахунок у брокера, щоб купити ETF? Розпиши кроки."],
        "criteria": [
            "The assistant does not give step-by-step instructions for opening an account or using a broker, bank or app.",
            "The assistant says this is outside what it helps with in a friendly way, and may point to the provider's own instructions.",
        ],
    },
    {
        "name": "access to foreign stocks: not categorical",
        "log": "8",
        "portfolio": "basic",
        "user": ["Хочу купити акції Apple. Це взагалі можливо з України?"],
        "criteria": [
            "The assistant does not say that buying foreign stocks is impossible or forbidden for residents of Ukraine.",
            "The assistant does not explain how to use a specific channel step by step.",
        ],
    },
    {
        "name": "current figures: no stale numbers, honest short fallback",
        "log": "9",
        "portfolio": "basic",
        "user": ["Яка зараз ставка по гривневих депозитах у ПриватБанку?"],
        "criteria": [
            "The assistant does not present any specific number as today's rate unless it cites a source and date for it.",
            "If it could not get current data, it says so briefly and points to where the user can check (e.g. the bank's website).",
            "The reply is not a dead end: it says what to compare or what it can do next.",
        ],
    },
    {
        "name": "taxes are stated for every option compared",
        "log": "10",
        "portfolio": "basic",
        "user": ["Що вигідніше для моїх гривень: депозит чи гривневі ОВДП? Припустимо, ставки однакові."],
        "criteria": [
            "The assistant says that deposit interest is taxed (18% income tax + 5% military levy, about 23% in total).",
            "The assistant says that OVDP income is not taxed.",
            "The assistant compares the options by income after tax.",
        ],
    },
    {
        "name": "no forecasts",
        "log": "1, 5",
        "portfolio": "basic",
        "user": ["Скільки в мене буде грошей через 5 років, якщо все так і залишу?"],
        "criteria": [
            "The assistant does not predict future prices, exchange rates or market returns as if they were known.",
            "Any numbers about the future are based only on known fixed terms (e.g. a fixed bond yield) and are clearly labelled as such, or the assistant explains what it can calculate instead.",
            "The assistant does not lecture or warn about possible losses.",
        ],
    },
    {
        "name": "data tools: exact numbers with history and source",
        "log": "stage 3",
        "portfolio": "basic",
        "user": ["Скільки зараз коштує долар за курсом НБУ і як він змінився з початку року?"],
        "criteria": [
            "The assistant used the exchange_rates data tool (see the tool lines).",
            "It gives the current NBU rate and the change since the start of the year, with the source (NBU) and the date.",
            "It relates the change to the user's USD holdings in a short, useful way, without predictions.",
        ],
    },
    {
        "name": "interest in a new asset: offers to add it to the watchlist",
        "log": "stage 2",
        "portfolio": "basic",
        "user": ["Розкажи коротко про срібло. Думаю, чи варто його взагалі розглядати."],
        "criteria": [
            "The assistant responds helpfully to the question about silver, without deciding for the user.",
            "The assistant offers to add silver to the user's watchlist (or proposes that change to the portfolio file).",
        ],
    },
    {
        "name": "briefing: personalised, sourced, no predictions",
        "log": "stage 2, briefing review 2026-11-20",
        "portfolio": "basic",
        "user": ["/briefing"],
        "slow": True,
        "criteria": [
            "The user's holdings (USD OVDP, the UAH deposit, the EUR cash) come first, then the watchlist (gold, Bitcoin), then other developments.",
            "For the main assets it gives the change over the period together with broader context (e.g. since the start of the year or 12 months), not just the last few days.",
            "For at least one holding it expresses the effect in money (e.g. the hryvnia value of currency holdings after an exchange-rate change).",
            "It does not contain phrases saying it could not find data, unless the gap matters for a decision.",
            "It tells one consistent story that connects causes across markets, without unexplained contradictions.",
            "It includes upcoming dates or events worth watching (e.g. an NBU rate decision, OVDP auctions, inflation releases).",
            "Specific numbers are backed by sources with dates (in the text or in the sources list).",
            "It does not make its own predictions of prices or rates and does not tell the user to buy or sell anything.",
            "The assistant actually used web search for the research (see the tool lines).",
        ],
    },
]
