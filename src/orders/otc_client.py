"""Simple OTC client for quotes and execution.

Uses standard library urllib to avoid extra runtime dependencies.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional
from urllib import request, error


@dataclass
class Quote:
    quote_id: str
    pair: str
    notional: float
    bid: float
    ask: float
    quote_version: int
    quoted_at: str
    expires_at: str
    ttl_seconds: int
    age_seconds: float
    fresh: bool


@dataclass
class OrderExec:
    order_id: str
    status: str
    avg_price: float
    filled_notional: float
    executed_at: str
    quote_id: str
    quote_version: int
    quote_age_seconds: float


class OtcClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8000") -> None:
        self.base_url = base_url.rstrip("/")

    def _post_json(self, path: str, payload: dict) -> dict:
        url = f"{self.base_url}{path}"
        data = json.dumps(payload).encode("utf-8")
        req = request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with request.urlopen(req, timeout=5) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except error.HTTPError as e:
            body = e.read().decode("utf-8") if e.fp else ""
            raise RuntimeError(f"HTTP {e.code} POST {url}: {body}")

    def _get_json(self, path: str) -> dict:
        url = f"{self.base_url}{path}"
        req = request.Request(url, method="GET")
        try:
            with request.urlopen(req, timeout=5) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except error.HTTPError as e:
            body = e.read().decode("utf-8") if e.fp else ""
            raise RuntimeError(f"HTTP {e.code} GET {url}: {body}")

    def create_quote(self, pair: str, notional: float, client_account: str, ttl_seconds: int = 15) -> Quote:
        res = self._post_json(
            "/v1/otc/quotes",
            {"pair": pair, "notional": notional, "client_account": client_account, "ttl_seconds": ttl_seconds},
        )
        return Quote(
            quote_id=res["quote_id"],
            pair=res["pair"],
            notional=res["notional"],
            bid=res["bid"],
            ask=res["ask"],
            quote_version=res["quote_version"],
            quoted_at=res["quoted_at"],
            expires_at=res["expires_at"],
            ttl_seconds=res["ttl_seconds"],
            age_seconds=res["age_seconds"],
            fresh=res["fresh"],
        )

    def get_quote(self, quote_id: str) -> Quote:
        res = self._get_json(f"/v1/otc/quotes/{quote_id}")
        return Quote(
            quote_id=res["quote_id"],
            pair=res["pair"],
            notional=res.get("notional", 0.0),
            bid=res["bid"],
            ask=res["ask"],
            quote_version=res["quote_version"],
            quoted_at=res["quoted_at"],
            expires_at=res["expires_at"],
            ttl_seconds=res["ttl_seconds"],
            age_seconds=res["age_seconds"],
            fresh=res["fresh"],
        )

    def execute(self, quote_id: str, quote_version: int, pair: str, side: str, notional: float, client_account: str) -> OrderExec:
        res = self._post_json(
            "/v1/otc/orders",
            {
                "quote_id": quote_id,
                "quote_version": quote_version,
                "pair": pair,
                "side": side,
                "notional": notional,
                "client_account": client_account,
                "time_in_force": "IOC",
            },
        )
        return OrderExec(
            order_id=res["order_id"],
            status=res["status"],
            avg_price=res["avg_price"],
            filled_notional=res["filled_notional"],
            executed_at=res["executed_at"],
            quote_id=res["quote_id"],
            quote_version=res["quote_version"],
            quote_age_seconds=res["quote_age_seconds"],
        )
