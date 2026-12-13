"""Data clients: CoinGecko (market data) + Solana JSON-RPC (on-chain data).

CoinGecko access, in priority order:
  1. COINGECKO_API_KEY env var -> direct HTTPS to pro-api.coingecko.com
     with header x-cg-pro-api-key (the documented Analyst/Pro scheme).
  2. COINGECKO_HELPER env var, or the Muse connector helper at
     ~/workspace/custom-connectors/custom.coingecko/bin/coingecko.py if it
     exists -> the helper injects the credential from secure storage;
     this code never sees or stores the key value.

Solana access is read-only JSON-RPC against a public endpoint
(SOLANA_RPC_URL, default https://api.mainnet-beta.solana.com).
No wallet connection, no signing, no transactions are ever made.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_HELPER = Path.home() / "workspace/custom-connectors/custom.coingecko/bin/coingecko.py"
SOLANA_RPC = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Source:
    """One fetched payload plus its provenance, for traceable memos."""

    def __init__(self, label: str, locator: str, data):
        self.label = label
        self.locator = locator
        self.data = data
        self.retrieved_at = _now()


class CoinGecko:
    def __init__(self):
        self.api_key = os.environ.get("COINGECKO_API_KEY")
        helper = os.environ.get("COINGECKO_HELPER")
        self.helper = Path(helper) if helper else (DEFAULT_HELPER if DEFAULT_HELPER.exists() else None)
        if not self.api_key and not self.helper:
            raise RuntimeError(
                "No CoinGecko access: set COINGECKO_API_KEY or COINGECKO_HELPER."
            )

    def get(self, label: str, path: str, params: dict | None = None) -> Source:
        params = {k: str(v) for k, v in (params or {}).items()}
        if self.api_key:
            qs = urllib.parse.urlencode(params)
            url = f"https://pro-api.coingecko.com/api/v3{path}" + (f"?{qs}" if qs else "")
            req = urllib.request.Request(url, headers={"x-cg-pro-api-key": self.api_key})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
            return Source(label, f"GET pro-api.coingecko.com/api/v3{path}", data)
        cmd = ["python3", str(self.helper), "get", path]
        if params:
            cmd += ["--params", json.dumps(params)]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if out.returncode != 0:  # one retry: helper network blips are transient
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if out.returncode != 0:
            tail = out.stderr.strip().splitlines()[-1:] or ["unknown error"]
            raise RuntimeError(f"CoinGecko helper failed for {path}: {tail[0][:300]}")
        payload = json.loads(out.stdout)
        if payload.get("status") != 200:
            raise RuntimeError(f"CoinGecko {path} returned status {payload.get('status')}")
        return Source(label, f"GET api.coingecko.com/api/v3{path}", payload["data"])


class Solana:
    """Read-only Solana JSON-RPC. Never signs, never sends transactions."""

    def __init__(self, url: str = SOLANA_RPC):
        self.url = url
        self._id = 0

    # public endpoints tried in order; SOLANA_RPC_URL overrides the list
    FALLBACKS = ["https://api.mainnet-beta.solana.com"]

    def call(self, label: str, method: str, params: list) -> Source:
        self._id += 1
        body = json.dumps(
            {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params}
        ).encode()
        urls = [self.url] if os.environ.get("SOLANA_RPC_URL") else self.FALLBACKS
        last_exc = None
        for url in urls:
            for attempt, delay in enumerate((0, 3, 8)):
                if delay:
                    time.sleep(delay)  # public RPC rate-limits heavy calls (429)
                req = urllib.request.Request(
                    url, data=body, headers={"Content-Type": "application/json"}
                )
                try:
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        payload = json.loads(resp.read())
                except (urllib.error.HTTPError, urllib.error.URLError) as exc:
                    last_exc = exc
                    continue
                if "error" in payload:
                    raise RuntimeError(f"Solana RPC {method}: {payload['error']}")
                return Source(label, f"Solana RPC {method} @ {url}",
                              payload.get("result"))
        raise RuntimeError(f"Solana RPC {method} failed on all endpoints: {last_exc}")

    def mint_info(self, mint: str) -> Source:
        return self.call(
            "solana mint account", "getAccountInfo",
            [mint, {"encoding": "jsonParsed"}],
        )

    def token_supply(self, mint: str) -> Source:
        return self.call("solana token supply", "getTokenSupply", [mint])

    def largest_accounts(self, mint: str) -> Source:
        return self.call(
            "solana largest token accounts", "getTokenLargestAccounts", [mint]
        )
