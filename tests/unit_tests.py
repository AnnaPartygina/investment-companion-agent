"""Free, fast checks of the deterministic code and the Telegram bot flows (no API calls, no network).

Run:  python -m tests.unit_tests
"""

import asyncio
import contextlib
import io
import tempfile
from pathlib import Path

from datetime import date

from companion import data_tools, portfolio
from interfaces import telegram_format as tf

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, condition: bool) -> None:
    (PASSED if condition else FAILED).append(name)
    print(("  ✅ " if condition else "  ❌ ") + name)


def capture_tools(ask_user):
    """Builds the portfolio tools and returns them by name."""
    captured = {}
    original = portfolio.create_sdk_mcp_server

    def capture(name, tools):
        captured.update({t.name: t for t in tools})
        return original(name=name, tools=tools)

    portfolio.create_sdk_mcp_server = capture
    try:
        portfolio.build_server(ask_user)
    finally:
        portfolio.create_sdk_mcp_server = original
    return captured


async def test_portfolio() -> None:
    print("Portfolio file")
    template = portfolio.TEMPLATE_FILE.read_text(encoding="utf-8")
    filled = template.replace("|---|---|---|---|---|", "|---|---|---|---|---|\n| ОВДП | 20000 | USD | Банк | |")
    check("empty template has no holdings", not portfolio.has_holdings(template))
    check("a filled row counts as holdings", portfolio.has_holdings(filled))

    changes = portfolio.diff_lines("a\n\nb\n", "a\nc\n")
    check("diff lists removed and added lines", ("-", "b") in changes and ("+", "c") in changes)
    check("diff hides blank-line-only changes", len(changes) == 2)

    with tempfile.TemporaryDirectory() as tmp:
        portfolio.PORTFOLIO_FILE = Path(tmp) / "my-portfolio.md"
        portfolio.PORTFOLIO_FILE.write_text(template, encoding="utf-8")
        answers = iter(["так", "ні", "а що краще?", ""])
        questions: list[portfolio.Question] = []

        async def ask_user(question: portfolio.Question) -> str:
            questions.append(question)
            return next(answers)

        update = capture_tools(ask_user)["update_portfolio"].handler
        with contextlib.redirect_stdout(io.StringIO()):
            r_yes = await update({"new_content": filled, "summary": "s"})
            saved = portfolio.read() == filled.rstrip() + "\n"
            changed = filled.replace("20000", "15000")
            r_no = await update({"new_content": changed, "summary": "s"})
            after_no = portfolio.read()
            r_other = await update({"new_content": changed, "summary": "s"})
            r_empty = await update({"new_content": changed, "summary": "s"})
            r_same = await update({"new_content": after_no, "summary": "s"})

        text = lambda r: r["content"][0]["text"]
        check("'так' saves the file", saved and "Saved" in text(r_yes))
        check("'ні' does not save", "20000" in after_no and "declined" in text(r_no))
        check("other text is not saved and is passed to the agent",
              "20000" in portfolio.read() and "а що краще?" in text(r_other))
        check("empty answer does not save", "declined" in text(r_empty))
        check("identical content is reported as no change", "No changes" in text(r_same))
        check("the user is shown the summary and the changed lines",
              questions[0].summary == "s" and ("+", "| ОВДП | 20000 | USD | Банк | |") in questions[0].changes)


def test_data_tools() -> None:
    print("Data tools (calculations, no internet)")
    series = [(date(2025, 11, 20), 100.0), (date(2025, 12, 31), 110.0),
              (date(2026, 10, 21), 120.0), (date(2026, 11, 13), 125.0), (date(2026, 11, 20), 132.0)]
    c = data_tools.changes(series)
    check("latest value and date", c["latest"] == 132.0 and c["latest_date"] == "2026-11-20")
    check("7-day change", c["changes"]["7 days"]["change_pct"] == 5.6)
    check("since start of year uses 31 Dec", c["changes"]["since start of year"]["from_date"] == "2025-12-31")
    check("12-month change", c["changes"]["12 months"]["change_pct"] == 32.0)
    late = data_tools.changes([(date(2025, 11, 22), 50.0), (date(2026, 11, 20), 60.0)])
    check("history starting a few days late still gives 12 months", "12 months" in late["changes"])
    gap = data_tools.changes([(date(2026, 11, 10), 50.0), (date(2026, 11, 20), 60.0)])
    check("no 12-month figure without enough history", "12 months" not in gap["changes"])
    check("weekend uses the last earlier value",
          data_tools.value_on_or_before(series, date(2026, 11, 15)) == (date(2026, 11, 13), 125.0))

    rows = [
        {"id_api": "prices_price_cpi_", "mcrd081": "Total", "ku": None, "tzep": "PCCM_", "value": 11},
        {"id_api": "prices_price_cpi_", "mcrd081": "Total", "ku": None, "tzep": "PCPM_", "value": 1.8},
        {"id_api": "prices_price_cpi_", "mcrd081": "Total", "ku": None, "tzep": "DTPY_", "value": 10.3},
        {"id_api": "prices_price_cpi_", "mcrd081": "Total", "ku": "6", "tzep": "PCCM_", "value": 99},
        {"id_api": "prices_price_ci_", "mcrd081": "Total", "ku": None, "tzep": "PCCM_", "value": 88},
    ]
    check("inflation: national CPI only", data_tools.parse_cpi(rows) ==
          {"year_on_year_pct": 11.0, "month_on_month_pct": 1.8, "since_start_of_year_pct": 10.3})
    check("inflation: row dated 1 Nov describes October",
          data_tools.previous_month(date(2026, 11, 1)) == date(2026, 10, 1))
    fred = "observation_date,SP500\n2026-11-17,7340.53\n2026-11-18,\n2026-11-19,7323.63\n"
    check("FRED CSV skips empty days", data_tools.parse_fred_csv(fred) ==
          [(date(2026, 11, 17), 7340.53), (date(2026, 11, 19), 7323.63)])


def test_telegram_format() -> None:
    print("Telegram formatting (no network)")
    html_text = tf.markdown_to_telegram_html(
        "# Брифінг\n**Головне** і *деталі*\n- пункт\n[НБУ](https://bank.gov.ua/ua?a=1&b=2)\n5 < 6 & 7")
    check("heading and bold become <b>", "<b>Брифінг</b>" in html_text and "<b>Головне</b>" in html_text)
    check("italic and bullets", "<i>деталі</i>" in html_text and "• пункт" in html_text)
    check("links keep their address", '<a href="https://bank.gov.ua/ua?a=1&amp;b=2">НБУ</a>' in html_text)
    check("special characters are escaped", "5 &lt; 6 &amp; 7" in html_text)

    table = tf.markdown_to_telegram_html("| Актив | Сума |\n|---|---|\n| **ОВДП** | 20 000 |")
    check("tables become aligned monospace without the separator row",
          table == "<pre>Актив  Сума\nОВДП   20 000</pre>")

    paragraphs = "\n\n".join(f"Абзац {i}: " + "слово " * 150 for i in range(10))
    table_md = "| A | B |\n|---|---|\n" + "\n".join(f"| {i} | {i * 2} |" for i in range(30))
    chunks = tf.split_markdown(paragraphs + "\n\n" + table_md)
    check("long text is split under the limit", len(chunks) > 1 and all(len(c) <= tf.CHUNK_LIMIT for c in chunks))
    check("splitting keeps every paragraph", all(any(f"Абзац {i}:" in c for c in chunks) for i in range(10)))
    check("a table stays in one message", any("| A | B |" in c and "| 29 | 58 |" in c for c in chunks))
    check("one very long line is cut safely",
          all(len(c) <= 100 for c in tf.split_markdown("x" * 250, limit=100)))

    question = portfolio.Question(title="Пропоную оновити портфель", summary="Додано <готівку>",
                                  changes=[("-", "| Депозит | 50 000 | UAH | Банк | |"),
                                           ("+", "| Готівка | 1 000 | EUR | вдома | |"), ("+", "- нотатка & ще")])
    q_html = tf.question_to_html(question)
    check("save question: bold title, summary, readable changes without table pipes or code blocks",
          q_html.startswith("<b>Пропоную оновити портфель</b>") and "Додано &lt;готівку&gt;" in q_html
          and "➖ Депозит · 50 000 · UAH · Банк" in q_html and "➕ Готівка · 1 000 · EUR · вдома" in q_html
          and "➕ нотатка &amp; ще" in q_html and "<pre>" not in q_html and "|" not in q_html)
    many = portfolio.Question(title="t", changes=[("+", f"рядок {i}") for i in range(14)])
    check("a long list of changes is shortened", "… і ще 4" in tf.question_to_html(many))
    check("allowed users are read from .env text", tf.parse_allowed_users("123, 456; x, -100") == {123, 456, -100})
    check("no allowed users when empty", tf.parse_allowed_users(None) == set())


def main() -> int:
    asyncio.run(test_portfolio())
    test_data_tools()
    test_telegram_format()

    from tests import bot_tests                 # last: it replaces parts of the agent with simulations
    asyncio.run(bot_tests.run())
    passed, failed = len(PASSED) + len(bot_tests.PASSED), len(FAILED) + len(bot_tests.FAILED)
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
