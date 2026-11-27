from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from backend.config import settings
from backend.models import ChecklistCreate, ChecklistRecord, DecisionCreate, DecisionRecord


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Storage:
    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = Path(db_path or settings.DATABASE_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._seed_demo_data()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS decisions (
                    id TEXT PRIMARY KEY,
                    thscode TEXT NOT NULL,
                    stock_name TEXT NOT NULL,
                    action TEXT NOT NULL,
                    decision_date TEXT NOT NULL,
                    exit_date TEXT,
                    decision_price REAL,
                    position_pct REAL NOT NULL,
                    thesis TEXT NOT NULL,
                    expected_catalyst TEXT DEFAULT '',
                    stop_loss_plan TEXT DEFAULT '',
                    emotion_tag TEXT DEFAULT '理性分析',
                    notes TEXT DEFAULT '',
                    is_demo INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reviews (
                    id TEXT PRIMARY KEY,
                    decision_id TEXT NOT NULL,
                    fault_mode TEXT DEFAULT 'none',
                    process_score INTEGER,
                    outcome_return_pct REAL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(decision_id) REFERENCES decisions(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS checklists (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    trigger_condition TEXT NOT NULL,
                    action_rule TEXT NOT NULL,
                    category TEXT NOT NULL,
                    source_decision_id TEXT,
                    source_stock TEXT DEFAULT '',
                    is_active INTEGER DEFAULT 1,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_demo_data(self) -> None:
        with self._conn() as conn:
            count = conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
            if count > 0:
                return

            demo_decisions = [
                {
                    "id": "demo-600519-fomo",
                    "thscode": "600519.SH",
                    "stock_name": "贵州茅台",
                    "action": "BUY",
                    "decision_date": "2024-10-08",
                    "exit_date": "2024-11-08",
                    "decision_price": None,
                    "position_pct": 35.0,
                    "thesis": "国庆期间港股大涨、市场全面看多核心资产，担心踏空牛市主升浪，节后开盘直接重仓追入白酒龙头。",
                    "expected_catalyst": "增量资金持续涌入推动消费白马估值修复",
                    "stop_loss_plan": "",
                    "emotion_tag": "FOMO追高",
                    "notes": "【匿名构造样本】典型情绪过热与短期急涨后追高场景",
                },
                {
                    "id": "demo-300750-early-sell",
                    "thscode": "300750.SZ",
                    "stock_name": "宁德时代",
                    "action": "SELL",
                    "decision_date": "2024-09-30",
                    "exit_date": "2024-10-31",
                    "decision_price": None,
                    "position_pct": 25.0,
                    "thesis": "9月底连续大涨后账面快速浮盈超25%，担心节后获利盘集中兑现导致利润回吐，决定在节前最后一个交易日全部落袋为安。",
                    "expected_catalyst": "短期情绪过热可能触发技术性回调",
                    "stop_loss_plan": "若节后缩量回踩20日线再考虑重新评估",
                    "emotion_tag": "落袋焦虑",
                    "notes": "【匿名构造样本】典型处置效应与卖飞/保盈权衡场景",
                },
                {
                    "id": "demo-002594-catalyst",
                    "thscode": "002594.SZ",
                    "stock_name": "比亚迪",
                    "action": "BUY",
                    "decision_date": "2025-02-10",
                    "exit_date": "2025-03-20",
                    "decision_price": None,
                    "position_pct": 20.0,
                    "thesis": "公司召开智能化战略发布会，高阶智驾下沉至10万元级车型有望提升单车竞争力与估值中枢；结合月度销量数据稳健，按计划分批建仓。",
                    "expected_catalyst": "智驾车型订单转化与一季度产销数据验证",
                    "stop_loss_plan": "若连续两月销量同比失速或跌破发布会前起涨平台则复核退出",
                    "emotion_tag": "理性分析",
                    "notes": "【匿名构造样本】事件催化+纪律化计划的决策复盘场景",
                },
            ]
            now = _now_iso()
            for d in demo_decisions:
                conn.execute(
                    """
                    INSERT INTO decisions (
                        id, thscode, stock_name, action, decision_date, exit_date,
                        decision_price, position_pct, thesis, expected_catalyst,
                        stop_loss_plan, emotion_tag, notes, is_demo, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        d["id"],
                        d["thscode"],
                        d["stock_name"],
                        d["action"],
                        d["decision_date"],
                        d["exit_date"],
                        d["decision_price"],
                        d["position_pct"],
                        d["thesis"],
                        d["expected_catalyst"],
                        d["stop_loss_plan"],
                        d["emotion_tag"],
                        d["notes"],
                        now,
                    ),
                )

            starter_checklists = [
                (
                    "chk-starter-1",
                    "短期急涨冷静期核验",
                    "标的近 20 个交易日涨幅超过 18% 且情绪偏向怕踏空时",
                    "强制延迟 1 个交易日复核，区分大盘 Beta 脉冲与个股基本面持续性。",
                    "情绪管理",
                    "demo-600519-fomo",
                    "贵州茅台",
                ),
                (
                    "chk-starter-2",
                    "事前逻辑证伪条件必填",
                    "任何单笔仓位 >= 15% 的建仓或加仓计划前",
                    "书面写明至少 1 条客观基本面或价格结构的证伪退出条件，避免事后被动扛单。",
                    "仓位与风控",
                    "demo-600519-fomo",
                    "贵州茅台",
                ),
                (
                    "chk-starter-3",
                    "止盈前区分“逻辑结束”与“账面恐高”",
                    "持仓快速浮盈超过 20% 产生清仓冲动时",
                    "逐条核对初始核心假设是否已被证伪；若仅因短期涨幅焦虑，优先评估分批纪律而非情绪化清仓。",
                    "入场前检查",
                    "demo-300750-early-sell",
                    "宁德时代",
                ),
            ]
            for c in starter_checklists:
                conn.execute(
                    """
                    INSERT INTO checklists (
                        id, title, trigger_condition, action_rule, category,
                        source_decision_id, source_stock, is_active, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (*c, now),
                )

    def list_decisions(self) -> list[DecisionRecord]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT d.*,
                       r.id AS latest_review_id,
                       r.process_score AS latest_process_score,
                       r.outcome_return_pct AS latest_outcome_return_pct
                FROM decisions d
                LEFT JOIN reviews r ON r.id = (
                    SELECT r2.id FROM reviews r2
                    WHERE r2.decision_id = d.id
                    ORDER BY r2.created_at DESC LIMIT 1
                )
                ORDER BY d.is_demo DESC, d.created_at DESC
                """
            ).fetchall()
        return [
            DecisionRecord(
                id=r["id"],
                thscode=r["thscode"],
                stock_name=r["stock_name"],
                action=r["action"],
                decision_date=r["decision_date"],
                exit_date=r["exit_date"],
                decision_price=r["decision_price"],
                position_pct=r["position_pct"],
                thesis=r["thesis"],
                expected_catalyst=r["expected_catalyst"] or "",
                stop_loss_plan=r["stop_loss_plan"] or "",
                emotion_tag=r["emotion_tag"] or "理性分析",
                notes=r["notes"] or "",
                is_demo=bool(r["is_demo"]),
                created_at=r["created_at"],
                latest_review_id=r["latest_review_id"],
                latest_process_score=r["latest_process_score"],
                latest_outcome_return_pct=r["latest_outcome_return_pct"],
            )
            for r in rows
        ]

    def get_decision(self, decision_id: str) -> DecisionRecord | None:
        for d in self.list_decisions():
            if d.id == decision_id:
                return d
        return None

    def create_decision(self, payload: DecisionCreate) -> DecisionRecord:
        new_id = f"dec-{uuid.uuid4().hex[:10]}"
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO decisions (
                    id, thscode, stock_name, action, decision_date, exit_date,
                    decision_price, position_pct, thesis, expected_catalyst,
                    stop_loss_plan, emotion_tag, notes, is_demo, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    new_id,
                    payload.thscode.strip().upper(),
                    payload.stock_name.strip(),
                    payload.action,
                    payload.decision_date[:10],
                    payload.exit_date[:10] if payload.exit_date else None,
                    payload.decision_price,
                    payload.position_pct,
                    payload.thesis.strip(),
                    payload.expected_catalyst.strip(),
                    payload.stop_loss_plan.strip(),
                    payload.emotion_tag.strip() or "理性分析",
                    payload.notes.strip(),
                    now,
                ),
            )
        return self.get_decision(new_id)  # type: ignore

    def delete_decision(self, decision_id: str) -> bool:
        with self._conn() as conn:
            conn.execute("DELETE FROM reviews WHERE decision_id = ?", (decision_id,))
            cur = conn.execute("DELETE FROM decisions WHERE id = ?", (decision_id,))
            return cur.rowcount > 0

    def save_review(
        self,
        decision_id: str,
        fault_mode: str,
        process_score: int,
        outcome_return_pct: float | None,
        payload_dict: dict[str, Any],
    ) -> str:
        rev_id = f"rev-{uuid.uuid4().hex[:10]}"
        now = _now_iso()
        payload_dict["review_id"] = rev_id
        payload_dict["created_at"] = now
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO reviews (id, decision_id, fault_mode, process_score, outcome_return_pct, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rev_id,
                    decision_id,
                    fault_mode,
                    process_score,
                    outcome_return_pct,
                    json.dumps(payload_dict, ensure_ascii=False),
                    now,
                ),
            )
        return rev_id

    def get_latest_review(self, decision_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT payload_json FROM reviews WHERE decision_id = ? ORDER BY created_at DESC LIMIT 1",
                (decision_id,),
            ).fetchone()
        if not row:
            return None
        return json.loads(row["payload_json"])

    def list_recent_review_contexts(self, limit: int = 6) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM reviews ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            data = json.loads(r["payload_json"])
            ana = data.get("analysis") or {}
            dec = (data.get("timeline") or {}).get("decision") or {}
            out.append(
                {
                    "stock": dec.get("stock_name") or dec.get("thscode"),
                    "date": dec.get("decision_date"),
                    "quadrant": ana.get("quadrant"),
                    "next_decision_context": ana.get("next_decision_context", ""),
                    "biases": [b.get("bias_name") for b in (ana.get("behavioral_biases") or [])],
                }
            )
        return out

    def list_checklists(self) -> list[ChecklistRecord]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM checklists ORDER BY created_at DESC").fetchall()
        return [
            ChecklistRecord(
                id=r["id"],
                title=r["title"],
                trigger_condition=r["trigger_condition"],
                action_rule=r["action_rule"],
                category=r["category"],
                source_decision_id=r["source_decision_id"],
                source_stock=r["source_stock"] or "",
                is_active=bool(r["is_active"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def create_checklist(self, payload: ChecklistCreate) -> ChecklistRecord:
        cid = f"chk-{uuid.uuid4().hex[:10]}"
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO checklists (
                    id, title, trigger_condition, action_rule, category,
                    source_decision_id, source_stock, is_active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    cid,
                    payload.title.strip(),
                    payload.trigger_condition.strip(),
                    payload.action_rule.strip(),
                    payload.category.strip() or "入场前检查",
                    payload.source_decision_id,
                    payload.source_stock.strip(),
                    now,
                ),
            )
        return ChecklistRecord(
            id=cid,
            title=payload.title.strip(),
            trigger_condition=payload.trigger_condition.strip(),
            action_rule=payload.action_rule.strip(),
            category=payload.category.strip() or "入场前检查",
            source_decision_id=payload.source_decision_id,
            source_stock=payload.source_stock.strip(),
            is_active=True,
            created_at=now,
        )

    def toggle_checklist(self, checklist_id: str) -> ChecklistRecord | None:
        with self._conn() as conn:
            row = conn.execute("SELECT is_active FROM checklists WHERE id = ?", (checklist_id,)).fetchone()
            if not row:
                return None
            new_val = 0 if row["is_active"] else 1
            conn.execute("UPDATE checklists SET is_active = ? WHERE id = ?", (new_val, checklist_id))
        for item in self.list_checklists():
            if item.id == checklist_id:
                return item
        return None

    def delete_checklist(self, checklist_id: str) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM checklists WHERE id = ?", (checklist_id,))
            return cur.rowcount > 0


storage = Storage()
