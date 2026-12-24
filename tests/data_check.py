"""Free check that every live data source still works (no Claude API calls).

Run:  python -m tests.data_check

Free data services sometimes change their format or go down. If a source fails here,
the agent falls back to web search for it, but it's worth knowing.
"""

import asyncio
import time

from companion import data_tools

CHECKS = [
    ("NBU exchange rates (USD, EUR)", lambda: data_tools.exchange_rates(["USD", "EUR"]),
     lambda r: r["rates"]["USD"]["latest"] > 0 and "since start of year" in r["rates"]["EUR"]["changes"]),
    ("NBU gold and silver", lambda: data_tools.metal_prices(["XAU", "XAG"]),
     lambda r: r["metals"]["gold"]["in_USD"]["latest"] > 0 and r["metals"]["silver"]["in_UAH"]["latest"] > 0),
    ("NBU key rate", lambda: data_tools.key_rate(),
     lambda r: r["key_rate"]["today"]["rate_pct"] is not None),
    ("Inflation (CPI)", lambda: data_tools.inflation(),
     lambda r: len(r["latest_first"]) >= 1 and "year_on_year_pct" in r["latest_first"][0]),
    ("CoinGecko Bitcoin", lambda: data_tools.crypto_prices(["bitcoin"]),
     lambda r: r["coins"]["bitcoin"]["latest"] > 0 and "12 months" in r["coins"]["bitcoin"]["changes"]),
    ("FRED S&P 500", lambda: data_tools.stock_index("SP500"),
     lambda r: r["S&P 500"]["latest"] > 0),
]


async def main() -> int:
    failed = 0
    for name, run, ok in CHECKS:
        start = time.time()
        try:
            result = await run()
            good = ok(result)
            failed += 0 if good else 1
            print(f"  {'✅' if good else '❌'} {name} ({time.time() - start:.1f}s)" + ("" if good else f": {result}"))
        except Exception as exc:
            failed += 1
            print(f"  ❌ {name}: {exc}")
    print(f"\n{len(CHECKS) - failed}/{len(CHECKS)} sources OK")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
