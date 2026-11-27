from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "").strip()
    DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()

    FUYAO_API_KEY: str = os.getenv("FUYAO_API_KEY", "").strip()
    FUYAO_BASE_URL: str = os.getenv("FUYAO_BASE_URL", "https://fuyao.aicubes.cn").rstrip("/")

    IFIND_MCP_TOKEN: str = os.getenv("IFIND_MCP_TOKEN", "").strip()
    IFIND_MCP_BASE: str = os.getenv(
        "IFIND_MCP_BASE", "https://api-mcp.51ifind.com:8643/ds-mcp-servers"
    ).rstrip("/")

    _default_db = "/tmp/invest_review.db" if os.getenv("VERCEL") else str(BASE_DIR / "data" / "invest_review.db")
    DATABASE_PATH: str = os.getenv("DATABASE_PATH", _default_db)


settings = Settings()
