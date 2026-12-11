import hashlib
import html
import logging
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from functools import lru_cache
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .market import COMPANIES, HEADERS, get

FEEDS = {
    "Mint": "https://www.livemint.com/rss/markets",
    "The Economic Times": "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
}
ALIASES = {
    "ADANIENT": ["Adani Enterprises"], "ADANIPORTS": ["Adani Ports"],
    "APOLLOHOSP": ["Apollo Hospitals"], "BAJAJ-AUTO": ["Bajaj Auto"],
    "BAJFINANCE": ["Bajaj Finance"], "BAJAJFINSV": ["Bajaj Finserv"],
    "BEL": ["Bharat Electronics"], "BHARTIARTL": ["Bharti Airtel", "Airtel"],
    "BSE": ["BSE Ltd", "BSE shares", "BSE stock", "BSE Ltd shares"],
    "COALINDIA": ["Coal India"], "DRREDDY": ["Dr Reddy", "Dr. Reddy"],
    "EICHERMOT": ["Eicher Motors"], "ETERNAL": ["Eternal", "Zomato", "Blinkit"],
    "GRASIM": ["Grasim"], "HCLTECH": ["HCL Technologies", "HCL Tech"],
    "HDFCLIFE": ["HDFC Life"], "HINDALCO": ["Hindalco"],
    "HINDUNILVR": ["Hindustan Unilever", "HUL"], "INDIGO": ["InterGlobe Aviation", "IndiGo"],
    "JIOFIN": ["Jio Financial", "Jio Finance"], "JSWSTEEL": ["JSW Steel"],
    "KOTAKBANK": ["Kotak Mahindra Bank", "Kotak Bank"],
    "LT": ["Larsen & Toubro", "Larsen and Toubro", "L&T"],
    "M&M": ["Mahindra & Mahindra", "Mahindra and Mahindra"],
    "MARUTI": ["Maruti Suzuki", "Maruti"], "MAXHEALTH": ["Max Healthcare"],
    "NESTLEIND": ["Nestlé India", "Nestle India"],
    "ONGC": ["Oil and Natural Gas Corporation"],
    "POWERGRID": ["Power Grid", "PowerGrid"],
    "RELIANCE": ["Reliance Industries", "RIL", "Reliance shares", "Reliance stock"],
    "SBILIFE": ["SBI Life"], "SBIN": ["State Bank of India", "SBI shares", "SBI stock", "SBI"],
    "SHRIRAMFIN": ["Shriram Finance"], "SUNPHARMA": ["Sun Pharma", "Sun Pharmaceutical"],
    "TCS": ["Tata Consultancy Services", "Tata Consultancy"],
    "TECHM": ["Tech Mahindra", "TechM"], "TITAN": ["Titan Company", "Titan shares", "Titan stock", "Titan"],
    "TMPV": ["Tata Motors Passenger Vehicles", "Tata Motors PV"],
    "TRENT": ["Trent", "Trent shares"], "ULTRACEMCO": ["UltraTech Cement", "UltraTech"],
}
MARKET_NAME = re.compile(
    r"\b(?:Nifty\s*50|Nifty(?!\s+(?:Bank|IT|Next|Midcap|Smallcap|Auto|Metal|FMCG|Pharma|Energy))"
    r"|Sensex|Dalal Street|Indian equities|Indian stock market)\b",
    re.I,
)
EXCLUDED_TICKERS = {"BSE", "LT", "RELIANCE", "SBIN", "TMPV", "TITAN", "TRENT", "ETERNAL"}


def name_pattern(symbol, company):
    terms = [*ALIASES.get(symbol, [])]
    if symbol != "BSE":
        terms.append(company["name"])
    aliases = sorted(set(terms), key=len, reverse=True)
    named = "|".join(
        re.escape(term) + (r"(?!\s+(?:Life|Cards?|Mutual))" if term == "SBI" else "")
        for term in aliases
    )
    if symbol not in EXCLUDED_TICKERS:
        named += f"|{re.escape(symbol)}"
    return re.compile(r"(?<![\w])(?:" + named + r")(?![\w])", re.I)


PATTERNS = {symbol: name_pattern(symbol, company) for symbol, company in COMPANIES.items()}

RULES = [
    (
        "Upside", "Earnings",
        r"\b(?:beat(?:s|ing)? (?:estimates|expectations)|better.than.expected|raises? (?:its )?(?:profit |revenue )?guidance|(?:profit|revenue|earnings) (?:rises?|soars?|jump(?:s|ed)?|surges?|grows?|increases?))\b",
        "Stronger results or guidance can support expectations for future earnings.",
    ),
    (
        "Downside", "Earnings",
        r"\b(?:miss(?:es|ed)? (?:estimates|expectations)|cuts? (?:its )?(?:profit |revenue )?guidance|(?:profit|revenue|earnings) (?:falls?|fell|drops?|slumps?|declines?|shrinks?))\b",
        "Weaker results or guidance can put pressure on earnings expectations.",
    ),
    (
        "Upside", "Orders & approvals",
        r"\b(?:wins? (?:an? |new )?(?:deal|contract|order)|bags? (?:an? |new |large )?(?:deal|contract|order)|secures? (?:an? |new )?(?:deal|contract|order|approval)|receives? (?:an? |regulatory |fda )?approval)\b",
        "An order or approval may improve expected revenue. Size, timing and execution still matter.",
    ),
    (
        "Downside", "Regulation",
        r"\b(?:fraud|penalty|investigation|recalls?|warning letter|import alert|regulatory action)\b",
        "A regulatory issue can increase costs or uncertainty, depending on its scope and outcome.",
    ),
    (
        "Upside", "Brokerage view",
        r"\b(?:upgrades?|raises? (?:its )?(?:₹[\d,.]+ )?(?:price )?target(?: price)?|sees? [\d.]+% upside|initiates? (?:coverage with (?:a )?)?[‘“\x27\x22]?buy)\b",
        "A more favorable analyst view may support sentiment. It represents a forecast.",
    ),
    (
        "Downside", "Brokerage view",
        r"\b(?:downgrades?|cuts? (?:its )?(?:price )?target(?: price)?|sees? [\d.]+% downside|initiates? (?:coverage with (?:a )?)?[‘“\x27\x22]?sell)\b",
        "A less favorable analyst view may weigh on sentiment. It represents a forecast.",
    ),
]


def clean(value):
    return " ".join(re.sub(r"<[^>]+>", " ", html.unescape(value or "")).replace("\u200b", "").split())


def safe_url(value):
    return value if urlparse(value or "").scheme == "https" else None


def assess(symbol, title, description):
    if symbol == "NIFTY 50":
        return {
            "symbol": symbol, "name": "Nifty 50", "direction": "Context", "type": "Market-wide",
            "reason": "The coverage concerns the broader Indian market. Individual stocks can respond differently.",
        }
    pattern = PATTERNS[symbol]
    sentences = [title, *re.split(r"(?<=[.!?])\s+(?=[A-Z])", description)]
    local = []
    for sentence in sentences:
        for clause in re.split(r";\s*|\bwhile\b|\bwhereas\b", sentence, flags=re.I):
            if pattern.search(clause) and not any(
                other != symbol and other_pattern.search(clause)
                for other, other_pattern in PATTERNS.items()
            ):
                local.append(clause)
    signals = [rule for rule in RULES if any(re.search(rule[2], clause, re.I) for clause in local)]
    if len({rule[0] for rule in signals}) == 1:
        direction, category, _, reason = signals[0]
    elif signals:
        direction, category, reason = "Mixed", "Company event", "The coverage contains both supportive and adverse signals. The net effect is uncertain."
    elif any(re.search(r"\b(?:NCD|bond issue|debenture|fundrais(?:e|ing)|rights issue)\b", clause, re.I) for clause in local):
        direction, category, reason = "Unclear", "Financing", "New financing can support investment or refinancing. The effect on shareholders depends on the cost and use of the funds."
    elif any(re.search(r"\b(?:acquisitions?|merger|takeover)\b", clause, re.I) for clause in local):
        direction, category, reason = "Unclear", "Acquisitions", "A deal can add growth. Its impact depends on the price paid, financing and how well operations are integrated."
    elif any(re.search(r"\b(?:shares?|stocks?)\b.{0,30}\b(?:gain(?:s|ed)?|rose|jump(?:s|ed)?|fell|fall(?:s)?|drops?|slips?|climbs?|rises?|surges?)\b", clause, re.I) for clause in local):
        direction, category, reason = "Context", "Reported move", "The publisher reports a price move. This describes the stock’s reaction rather than identifying a catalyst."
    else:
        direction, category, reason = "Unclear", "Company coverage", "The story mentions this company. The available excerpt gives no clear directional signal."
    return {"symbol": symbol, "name": COMPANIES[symbol]["name"], "direction": direction, "type": category, "reason": reason}


def parse_feed(publisher, url):
    feed = ET.fromstring(get(url))
    stories = []
    for row in feed.findall("./channel/item"):
        title = clean(row.findtext("title"))
        description = clean(row.findtext("description"))
        link = safe_url(row.findtext("link"))
        if not title or not link:
            continue
        try:
            published = int(parsedate_to_datetime(row.findtext("pubDate")).timestamp())
        except (TypeError, ValueError, AttributeError):
            continue
        symbols = [symbol for symbol, pattern in PATTERNS.items() if pattern.search(title) or pattern.search(description)]
        symbols.sort(key=lambda symbol: (not bool(PATTERNS[symbol].search(title)), symbol))
        if not symbols and MARKET_NAME.search(title):
            symbols = ["NIFTY 50"]
        if not symbols:
            continue
        image = row.find("{http://search.yahoo.com/mrss/}content")
        if image is None:
            image = row.find("enclosure")
        image_url = safe_url(image.get("url")) if image is not None else None
        stories.append({
            "id": hashlib.sha256(link.encode()).hexdigest()[:16], "title": title, "summary": description,
            "publisher": publisher, "url": link, "image": image_url, "published_at": published,
            "impacts": [assess(symbol, title, description) for symbol in symbols],
        })
    return stories


state = {"articles": [], "updated_at": None, "checked_at": None, "sources": []}
by_source = {}


def update_news():
    global state
    successes = []
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        tasks = {name: pool.submit(parse_feed, name, url) for name, url in FEEDS.items()}
        for name, task in tasks.items():
            try:
                previous = by_source.get(name, {})
                recent = {key: article for key, article in previous.items() if time.time() - article["published_at"] < 7 * 86_400}
                by_source[name] = {**recent, **{article["id"]: article for article in task.result()}}
                successes.append(name)
            except (OSError, ET.ParseError, ValueError) as error:
                logging.warning("%s news refresh: %s", name, error)
    now = int(time.time())
    unique = {}
    for articles in by_source.values():
        for article in articles.values():
            if now - article["published_at"] < 7 * 86_400:
                unique[article["id"]] = article
    state = {
        "articles": sorted(unique.values(), key=lambda item: item["published_at"], reverse=True),
        "updated_at": now if successes else state["updated_at"], "checked_at": now, "sources": successes,
    }


def snapshot():
    current = state
    return {**current, "status": "connected" if current["sources"] else "cached" if current["articles"] else "unavailable" if current["checked_at"] else "connecting"}


IMAGE_HOSTS = {"www.livemint.com", "img.etimg.com"}
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/avif", "image/gif"}
MAX_IMAGE_SIZE = 5_000_000


def allowed_image(url):
    parsed = urlparse(url or "")
    return parsed.scheme == "https" and parsed.netloc in IMAGE_HOSTS


class ImageRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_image(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@lru_cache(maxsize=24)
def fetch_image(url):
    opener = build_opener(ImageRedirects())
    with opener.open(Request(url, headers=HEADERS), timeout=8) as response:
        content_type = response.headers.get_content_type()
        if content_type not in IMAGE_TYPES:
            raise ValueError("Unsupported news image format")
        data = response.read(MAX_IMAGE_SIZE + 1)
        if len(data) > MAX_IMAGE_SIZE:
            raise ValueError("News image exceeds size limit")
        return content_type, data


def article_image(article_id):
    article = next((item for item in state["articles"] if item["id"] == article_id), None)
    if article and allowed_image(article["image"]):
        return fetch_image(article["image"])
    return None
