import csv
import json
import logging
import math
import statistics
import time
from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import quote as url_quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

NSE = "https://www.nseindia.com"
MARKET_API = f"{NSE}/api/NextApi/apiClient/marketWatchApi"
IST = ZoneInfo("Asia/Kolkata")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-IN,en;q=0.9",
    "Referer": f"{NSE}/market-data/live-equity-market",
}
SECTORS = {
    "Automobile and Auto Components": "Automotive",
    "Fast Moving Consumer Goods": "FMCG",
    "Oil Gas & Consumable Fuels": "Energy",
    "Information Technology": "Technology",
    "Telecommunication": "Telecom",
    "Construction Materials": "Materials",
}
INDEXES = {
    "NIFTY 50": "Nifty 50", "NIFTY BANK": "Nifty Bank", "NIFTY IT": "Nifty IT",
    "INDIA VIX": "India VIX",
}

with Path(__file__).with_name("companies.csv").open(newline="", encoding="utf-8") as source:
    COMPANIES = {}
    ISINS = {}
    for row in csv.DictReader(source):
        name = row["Company Name"].removesuffix(" Ltd.")
        symbol = row["Symbol"]
        ISINS[symbol] = row["ISIN Code"]
        COMPANIES[symbol] = {"symbol": symbol, "name": name, "sector": SECTORS.get(row["Industry"], row["Industry"])}

state = {"stocks": {}, "indices": {}, "phase": "unknown", "checked_at": None}
chart_cache = {}
chart_lock = Lock()
chart_requests = {}


def get(url):
    with urlopen(Request(url, headers=HEADERS), timeout=10) as response:
        return response.read(3_000_000)


def get_json(url, **params):
    return json.loads(get(url + ("?" + urlencode(params) if params else "")))


def epoch(value):
    if not value:
        return None
    for form in ("%Y-%m-%d %H:%M:%S", "%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M"):
        try:
            return int(datetime.strptime(value, form).replace(tzinfo=IST).timestamp())
        except ValueError:
            pass
    return None


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def read_quote(row, updated_at=None):
    return {
        "price": number(row.get("lastPrice", row.get("last"))),
        "change": number(row.get("change", row.get("variation"))),
        "percent": number(row.get("pChange", row.get("percentChange"))),
        "previous_close": number(row.get("previousClose")),
        "open": number(row.get("open")),
        "high": number(row.get("dayHigh", row.get("high"))),
        "low": number(row.get("dayLow", row.get("low"))),
        "volume": number(row.get("totalTradedVolume")),
        "high_52w": number(row.get("yearHigh")),
        "low_52w": number(row.get("yearLow")),
        "updated_at": epoch(row.get("lastUpdateTime")) or updated_at,
    }


def update_market():
    global state
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {
            "stocks": pool.submit(get_json, MARKET_API, functionName="getIndicesData", symbol="NIFTY 50"),
            "indices": pool.submit(get_json, f"{NSE}/api/allIndices"),
            "phase": pool.submit(get_json, f"{NSE}/api/marketStatus"),
        }
        snapshot = {**state}
        for kind, job in jobs.items():
            try:
                payload = job.result()
                if kind == "stocks":
                    rows = payload["data"]["data"]
                    quotes = {}
                    for row in rows:
                        symbol = row["symbol"]
                        quote = read_quote(row)
                        previous = state["stocks"].get(symbol, {})
                        if quote["price"] is not None and (quote["updated_at"] or 0) >= (previous.get("updated_at") or 0):
                            quotes[symbol] = quote
                    if not quotes:
                        raise ValueError("no usable current quotes")
                    snapshot["stocks"] = {**state["stocks"], **quotes}
                    if "NIFTY 50" in snapshot["stocks"]:
                        current = snapshot["stocks"]["NIFTY 50"]
                        snapshot["indices"] = {**snapshot["indices"], "NIFTY 50": current}
                elif kind == "indices":
                    updated = epoch(payload.get("timestamp"))
                    indices = {**snapshot["indices"]}
                    for row in payload["data"]:
                        symbol = row["index"]
                        quote = read_quote(row, updated)
                        if symbol in INDEXES and quote["price"] is not None and (quote["updated_at"] or 0) > (indices.get(symbol, {}).get("updated_at") or 0):
                            indices[symbol] = quote
                    snapshot["indices"] = indices
                else:
                    session = next(row for row in payload["marketState"] if row["market"] == "Capital Market")
                    session_time = epoch(session.get("tradeDate"))
                    if session_time and abs(time.time() - session_time) < 7 * 86_400:
                        snapshot["phase"] = "open" if session["marketStatus"].strip().lower() == "open" else "closed"
                        snapshot["phase_date"] = datetime.fromtimestamp(session_time, IST).date()
                    else:
                        snapshot["phase"] = "unknown"
            except (OSError, ValueError, KeyError, StopIteration, TypeError) as error:
                logging.warning("NSE %s refresh: %s", kind, error)
    snapshot["checked_at"] = int(time.time())
    state = snapshot


def same_session(left, right):
    if not left or not right:
        return False
    return datetime.fromtimestamp(left, IST).date() == datetime.fromtimestamp(right, IST).date()


def market_snapshot():
    current = state
    stocks = [{**company, **current["stocks"].get(symbol, {})} for symbol, company in COMPANIES.items()]
    indices = [{"symbol": symbol, "name": name, **current["indices"].get(symbol, {})} for symbol, name in INDEXES.items()]
    latest = max((stock.get("updated_at") or 0 for stock in stocks), default=0) or None
    phase = current["phase"]
    now = datetime.now(IST)
    phase_date = current.get("phase_date")
    if phase == "open" and (phase_date != now.date() or now.hour * 60 + now.minute >= 15 * 60 + 30):
        phase = "unknown"
    if latest is None:
        status = "connecting" if current["checked_at"] is None else "unavailable"
    elif phase == "open":
        status = "live" if time.time() - latest < 180 else "delayed"
    else:
        status = "closed" if phase == "closed" else "snapshot"
    comparable = [stock for stock in stocks if same_session(stock.get("updated_at"), latest) and stock.get("percent") is not None]
    return {
        "stocks": stocks, "indices": indices, "updated_at": latest, "status": status, "source": "NSE",
        "checked_at": current["checked_at"],
        "breadth": {
            "up": sum(stock["percent"] > 0 for stock in comparable),
            "down": sum(stock["percent"] < 0 for stock in comparable),
            "flat": sum(stock["percent"] == 0 for stock in comparable),
            "quoted": len(comparable),
        },
    }


RANGES = {"1D": ("1d", "5m"), "5D": ("5d", "30m"), "1M": ("1mo", "1d"), "6M": ("6mo", "1d"), "1Y": ("1y", "1d")}


def history(symbol, period, *, candles=False):
    # The forecast and regime panel request the same year of data concurrently.
    key = (symbol, period, candles)
    with chart_lock:
        request = chart_requests.setdefault(key, Lock())
    with request:
        return _history(symbol, period, candles)


def _history(symbol, period, candles):
    key = (symbol, period, candles)
    ttl = 40 if period == "1D" else 120
    with chart_lock:
        existing = chart_cache.get(key)
    if existing and time.monotonic() - existing[0] < ttl:
        return existing[1]
    providers = (nse_history, yahoo_history)
    if candles:
        providers = (upstox_bars, yahoo_bars)
    intraday = candles and period in ("1D", "5D", "1M")
    best = None
    quote_time = state["stocks"].get(symbol, {}).get("updated_at")
    for provider in providers:
        try:
            result = provider(symbol, period)
            if not result["points"]:
                continue
        except (ValueError, OSError, TypeError, KeyError, IndexError) as error:
            logging.info("Chart %s %s via %s: %s", symbol, period, provider.__name__, error)
            continue
        stamp = result["points"][-1][0]
        if best is None or stamp > best["points"][-1][0]:
            best = result
        if not intraday or not quote_time:
            break
        tolerance = {"1D": 600, "5D": 2100, "1M": 7500}[period]
        if quote_time - stamp <= tolerance:
            break
    if best:
        if intraday and existing and existing[1]["points"][-1][0] > best["points"][-1][0]:
            return {**existing[1], "cached": True}
        with chart_lock:
            chart_cache[key] = (time.monotonic(), best)
        return best
    return {**existing[1], "cached": True} if existing else {"points": [], "source": None}


def six_month_cutoff(timestamp):
    end = datetime.fromtimestamp(timestamp, IST)
    year, month_index = divmod(end.year * 12 + end.month - 1 - 6, 12)
    month = month_index + 1
    return end.replace(year=year, month=month, day=min(end.day, monthrange(year, month)[1])).timestamp()


def nse_history(symbol, period):
    # NSE exposes a month and a year of daily history. Slice those series for
    # the five-session and six-month views.
    flag = "1D" if period == "1D" else "1M" if period in ("5D", "1M") else "1Y"
    payload = get_json(MARKET_API, functionName="getSymbolgraphData", identifier=f"{symbol}EQN", flag=flag)
    points = {}
    # This endpoint encodes exchange wall time in the UTC timestamp field.
    for item in payload["grapthData"]:
        if len(item) < 3 or item[2] != "NM":
            continue
        wall_time = datetime.fromtimestamp(item[0] / 1000, timezone.utc).replace(tzinfo=IST)
        price = number(item[1])
        if price and wall_time.timestamp() <= time.time() + 60:
            points[int(wall_time.timestamp())] = price
    series = sorted(points.items())
    if period == "5D":
        series = series[-5:]
    elif period == "6M" and series:
        cutoff = six_month_cutoff(series[-1][0])
        series = [point for point in series if point[0] >= cutoff]
    previous = number(payload.get("closePrice")) or state["stocks"].get(symbol, {}).get("previous_close")
    return {
        "points": series, "source": "NSE", "previous_close": previous,
        "interval": "intraday" if period == "1D" else "daily",
    }


def yahoo_history(symbol, period):
    date_range, interval = RANGES[period]
    payload = get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{url_quote(symbol)}.NS", range=date_range, interval=interval)
    series = payload["chart"]["result"][0]
    closes = series["indicators"]["quote"][0]["close"]
    points = [[stamp, price] for stamp, price in zip(series.get("timestamp", []), closes) if number(price) is not None]
    return {"points": points, "source": "Yahoo Finance", "previous_close": number(series["meta"].get("chartPreviousClose"))}


def explain(symbol, articles):
    current = state
    quote = current["stocks"].get(symbol, {})
    move = quote.get("percent")
    updated_at = quote.get("updated_at")
    sector = COMPANIES[symbol]["sector"]
    relevant = []
    for article in articles:
        impact = next((entry for entry in article["impacts"] if entry["symbol"] == symbol), None)
        if impact:
            story = {key: article[key] for key in ("id", "title", "publisher", "published_at")}
            if (
                impact["direction"] in ("Upside", "Downside", "Mixed")
                and same_session(article["published_at"], updated_at)
                and article["published_at"] <= updated_at
            ):
                story["impact"] = impact
            relevant.append(story)
        if len(relevant) == 3:
            break
    result = {"quote": quote, "sector": sector, "stories": relevant, "factors": []}
    if move is None:
        result["summary"] = "Waiting for an NSE quote to compare this stock with its previous close and the broader market."
        return result
    result["direction"] = "up" if move > 0 else "down" if move < 0 else "flat"
    direction = {"up": "higher", "down": "lower", "flat": "unchanged"}[result["direction"]]
    benchmark = current["indices"].get("NIFTY 50", {})
    broad = benchmark.get("percent")
    if broad is not None and same_session(updated_at, benchmark.get("updated_at")):
        delta = move - broad
        result["factors"].append({
            "name": "Nifty 50 comparison", "value": round(delta, 2),
            "detail": f"Nifty 50 moved {broad:+.2f}% in the same session.",
        })
    peers = [
        row["percent"] for peer, row in current["stocks"].items()
        if peer != symbol and COMPANIES.get(peer, {}).get("sector") == sector
        and row.get("percent") is not None and same_session(row.get("updated_at"), updated_at)
    ]
    if len(peers) >= 2:
        median = statistics.median(peers)
        result["factors"].append({
            "name": "Sector peer comparison", "value": round(move - median, 2),
            "detail": f"Median move across {len(peers)} other tracked {sector.lower()} stocks was {median:+.2f}%.",
        })
        if move * median > 0 and abs(move - median) < 0.7:
            context = "Its move broadly tracks the sector peers, suggesting a possible sector-wide influence."
        elif abs(move - median) >= 0.5:
            context = f"It is moving {'stronger' if move > median else 'weaker'} than its tracked sector peers."
        else:
            context = "The sector peer comparison shows limited evidence of a broad move."
    elif result["factors"]:
        delta = result["factors"][0]["value"]
        context = "It is tracking the broader index closely." if abs(delta) < 0.15 else f"It is {'outperforming' if delta > 0 else 'underperforming'} the Nifty 50."
    else:
        context = "Comparable market data is currently unavailable."
    result["summary"] = f"{symbol} is {direction} versus its previous close. {context}"
    return result


def start_loop(task, seconds):
    def run():
        while True:
            try:
                task()
            except Exception:
                logging.exception("Refresh failed for %s", task.__name__)
            time.sleep(seconds)
    Thread(target=run, name=task.__name__, daemon=True).start()


def session_bars(bars, period):
    """Group by trading date first so an overnight gap never becomes a candle."""
    minutes = 30 if period == "5D" else 120
    sessions = {}
    for stamp, opening, high, low, close in bars:
        local = datetime.fromtimestamp(stamp, IST)
        session = sessions.setdefault(local.date(), {})
        # NSE opens at 09:15. The last bucket may be shorter at the close.
        bucket = (local.hour * 60 + local.minute - 555) // minutes
        if bucket not in session:
            session[bucket] = [stamp, opening, high, low, close]
        else:
            candle = session[bucket]
            candle[2] = max(candle[2], high)
            candle[3] = min(candle[3], low)
            candle[4] = close
    days = list(sessions.values())
    if period == "5D":
        days = days[-5:]
    return [bar for day in days for bar in day.values()]


def candle_series(symbol, period, rows, source, previous=None):
    """OHLC bars ordered by timestamp. Weekly timestamps mark the last included session."""
    valid = {}
    now = time.time()
    for stamp, *raw in rows:
        opening, high, low, close = map(number, raw)
        if not all((opening, high, low, close)) or stamp > now + 60:
            continue
        if 0 < low <= min(opening, close) <= max(opening, close) <= high:
            valid[stamp] = [stamp, opening, high, low, close]
    bars = [valid[t] for t in sorted(valid)]
    if not bars:
        return {"points": []}
    last = datetime.fromtimestamp(bars[-1][0], IST)
    # Yahoo can append an official closing tick after the final trading bar.
    if (period in ("1D", "5D", "1M") and source == "Yahoo Finance" and len(bars) > 1
            and last.strftime("%H:%M") == "15:30" and bars[-1][2] == bars[-1][3]
            and bars[-1][0] - bars[-2][0] <= 900):
        bars.pop()
    interval = "Daily"
    if period == "1D":
        interval = "5 min"
        bars = [b for b in bars if datetime.fromtimestamp(b[0], IST).date() == last.date()]
    elif period in ("5D", "1M"):
        interval = "30 min" if period == "5D" else "2 hr"
        bars = session_bars(bars, period)
    elif period in ("6M", "1Y"):
        interval = "Weekly"
        cutoff = six_month_cutoff(bars[-1][0]) if period == "6M" else 0
        weeks = {}
        for stamp, opening, high, low, close in bars:
            if stamp < cutoff:
                continue
            week = datetime.fromtimestamp(stamp, IST).isocalendar()[:2]
            bar = weeks.setdefault(week, [stamp, opening, high, low, close])
            bar[0], bar[2], bar[3], bar[4] = stamp, max(high, bar[2]), min(low, bar[3]), close
        bars = list(weeks.values())
    return {"candles": bars, "points": [[b[0], b[4]] for b in bars], "source": source,
            "interval": interval, "previous_close": previous or state["stocks"].get(symbol, {}).get("previous_close")}


def yahoo_bars(symbol, period):
    span, step = {"1D": ("1d", "5m"), "5D": ("5d", "15m"), "1M": ("1mo", "15m")}.get(period, ("1y", "1d"))
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{url_quote(symbol)}.NS"
    series = get_json(url, range=span, interval=step)["chart"]["result"][0]
    quote = series["indicators"]["quote"][0]
    rows = zip(series["timestamp"], *(quote[key] for key in ("open", "high", "low", "close")))
    return candle_series(symbol, period, rows, "Yahoo Finance", number(series["meta"].get("chartPreviousClose")))


def upstox_bars(symbol, period):
    end = datetime.now(IST).date()
    start = end - timedelta(days={"1D": 7, "5D": 20, "1M": 30}.get(period, 365))
    step = {"1D": "minutes/5", "5D": "minutes/30", "1M": "hours/2"}.get(period, "days/1")
    base = "https://api.upstox.com/v3/historical-candle"
    instrument = f"NSE_EQ%7C{ISINS[symbol]}/{step}"
    today = []
    if period in ("1D", "5D", "1M"):
        try:
            live = get_json(f"{base}/intraday/{instrument}")["data"]["candles"]
            today = [b for b in live if datetime.fromisoformat(b[0]).astimezone(IST).date() == end]
        except (ValueError, OSError, TypeError, KeyError, IndexError) as error:
            logging.info("Upstox intraday %s: %s", symbol, error)
    data = []
    if period != "1D" or not today:
        data = get_json(f"{base}/{instrument}/{end}/{start}")["data"]["candles"]
    # candle_series deduplicates by timestamp, preferring the intraday update.
    data = data + today
    rows = ((int(datetime.fromisoformat(b[0]).timestamp()), *b[1:5]) for b in data)
    return candle_series(symbol, period, rows, "Upstox")
