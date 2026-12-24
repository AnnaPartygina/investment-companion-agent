"""Free, fast checks of the deterministic code (no API calls).

Run:  python -m tests.unit_tests
"""

import asyncio
import contextlib
import io
import tempfile
from pathlib import Path

from datetime import date

from companion import data_tools, portfolio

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

    diff = portfolio.colored_diff("a\n\nb\n", "a\nc\n")
    check("diff labels removed and added lines", "прибрати: b" in diff and "додати:   c" in diff)
    check("diff hides blank-line-only changes", diff.count("\n") == 1)

    with tempfile.TemporaryDirectory() as tmp:
        portfolio.PORTFOLIO_FILE = Path(tmp) / "my-portfolio.md"
        portfolio.PORTFOLIO_FILE.write_text(template, encoding="utf-8")
        answers = iter(["так", "ні", "а що краще?", ""])

        async def ask_user(question: str) -> str:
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


def main() -> int:
    asyncio.run(test_portfolio())
    test_data_tools()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
