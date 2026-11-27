from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any
import requests

from backend.config import settings

SHANGHAI_TZ = timezone(timedelta(hours=8))


def date_str_to_ms(date_str: str, end_of_day: bool = False) -> int:
    dt = datetime.strptime(date_str[:10], "%Y-%m-%d").replace(tzinfo=SHANGHAI_TZ)
    if end_of_day:
        dt = dt.replace(hour=23, minute=59, second=59)
    return int(dt.timestamp() * 1000)


def ms_to_date_str(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, tz=SHANGHAI_TZ).strftime("%Y-%m-%d")


class FuyaoClient:
    """同花顺扶摇金融数据 REST API 客户端。"""

    def __init__(self, api_key: str | None = None, base_url: str | None = None) -> None:
        self.api_key = (api_key or settings.FUYAO_API_KEY).strip()
        self.base_url = (base_url or settings.FUYAO_BASE_URL).rstrip("/")

    def _get(self, path: str, params: dict[str, Any], timeout: int = 18) -> dict[str, Any]:
        if not self.api_key:
            return {"ok": False, "error": "FUYAO_API_KEY 未配置", "code": -1, "data": None}
        url = f"{self.base_url}{path}"
        headers = {"X-api-key": self.api_key}
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=timeout)
            if resp.status_code == 429:
                return {"ok": False, "error": "扶摇 API 触发限流 (HTTP 429)", "code": 4001, "data": None}
            resp.raise_for_status()
            body = resp.json()
            code = body.get("code", -1)
            if code != 0:
                return {
                    "ok": False,
                    "error": f"扶摇 API 业务错误 code={code}: {body.get('message', '')}",
                    "code": code,
                    "request_id": body.get("request_id", ""),
                    "data": None,
                }
            return {
                "ok": True,
                "code": 0,
                "request_id": body.get("request_id", ""),
                "data": body.get("data") or {},
            }
        except requests.Timeout:
            return {"ok": False, "error": f"扶摇 API 请求超时 ({path})", "code": -2, "data": None}
        except Exception as exc:
            return {"ok": False, "error": f"扶摇 API 调用异常: {exc}", "code": -3, "data": None}

    def search_tickers(self, query: str, limit: int = 10) -> dict[str, Any]:
        res = self._get(
            "/api/meta/tickers/search",
            {"q": query, "asset_type": "a-share", "limit": limit},
            timeout=12,
        )
        if not res["ok"]:
            return res
        items = (res["data"] or {}).get("item") or []
        return {
            "ok": True,
            "items": items,
            "request_id": res.get("request_id", ""),
            "timestamp": (res["data"] or {}).get("timestamp"),
        }

    def get_stock_kline(
        self,
        thscode: str,
        start_date: str,
        end_date: str,
        adjust: str = "forward",
    ) -> dict[str, Any]:
        res = self._get(
            "/api/a-share/prices/historical",
            {
                "thscode": thscode,
                "interval": "1d",
                "start": date_str_to_ms(start_date, end_of_day=False),
                "end": date_str_to_ms(end_date, end_of_day=True),
                "adjust": adjust,
            },
        )
        if not res["ok"]:
            return res
        items = (res["data"] or {}).get("item") or []
        bars = []
        for row in items:
            if row.get("date_ms") is None or row.get("close_price") is None:
                continue
            bars.append(
                {
                    "date": ms_to_date_str(int(row["date_ms"])),
                    "date_ms": int(row["date_ms"]),
                    "open": round(float(row["open_price"]), 3),
                    "high": round(float(row["high_price"]), 3),
                    "low": round(float(row["low_price"]), 3),
                    "close": round(float(row["close_price"]), 3),
                    "volume": float(row.get("volume") or 0.0),
                    "turnover": float(row.get("turnover") or 0.0),
                }
            )
        bars.sort(key=lambda x: x["date_ms"])
        return {
            "ok": True,
            "bars": bars,
            "request_id": res.get("request_id", ""),
            "data_timestamp": (res["data"] or {}).get("timestamp"),
        }

    def get_index_kline(
        self,
        thscode: str,
        start_date: str,
        end_date: str,
    ) -> dict[str, Any]:
        res = self._get(
            "/api/a-share-index/prices/historical",
            {
                "thscode": thscode,
                "interval": "1d",
                "start": date_str_to_ms(start_date, end_of_day=False),
                "end": date_str_to_ms(end_date, end_of_day=True),
            },
        )
        if not res["ok"]:
            return res
        items = (res["data"] or {}).get("item") or []
        bars = []
        for row in items:
            if row.get("date_ms") is None or row.get("close_price") is None:
                continue
            bars.append(
                {
                    "date": ms_to_date_str(int(row["date_ms"])),
                    "date_ms": int(row["date_ms"]),
                    "close": round(float(row["close_price"]), 3),
                }
            )
        bars.sort(key=lambda x: x["date_ms"])
        return {
            "ok": True,
            "bars": bars,
            "request_id": res.get("request_id", ""),
            "data_timestamp": (res["data"] or {}).get("timestamp"),
        }

    def get_valuation_snapshot(self, thscode: str) -> dict[str, Any]:
        res = self._get(
            "/api/a-share/valuations/snapshot",
            {"thscodes": thscode},
            timeout=12,
        )
        if not res["ok"]:
            return res
        items = (res["data"] or {}).get("item") or []
        return {
            "ok": True,
            "item": items[0] if items else None,
            "request_id": res.get("request_id", ""),
            "data_timestamp": (res["data"] or {}).get("timestamp"),
        }


fuyao_client = FuyaoClient()
