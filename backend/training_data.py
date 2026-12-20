"""Build a chronological series from long history and the existing NSE feed."""
import logging
import time
from datetime import datetime, timedelta
from threading import Lock

from . import market

_cache = {}
_index_backup_lock = Lock()
_locks = {symbol: Lock() for symbol in [*market.COMPANIES, "^NSEI"]}


def download(ticker):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + market.url_quote(ticker)
    result = market.get_json(url, range="5y", interval="1d")["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    rows = {}
    for i, stamp in enumerate(result["timestamp"]):
        day = datetime.fromtimestamp(stamp, market.IST).date().isoformat()
        bar = tuple(market.number(quote[k][i]) for k in ("open", "high", "low", "close", "volume"))
        if all(v is not None and v > 0 for v in bar[:4]):
            rows[day] = bar
    return rows


def cached(symbol, through):
    if symbol not in _locks:
        return {}
    with _locks[symbol]:
        now = time.monotonic()
        expiry, requested, rows = _cache.get(symbol, (0, None, {}))
        if requested == through and now < expiry:
            return rows
        try:
            fresh = download(symbol if symbol == "^NSEI" else symbol + ".NS")
            if not fresh:
                raise ValueError("No historical bars")
            rows = fresh
            ttl = 21600 if through in rows else 900
        except (OSError, TypeError, ValueError, KeyError, IndexError) as error:
            logging.warning("Extended history for %s: %s", symbol, error)
            ttl = 900
        _cache[symbol] = (now + ttl, through, rows)
        return rows


def download_index_backup(through):
    end = datetime.fromisoformat(through).date()
    start = end - timedelta(days=365)
    url = f"https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/days/1/{end}/{start}"
    bars = market.get_json(url)["data"]["candles"]
    rows = {}
    for stamp, opening, high, low, close, *_ in bars:
        day = datetime.fromisoformat(stamp).astimezone(market.IST).date().isoformat()
        price = market.number(close)
        if day <= through and price and price > 0:
            rows[day] = (None, None, None, price, None)
    return rows


def regime_index(days):
    through = max(days)
    primary = cached("^NSEI", through)
    available = sum(day <= through for day in primary)
    missing = set(sorted(days)[-60:]) - primary.keys()
    if available >= 110 and not missing:
        return primary, "Yahoo Finance"

    key = "Upstox Nifty 50"
    with _index_backup_lock:
        now = time.monotonic()
        expiry, requested, backup = _cache.get(key, (0, None, {}))
        if now >= expiry or requested != through:
            try:
                fresh = download_index_backup(through)
                if fresh:
                    backup = fresh
            except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
                logging.warning("Nifty 50 history via Upstox: %s", error)
            ttl = 21600 if through in backup and len(backup) >= 110 else 900
            _cache[key] = (now + ttl, through, backup)

    if not backup:
        return primary, "Yahoo Finance" if primary else "Unavailable"
    if not primary:
        return backup, "Upstox"
    return {**backup, **primary}, "Yahoo Finance + Upstox"


def merge(recent, extended, benchmark):
    """NSE closes take precedence on overlaps, including special trading days."""
    through = max(recent)
    rows = {}
    for day, bar in extended.items():
        if day <= through and bar[4] and bar[4] > 0:
            rows[day] = bar
    for day, price in recent.items():
        old = rows.get(day)
        if old and abs(old[3] - price) < .02:
            rows[day] = (*old[:3], price, old[4])
        else:
            # Don't mix a corrected close with incompatible high/low data.
            rows[day] = (None, None, None, price, None)
    days = sorted(rows)
    bars = tuple((*rows[d], benchmark[d][3] if d in benchmark else None) for d in days)
    return days, bars


def inputs(symbol, recent):
    through = max(recent)
    extended = cached(symbol, through)
    benchmark = cached("^NSEI", through) if extended else {}
    return merge(recent, extended, benchmark)
