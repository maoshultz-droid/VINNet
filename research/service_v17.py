"""Local VINNet research service. Never persist requests."""

import time

START = time.perf_counter()
import argparse, json, resource, sqlite3
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import torch
from . import runtime_index
from .api_v11 import prefix_of
from .api_v14 import Decoder as UA
from .decode_v16 import Decoder as Regional
from .offline import Decoder as US
from .us_rules import USRules
from .ensemble_v15 import region
from .feedback_v18 import Queue

PAGE = Path(__file__).with_name("vinnet.html")


def distribution(table, prefix):
    f = prefix[:8]
    for key, scope in [(f + prefix[9], "family_p10"), (f, "family")]:
        item = table.get(key)
        if not item or item[0] < 20:
            continue
        n, _, counts = item
        options = [
            dict(make=a, model=b, probability=count / n)
            for (a, b), count in counts.most_common(3)
            if count >= 5
        ]
        return dict(
            scope=scope,
            support=n,
            options=options,
            other=max(0, 1 - sum(v["probability"] for v in options)),
        )
    return None


def validate(payload):
    if not isinstance(payload, dict) or set(payload) - {"vin", "market", "year"}:
        raise ValueError
    vin = payload.get("vin")
    p = prefix_of(vin)
    if len(set(p)) < 4 or "XXXX" in p:
        raise ValueError
    market = payload.get("market", "UA")
    year = payload.get("year")
    if market not in ("UA", "US_PASSENGER"):
        raise ValueError
    if market == "US_PASSENGER" and (len(vin) != 17 or year is not None):
        raise ValueError
    if year is not None and (type(year) != int or not 1886 <= year <= 2100):
        raise ValueError
    return vin.upper(), market, year


class Service:
    def __init__(self):
        torch.set_num_threads(2)
        self.feedback = Queue()
        self.index = runtime_index.connect()
        token = runtime_index.ACTIVE.set(self.index)
        try:
            self.ua = UA()
            self.regional = Regional(hybrid=True, old=self.ua.previous)
        finally:
            runtime_index.ACTIVE.reset(token)
        self.us = US(us_passenger=USRules())

    def close(self):
        self.us.close()
        if self.index is not None:
            self.index.close()

    def decode(self, payload):
        start = time.perf_counter()
        vin, market, year = validate(payload)
        prefix = vin[:10]
        area = region(prefix)
        result = dict(
            version="1.8",
            market=market,
            region=area,
            alternatives=None,
            confidence={},
            comparison=None,
        )
        if market == "US_PASSENGER":
            data = self.us.decode(vin, "US")
            result.update(
                method="NHTSA vPIC",
                checksum=data["checksum"],
                fields={
                    k: v["value"]
                    for k, v in data["fields"].items()
                    if v["value"] is not None
                },
            )
        else:
            fields = self.ua.decode(prefix, year)
            result["confidence"] = fields.pop("confidence")
            for k in ("market", "version"):
                fields.pop(k)
            result["alternatives"] = distribution(
                self.ua.previous.refresh.lookup, prefix
            )
            result.update(fields=fields, method="UA · CatBoost + MLP")
            if area in ("Europe", "Asia"):
                result["comparison"] = self.regional.decode(prefix)
        result["feedback_token"] = self.feedback.issue(prefix, market, result["fields"])
        result["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 2)
        return result


def serve(port, host="127.0.0.1"):
    with ThreadPoolExecutor(max_workers=1) as worker:
        service = worker.submit(Service).result()

        class Handler(BaseHTTPRequestHandler):
            timeout = 10

            def log_message(self, *args):
                pass

            def reply(self, status, data):
                html = isinstance(data, bytes)
                body = (
                    data
                    if html
                    else json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
                )
                self.send_response(status)
                self.send_header(
                    "Content-Type",
                    ("text/html" if html else "application/json") + "; charset=utf-8",
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'",
                )
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == "/":
                    self.reply(200, PAGE.read_bytes())
                elif self.path == "/health":
                    self.reply(200, dict(version="1.8", ready=True))
                else:
                    self.reply(404, dict(error="not_found"))

            def do_POST(self):
                if self.path not in ("/api/v1/decode", "/api/v1/feedback"):
                    return self.reply(404, dict(error="not_found"))
                if self.headers.get_content_type() != "application/json":
                    return self.reply(415, dict(error="json_required"))
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                    if n <= 0 or n > 1024 or "Transfer-Encoding" in self.headers:
                        return self.reply(413, dict(error="invalid_size"))
                    payload = json.loads(self.rfile.read(n).decode())
                    if self.path == "/api/v1/feedback":
                        try:
                            ack = worker.submit(
                                service.feedback.submit, payload
                            ).result()
                        except LookupError:
                            return self.reply(409, dict(error="expired_or_used"))
                        except (OSError, sqlite3.Error):
                            return self.reply(503, dict(error="storage_unavailable"))
                        return self.reply(201, ack)
                    validate(payload)
                except (ValueError, RecursionError):
                    return self.reply(400, dict(error="invalid_input"))
                try:
                    data = worker.submit(service.decode, payload).result()
                except Exception:
                    return self.reply(500, dict(error="decode_failed"))
                self.reply(200, data)

        with ThreadingHTTPServer((host, port), Handler) as server:
            print(
                json.dumps(
                    dict(
                        port=port,
                        ready_seconds=round(time.perf_counter() - START, 2),
                        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    )
                ),
                flush=True,
            )
            try:
                server.serve_forever()
            finally:
                worker.submit(service.close).result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument(
        "--container",
        action="store_true",
        help="Bind all interfaces inside an isolated container",
    )
    args = parser.parse_args()
    serve(args.port, "0.0.0.0" if args.container else "127.0.0.1")
