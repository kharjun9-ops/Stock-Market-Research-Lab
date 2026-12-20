import argparse
import json
import logging
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import market, news, forecast

DIST = Path(__file__).resolve().parents[1] / "dist"


class ResearchHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        request = urlsplit(self.path)
        if request.path == "/api/market":
            self.json_response(market.market_snapshot())
            return
        if request.path == "/api/news":
            self.json_response(news.snapshot())
            return
        if request.path.startswith("/api/news-image/"):
            try:
                image = news.article_image(request.path.removeprefix("/api/news-image/"))
            except (OSError, ValueError):
                image = None
            if image:
                content_type, content = image
                self.send_content(content, content_type, 200, "private, max-age=86400")
            else:
                self.json_response({"error": "Image unavailable"}, 404)
            return
        if request.path.startswith("/api/stocks/"):
            parts = request.path.removeprefix("/api/stocks/").split("/")
            symbol = unquote(parts[0]).upper()
            if symbol in market.COMPANIES:
                if parts[1:] == ["forecast"]:
                    self.json_response(forecast.predict(symbol))
                    return
                if parts[1:] == ["audit"]:
                    self.json_response({"symbol": symbol, "records": forecast.history(symbol)})
                    return
                if parts[1:] == ["risk"]:
                    self.json_response(forecast.risk(symbol))
                    return
                if parts[1:] == ["analysis"]:
                    self.json_response(market.explain(symbol, news.snapshot()["articles"]))
                    return
                if parts[1:] == ["chart"]:
                    period = parse_qs(request.query).get("period", ["1D"])[0]
                    if period in market.RANGES:
                        self.json_response(market.history(symbol, period, candles=parse_qs(request.query).get("style") == ["candles"]))
                    else:
                        self.json_response({"error": "Unsupported chart period"}, 400)
                    return
        if request.path.startswith("/api/"):
            self.json_response({"error": "Resource not found"}, 404)
            return
        if request.path in ("/", "/market", "/news") or request.path.startswith("/news/"):
            self.path = "/index.html"
        super().do_GET()

    def json_response(self, payload, status=200):
        encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        self.send_content(encoded, "application/json; charset=utf-8", status, "no-store")

    def send_content(self, content, content_type, status, cache_control):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_request(self, code="-", size="-"):
        if str(code).startswith(("4", "5")):
            super().log_request(code, size)


def main():
    parser = argparse.ArgumentParser(description="RIFT Indian stock market research lab")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", default=3000, type=int)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    with ThreadingHTTPServer((args.host, args.port), partial(ResearchHandler, directory=str(DIST))) as server:
        market.start_loop(market.update_market, 40)
        market.start_loop(news.update_news, 180)
        print(f"RIFT is listening at {args.host}:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
