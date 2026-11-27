from __future__ import annotations

import json
import re
import threading
from typing import Any
import requests

from backend.config import settings

DATE_PATTERN = re.compile(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})")


def _extract_date(raw_val: Any) -> str | None:
    if not raw_val:
        return None
    s = str(raw_val).strip()
    m = DATE_PATTERN.search(s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return None


def _parse_mcp_records(mcp_data: Any) -> list[dict[str, Any]]:
    """解析 iFinD MCP tools/call 返回的多层嵌套 JSON 文本。"""
    if not isinstance(mcp_data, dict):
        return []
    result = mcp_data.get("result") or {}
    content = result.get("content") or []
    records: list[dict[str, Any]] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        text = block.get("text")
        if not isinstance(text, str) or not text.strip():
            continue
        try:
            outer = json.loads(text)
        except Exception:
            continue
        inner = outer.get("data")
        if isinstance(inner, dict) and "data" in inner:
            inner = inner["data"]
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except Exception:
                continue
        if isinstance(inner, list):
            for item in inner:
                if isinstance(item, dict):
                    records.append(item)
        elif isinstance(inner, dict):
            records.append(inner)
    return records


class IFindMCPClient:
    """同花顺 iFinD MCP (Streamable HTTP JSON-RPC 2.0) 客户端。"""

    def __init__(self, token: str | None = None, base_url: str | None = None) -> None:
        self.token = (token or settings.IFIND_MCP_TOKEN).strip()
        self.base_url = (base_url or settings.IFIND_MCP_BASE).rstrip("/")
        self._lock = threading.Lock()
        self._sessions: dict[str, str] = {}
        self._req_id = 0

    def _server_url(self, server_type: str) -> str:
        mapping = {
            "news": f"{self.base_url}/hexin-ifind-ds-news-mcp",
            "stock": f"{self.base_url}/hexin-ifind-ds-stock-mcp",
            "index": f"{self.base_url}/hexin-ifind-ds-index-mcp",
        }
        return mapping[server_type]

    def _next_id(self) -> int:
        with self._lock:
            self._req_id += 1
            return self._req_id

    def _headers(self, server_type: str) -> dict[str, str]:
        h = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": self.token,
            "User-Agent": "DecisionLens-AI/1.0",
        }
        sid = self._sessions.get(server_type)
        if sid:
            h["Mcp-Session-Id"] = sid
        return h

    def _ensure_session(self, server_type: str) -> tuple[bool, str]:
        if not self.token:
            return False, "IFIND_MCP_TOKEN 未配置"
        if server_type in self._sessions:
            return True, ""
        url = self._server_url(server_type)
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "decisionlens-ai", "version": "1.0.0"},
            },
        }
        try:
            resp = requests.post(url, json=payload, headers=self._headers(server_type), timeout=15)
            resp.raise_for_status()
            sid = resp.headers.get("Mcp-Session-Id")
            if not sid:
                return False, "iFinD MCP 初始化未返回 Mcp-Session-Id"
            self._sessions[server_type] = sid
            requests.post(
                url,
                json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                headers=self._headers(server_type),
                timeout=8,
            )
            return True, ""
        except Exception as exc:
            return False, f"iFinD MCP 会话初始化失败: {exc}"

    def _call_tool(
        self,
        server_type: str,
        tool_name: str,
        arguments: dict[str, Any],
        timeout: int = 20,
    ) -> dict[str, Any]:
        ok, err = self._ensure_session(server_type)
        if not ok:
            return {"ok": False, "error": err, "records": []}

        url = self._server_url(server_type)
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        }
        try:
            resp = requests.post(url, json=payload, headers=self._headers(server_type), timeout=timeout)
            if resp.status_code in (400, 401, 404):
                # 会话可能过期，重置后重试一次
                self._sessions.pop(server_type, None)
                ok2, err2 = self._ensure_session(server_type)
                if not ok2:
                    return {"ok": False, "error": err2, "records": []}
                resp = requests.post(url, json=payload, headers=self._headers(server_type), timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict) and "error" in data:
                return {"ok": False, "error": str(data["error"]), "records": []}
            records = _parse_mcp_records(data)
            return {"ok": True, "records": records}
        except requests.Timeout:
            return {"ok": False, "error": f"iFinD MCP 工具 {tool_name} 调用超时", "records": []}
        except Exception as exc:
            return {"ok": False, "error": f"iFinD MCP 工具 {tool_name} 调用失败: {exc}", "records": []}

    def _normalize_items(
        self,
        records: list[dict[str, Any]],
        event_type: str,
        time_start: str,
        time_end: str,
    ) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        seen_titles: set[str] = set()
        for r in records:
            title = str(
                r.get("资讯标题")
                or r.get("公告标题")
                or r.get("标题")
                or r.get("title")
                or ""
            ).strip()
            content = str(
                r.get("资讯内容")
                or r.get("公告内容")
                or r.get("正文")
                or r.get("内容")
                or r.get("content")
                or ""
            ).strip()
            raw_date = (
                r.get("发布时间")
                or r.get("公告日期")
                or r.get("资讯发布时间")
                or r.get("时间")
                or r.get("publish_time")
                or r.get("date")
            )
            pub_date = _extract_date(raw_date) or _extract_date(content[:120])
            source = str(
                r.get("信息来源") or r.get("来源") or r.get("媒体") or "同花顺 iFinD MCP"
            ).strip()

            if not title and not content:
                continue
            # 过滤掉纯公司工商简介类的低信息量条目
            if content.startswith("法人代表人是") and len(title) <= 20:
                continue
            # 严格时间窗过滤，防止事后事件泄露到事前窗口
            if pub_date:
                if pub_date < time_start or pub_date > time_end:
                    continue
            else:
                # 无法确认发布日期时，为防止后见之明泄露，标注为窗口起始日期并保留说明
                pub_date = time_start

            dedup_key = title[:40] or content[:40]
            if dedup_key in seen_titles:
                continue
            seen_titles.add(dedup_key)

            normalized.append(
                {
                    "date": pub_date,
                    "event_type": event_type,
                    "title": title or content[:40],
                    "summary": content[:180] + ("..." if len(content) > 180 else ""),
                    "raw_excerpt": content[:500] + ("..." if len(content) > 500 else ""),
                    "source": f"iFinD MCP ({source})" if "iFinD" not in source else source,
                    "raw_date_field": str(raw_date or "未返回精确时间戳，已按查询区间约束"),
                }
            )
        normalized.sort(key=lambda x: x["date"])
        return normalized

    def fetch_window_events(
        self,
        stock_name: str,
        thscode: str,
        time_start: str,
        time_end: str,
        size: int = 4,
    ) -> dict[str, Any]:
        """拉取指定时间区间内的新闻与公告，严格按区间过滤。"""
        query_news = f"{stock_name} {thscode.split('.')[0]} 业绩 股价 行业"
        query_notice = f"{stock_name} 公告 财报 业绩 增持 减持"

        news_res = self._call_tool(
            "news",
            "search_news",
            {"query": query_news, "time_start": time_start, "time_end": time_end, "size": size},
        )
        notice_res = self._call_tool(
            "news",
            "search_notice",
            {"query": query_notice, "time_start": time_start, "time_end": time_end, "size": max(2, size - 1)},
        )

        errors: list[str] = []
        items: list[dict[str, Any]] = []
        if news_res["ok"]:
            items.extend(self._normalize_items(news_res["records"], "news", time_start, time_end))
        else:
            errors.append(news_res["error"])

        if notice_res["ok"]:
            items.extend(self._normalize_items(notice_res["records"], "notice", time_start, time_end))
        else:
            errors.append(notice_res["error"])

        items.sort(key=lambda x: x["date"])
        return {
            "ok": len(errors) < 2,
            "partial_error": errors,
            "events": items,
        }


ifind_client = IFindMCPClient()
