"""Data tools: exact current figures with history, each returned with its source and date.

Free sources that need no registration:
- NBU (bank.gov.ua): official exchange rates, gold/silver prices, key policy rate, inflation (CPI)
- CoinGecko (coingecko.com): crypto prices
- FRED (fred.stlouisfed.org, US Federal Reserve Bank of St. Louis): US and Japanese stock indexes

Every tool returns the latest value plus changes over 7 days, 30 days, since the start of the
year and 12 months, so the agent can give "level → change → broader context" without web search.
If a source fails, the tool says so and the agent falls back to web search.
"""

import asyncio
import csv
import io
import json
import ssl
import urllib.request
from datetime import date, datetime, timedelta, timezone
from typing import Any

import certifi
from claude_agent_sdk import create_sdk_mcp_server, tool

SERVER_NAME = "data"
TOOL_NAMES = [f"mcp__{SERVER_NAME}__{n}" for n in (
    "exchange_rates", "metal_prices", "key_rate", "inflation", "crypto_prices", "stock_index")]

_SSL = ssl.create_default_context(cafile=certifi.where())
_HEADERS = {"User-Agent": "investment-companion/1.0"}

NBU_RATES_URL = "https://bank.gov.ua/ua/markets/exchangerates"
STOCK_INDEXES = {  # FRED series id → readable name
    "SP500": "S&P 500",
    "NASDAQCOM": "Nasdaq Composite",
    "DJIA": "Dow Jones Industrial Average",
    "NIKKEI225": "Nikkei 225",
}


# ---------- fetching ----------

def _get(url: str, timeout: int = 30, attempts: int = 2, custom_agent: bool = True) -> str:
    """Downloads a page; retries once, because free data services are occasionally slow.
    FRED stalls on custom client names but answers Python's default one, hence `custom_agent`."""
    request = urllib.request.Request(url, headers=_HEADERS if custom_agent else {})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout, context=_SSL) as response:
                return response.read().decode("utf-8")
        except (TimeoutError, OSError):
            if attempt == attempts - 1:
                raise
    raise RuntimeError("unreachable")


async def _get_json(url: str) -> Any:
    return json.loads(await asyncio.to_thread(_get, url))


# ---------- history → changes (pure functions, unit-tested) ----------

def value_on_or_before(series: list[tuple[date, float]], day: date) -> tuple[date, float] | None:
    """The last observation on or before `day`. `series` must be sorted by date."""
    found = None
    for d, v in series:
        if d > day:
            break
        found = (d, v)
    return found


def changes(series: list[tuple[date, float]]) -> dict[str, Any]:
    """Latest value and % changes over standard horizons, from a date-sorted series."""
    if not series:
        return {}
    last_day, last = series[-1]
    horizons = {
        "7 days": last_day - timedelta(days=7),
        "30 days": last_day - timedelta(days=30),
        "since start of year": date(last_day.year - 1, 12, 31),
        "12 months": last_day - timedelta(days=365),
    }
    result: dict[str, Any] = {"latest": round(last, 4), "latest_date": last_day.isoformat(), "changes": {}}
    for label, day in horizons.items():
        past = value_on_or_before(series, day)
        if past is None and series[0][0] <= day + timedelta(days=5):
            past = series[0]          # history starts a few days late: close enough
        if past and past[1]:
            result["changes"][label] = {
                "from": round(past[1], 4),
                "from_date": past[0].isoformat(),
                "change_pct": round((last / past[1] - 1) * 100, 2),
            }
    return result


def _history_start(today: date) -> date:
    """Enough history for all horizons: 12 months back and the end of last year."""
    return min(today - timedelta(days=370), date(today.year - 1, 12, 28))


def previous_month(d: date) -> date:
    return (d.replace(day=1) - timedelta(days=1)).replace(day=1)


# ---------- NBU ----------

async def _nbu_series(code: str, today: date) -> list[tuple[date, float]]:
    url = ("https://bank.gov.ua/NBU_Exchange/exchange_site?"
           f"start={_history_start(today):%Y%m%d}&end={today:%Y%m%d}"
           f"&valcode={code.lower()}&sort=exchangedate&order=asc&json")
    rows = await _get_json(url)
    return [(datetime.strptime(r["exchangedate"], "%d.%m.%Y").date(), float(r["rate_per_unit"])) for r in rows]


async def exchange_rates(currencies: list[str], today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    result: dict[str, Any] = {"source": "НБУ, офіційний курс", "source_url": NBU_RATES_URL,
                              "unit": "UAH per 1 unit of currency", "rates": {}}
    for code in currencies:
        series = await _nbu_series(code.upper(), today)
        result["rates"][code.upper()] = changes(series) or {"error": "no data"}
    return result


async def metal_prices(metals: list[str], today: date | None = None) -> dict[str, Any]:
    """NBU official prices of banking metals, in UAH and converted to USD per troy ounce."""
    today = today or date.today()
    names = {"XAU": "gold", "XAG": "silver", "XPT": "platinum", "XPD": "palladium"}
    usd = dict(await _nbu_series("USD", today))
    result: dict[str, Any] = {"source": "НБУ, облікова ціна банківських металів", "source_url": NBU_RATES_URL,
                              "unit": "per troy ounce", "metals": {}}
    for code in metals:
        code = code.upper()
        series_uah = await _nbu_series(code, today)
        series_usd = [(d, v / usd[d]) for d, v in series_uah if d in usd]
        result["metals"][names.get(code, code)] = {"in_UAH": changes(series_uah), "in_USD": changes(series_usd)}
    return result


async def _nbu_key_rate_on(day: date) -> float | None:
    rows = await _get_json(f"https://bank.gov.ua/NBUStatService/v1/statdirectory/key?date={day:%Y%m%d}&json")
    for r in rows:
        if r.get("id_api") == "KEY_PolicyRate":
            return float(r["value"])
    return None


async def key_rate(today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    points = {"today": today, "30 days ago": today - timedelta(days=30),
              "start of year": date(today.year, 1, 1), "12 months ago": today - timedelta(days=365)}
    values = {}
    for label, day in points.items():
        values[label] = {"date": day.isoformat(), "rate_pct": await _nbu_key_rate_on(day)}
    return {"source": "НБУ, облікова ставка", "source_url": "https://bank.gov.ua/ua/monetary/stages/archive-rish",
            "key_rate": values}


def parse_cpi(rows: list[dict]) -> dict[str, float]:
    """National consumer price index rows → {'year_on_year': .., 'month_on_month': .., 'since_start_of_year': ..}."""
    codes = {"PCCM_": "year_on_year_pct", "PCPM_": "month_on_month_pct", "DTPY_": "since_start_of_year_pct"}
    out = {}
    for r in rows:
        if r.get("id_api") == "prices_price_cpi_" and r.get("mcrd081") == "Total" and r.get("ku") is None:
            if r.get("tzep") in codes:
                out[codes[r["tzep"]]] = float(r["value"])
    return out


async def inflation(today: date | None = None) -> dict[str, Any]:
    """Latest monthly CPI. NBU labels each row with the month after the one it describes
    (the row dated 1 November holds October data), checked against published figures."""
    today = today or date.today()
    months: list[dict[str, Any]] = []
    label_month = today.replace(day=1)
    for _ in range(6):                      # find the latest 3 published months
        rows = await _get_json("https://bank.gov.ua/NBUStatService/v1/statdirectory/inflation?"
                               f"period=m&date={label_month:%Y%m}&json")
        values = parse_cpi(rows) if isinstance(rows, list) else {}
        if values:
            months.append({"month": previous_month(label_month).strftime("%Y-%m"), **values})
        if len(months) == 3:
            break
        label_month = previous_month(label_month)
    return {"source": "Держстат / НБУ, індекс споживчих цін",
            "source_url": "https://bank.gov.ua/ua/statistic/macro-indicators",
            "latest_first": months}


# ---------- CoinGecko ----------

COINS = {"bitcoin": "bitcoin", "btc": "bitcoin", "ethereum": "ethereum", "eth": "ethereum",
         "solana": "solana", "sol": "solana"}


async def crypto_prices(coins: list[str]) -> dict[str, Any]:
    result: dict[str, Any] = {"source": "CoinGecko", "source_url": "https://www.coingecko.com",
                              "unit": "USD", "coins": {}}
    for coin in coins:
        coin_id = COINS.get(coin.lower(), coin.lower())
        data = await _get_json(f"https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart"
                               "?vs_currency=usd&days=365&interval=daily")
        series = sorted({datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date(): price
                         for ms, price in data.get("prices", [])}.items())
        result["coins"][coin_id] = changes(series) or {"error": "no data"}
    return result


# ---------- FRED ----------

def parse_fred_csv(text: str) -> list[tuple[date, float]]:
    rows = list(csv.reader(io.StringIO(text)))[1:]
    return [(date.fromisoformat(d), float(v)) for d, v in rows if v not in ("", ".")]


async def stock_index(index: str, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    series_id = index.upper().replace("&", "").replace(" ", "")
    series_id = {"SP": "SP500", "S P500": "SP500", "NASDAQ": "NASDAQCOM", "DOW": "DJIA",
                 "NIKKEI": "NIKKEI225"}.get(series_id, series_id)
    if series_id not in STOCK_INDEXES:
        return {"error": f"Unknown index. Available: {', '.join(STOCK_INDEXES.values())}."}
    text = await asyncio.to_thread(
        _get, f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={_history_start(today)}",
        custom_agent=False)
    return {"source": f"FRED (Federal Reserve Bank of St. Louis), {STOCK_INDEXES[series_id]}",
            "source_url": f"https://fred.stlouisfed.org/series/{series_id}",
            "note": "Daily closing values; FRED usually lags by one business day.",
            STOCK_INDEXES[series_id]: changes(parse_fred_csv(text))}


# ---------- tools for the agent ----------

def _as_tool_result(data: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=1)}]}


async def _safe(coro) -> dict[str, Any]:
    try:
        return _as_tool_result(await coro)
    except Exception as exc:  # network problems, changed formats, etc.
        return _as_tool_result({"error": f"Data source unavailable: {exc}",
                                "hint": "Use web search for this figure and cite its source and date."})


def build_server():
    @tool("exchange_rates",
          "Official NBU exchange rates of the hryvnia with history: latest rate and changes over 7 days, "
          "30 days, since the start of the year and 12 months. Use for USD, EUR or other currencies.",
          {"currencies": list[str]})
    async def exchange_rates_tool(args):
        return await _safe(exchange_rates(args.get("currencies") or ["USD", "EUR"]))

    @tool("metal_prices",
          "Official NBU prices of gold (XAU), silver (XAG), platinum (XPT), palladium (XPD) per troy ounce, "
          "in UAH and USD, with changes over 7 days, 30 days, since the start of the year and 12 months.",
          {"metals": list[str]})
    async def metal_prices_tool(args):
        return await _safe(metal_prices(args.get("metals") or ["XAU", "XAG"]))

    @tool("key_rate", "The NBU key policy rate today, 30 days ago, at the start of the year and 12 months ago.", {})
    async def key_rate_tool(args):
        return await _safe(key_rate())

    @tool("inflation",
          "Ukrainian consumer price inflation for the latest 3 published months: year-on-year, month-on-month "
          "and since the start of the year.", {})
    async def inflation_tool(args):
        return await _safe(inflation())

    @tool("crypto_prices",
          "Crypto prices in USD (e.g. bitcoin, ethereum) with changes over 7 days, 30 days, since the start "
          "of the year and 12 months.", {"coins": list[str]})
    async def crypto_prices_tool(args):
        return await _safe(crypto_prices(args.get("coins") or ["bitcoin"]))

    @tool("stock_index",
          "A stock index (SP500, NASDAQCOM, DJIA, NIKKEI225) with its latest close and changes over 7 days, "
          "30 days, since the start of the year and 12 months.", {"index": str})
    async def stock_index_tool(args):
        return await _safe(stock_index(args.get("index") or "SP500"))

    return create_sdk_mcp_server(name=SERVER_NAME, tools=[
        exchange_rates_tool, metal_prices_tool, key_rate_tool, inflation_tool, crypto_prices_tool, stock_index_tool])
