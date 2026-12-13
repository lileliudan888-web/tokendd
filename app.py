#!/usr/bin/env python3
"""tokendd — Token due-diligence agent (CoinGecko + Solana on-chain).

Usage:
  python3 app.py memo BONK                 # ticker or name
  python3 app.py memo <solana-mint-addr>   # Solana mint address
  python3 app.py memo BONK --json          # machine-readable result
  python3 app.py memo BONK -o memo.md      # write memo to file
  python3 app.py screen                    # long-tail small-cap screen
  python3 app.py serve --port 8765         # local web UI + JSON API

CoinGecko access: COINGECKO_API_KEY env var, or the Muse connector helper
(see tokendd/clients.py). Solana: read-only public JSON-RPC, no wallet.
"""
from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).parent))
from tokendd.agent import run_diligence, screen_long_tail  # noqa: E402

WEB = Path(__file__).parent / "web" / "index.html"


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        try:
            if parsed.path == "/":
                self._send(200, WEB.read_bytes(), "text/html; charset=utf-8")
            elif parsed.path == "/api/memo":
                q = (qs.get("q") or [""])[0]
                if not q:
                    self._send(400, json.dumps({"error": "missing q"}))
                    return
                self._send(200, json.dumps(run_diligence(q)))
            elif parsed.path == "/api/screen":
                self._send(200, json.dumps(screen_long_tail()))
            else:
                self._send(404, json.dumps({"error": "not found"}))
        except Exception as exc:  # surface the real error to the UI
            self._send(502, json.dumps({"error": str(exc)}))

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("memo", help="due-diligence memo for a ticker/name/mint")
    m.add_argument("query")
    m.add_argument("--json", action="store_true")
    m.add_argument("-o", "--out")
    s = sub.add_parser("screen", help="long-tail small-cap screen")
    s.add_argument("--max-mcap", type=float, default=50_000_000)
    s.add_argument("--min-volume", type=float, default=100_000)
    s.add_argument("--pages", type=int, default=4)
    v = sub.add_parser("serve", help="local web UI")
    v.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    if args.cmd == "memo":
        result = run_diligence(args.query)
        if args.out:
            Path(args.out).write_text(result["memo_markdown"])
            print(f"wrote {args.out} · score {result['score']}/100 · {result['verdict']}")
        elif args.json:
            print(json.dumps(result, indent=2))
        else:
            print(result["memo_markdown"])
    elif args.cmd == "screen":
        print(json.dumps(screen_long_tail(args.max_mcap, args.min_volume, args.pages), indent=2))
    elif args.cmd == "serve":
        print(f"tokendd UI at http://127.0.0.1:{args.port}")
        ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
