from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


ActionType = Literal["BUY", "SELL", "ADD", "REDUCE"]
FaultMode = Literal[
    "none",
    "missing_events",
    "stale_market",
    "source_conflict",
    "llm_unavailable",
]
PhaseType = Literal["ex_ante", "ex_post", "current_snapshot"]


class DecisionCreate(BaseModel):
    thscode: str = Field(..., description="同花顺标准代码，如 600519.SH")
    stock_name: str = Field("", description="股票简称，留空则自动解析")
    action: ActionType = Field("BUY", description="交易方向")
    decision_date: str = Field(..., description="决策日期 YYYY-MM-DD (T0)")
    exit_date: str | None = Field(None, description="退出/评估截止日期 YYYY-MM-DD (可选)")
    decision_price: float | None = Field(None, description="成交参考价（元），留空则取 T0 收盘价")
    position_pct: float = Field(20.0, ge=0.0, le=100.0, description="当时仓位占比（%）")
    thesis: str = Field(..., min_length=5, description="当时买入/卖出的核心理由与假设")
    expected_catalyst: str = Field("", description="预期催化或验证条件")
    stop_loss_plan: str = Field("", description="事前设定的止损/退出计划")
    emotion_tag: str = Field("理性分析", description="当时情绪状态标签")
    notes: str = Field("", description="补充背景")


class DecisionRecord(DecisionCreate):
    id: str
    created_at: str
    is_demo: bool = False
    latest_review_id: str | None = None
    latest_process_score: int | None = None
    latest_outcome_return_pct: float | None = None


class EvidenceItem(BaseModel):
    id: str
    phase: PhaseType
    category: Literal["price", "benchmark", "news", "notice", "financial", "user_input", "system"]
    title: str
    value_summary: str
    raw_excerpt: str
    source: str
    timestamp: str
    unit: str = ""
    methodology: str = ""
    raw_fields: dict[str, Any] = Field(default_factory=dict)


class DataWarning(BaseModel):
    code: str
    severity: Literal["warning", "error", "info"]
    source: str
    message: str
    impact: str


class DataHealthReport(BaseModel):
    status: Literal["healthy", "degraded", "partial_missing"] = "healthy"
    fault_mode: FaultMode = "none"
    fuyao_status: str = "ok"
    ifind_status: str = "ok"
    llm_status: str = "ok"
    warnings: list[DataWarning] = Field(default_factory=list)
    missing_dimensions: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    degradation_notice: str = ""


class KlineBar(BaseModel):
    date: str
    date_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    turnover: float
    pct_change: float | None = None
    phase: Literal["ex_ante", "decision_day", "ex_post"]


class BenchmarkBar(BaseModel):
    date: str
    close: float
    normalized_pct: float


class TimelineEvent(BaseModel):
    evidence_id: str
    date: str
    phase: Literal["ex_ante", "ex_post"]
    event_type: Literal["news", "notice"]
    title: str
    summary: str
    source: str
    raw_excerpt: str


class QuantitativeSummary(BaseModel):
    window_start: str = ""
    window_end: str = ""
    t0_actual_date: str = ""
    t0_close: float | None = None
    decision_price_used: float | None = None
    ex_ante_20d_return_pct: float | None = None
    ex_ante_20d_volatility_pct: float | None = None
    ex_ante_volume_ratio: float | None = None
    ex_ante_benchmark_return_pct: float | None = None
    ex_ante_alpha_pct: float | None = None
    ex_post_return_pct: float | None = None
    ex_post_benchmark_return_pct: float | None = None
    ex_post_alpha_pct: float | None = None
    ex_post_max_favorable_pct: float | None = None
    ex_post_max_adverse_pct: float | None = None
    t_plus_5_return_pct: float | None = None
    t_plus_20_return_pct: float | None = None
    holding_trading_days: int = 0
    price_methodology: str = "前复权日线收盘价（CNY，来源：扶摇金融数据API）"
    benchmark_name: str = "沪深300 (000300.SH)"


class TimelinePayload(BaseModel):
    decision: DecisionRecord
    bars: list[KlineBar]
    benchmark_bars: list[BenchmarkBar]
    events: list[TimelineEvent]
    quant: QuantitativeSummary
    evidence_items: list[EvidenceItem]
    data_health: DataHealthReport


class LayeredItem(BaseModel):
    statement: str
    evidence_refs: list[str] = Field(default_factory=list)


class AttributionFactor(BaseModel):
    dimension: str
    contribution_direction: Literal["positive", "negative", "neutral", "uncertain"]
    explanation: str
    evidence_refs: list[str] = Field(default_factory=list)


class BehavioralBiasItem(BaseModel):
    bias_name: str
    severity: Literal["high", "medium", "low"]
    manifestation: str
    countermeasure: str
    evidence_refs: list[str] = Field(default_factory=list)


class ChecklistSuggestion(BaseModel):
    title: str
    trigger_condition: str
    action_rule: str
    category: Literal["入场前检查", "仓位与风控", "情绪管理", "事件与信息核验"]
    evidence_refs: list[str] = Field(default_factory=list)


class ComplianceAudit(BaseModel):
    passed: bool = True
    sanitized: bool = False
    flagged_phrases: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "本复盘报告仅用于历史投资决策过程分析与行为学习，不构成任何证券买卖建议、收益承诺或未来涨跌预测。"
    )


class ReviewAnalysis(BaseModel):
    headline: str
    quadrant: Literal[
        "好决策·好结果",
        "好决策·坏结果",
        "坏决策·好结果",
        "坏决策·坏结果",
        "证据不足·降级评估",
    ]
    ex_ante_process_score: int = Field(..., ge=0, le=100)
    ex_ante_score_rationale: str
    anti_hindsight_boundary_note: str
    facts: list[LayeredItem] = Field(default_factory=list)
    inferences: list[LayeredItem] = Field(default_factory=list)
    uncertainties: list[LayeredItem] = Field(default_factory=list)
    fact_attribution: list[AttributionFactor] = Field(default_factory=list)
    behavioral_biases: list[BehavioralBiasItem] = Field(default_factory=list)
    next_decision_context: str = ""
    checklist_suggestions: list[ChecklistSuggestion] = Field(default_factory=list)


class ReviewResponse(BaseModel):
    review_id: str
    decision_id: str
    created_at: str
    timeline: TimelinePayload
    analysis: ReviewAnalysis
    compliance: ComplianceAudit


class ChecklistRecord(BaseModel):
    id: str
    title: str
    trigger_condition: str
    action_rule: str
    category: str
    source_decision_id: str | None = None
    source_stock: str = ""
    is_active: bool = True
    created_at: str


class ChecklistCreate(BaseModel):
    title: str
    trigger_condition: str
    action_rule: str
    category: str = "入场前检查"
    source_decision_id: str | None = None
    source_stock: str = ""


class PrecheckRequest(BaseModel):
    thscode: str
    stock_name: str = ""
    planned_action: ActionType = "BUY"
    planned_thesis: str = Field(..., min_length=5)
    emotion_tag: str = "冷静观察"
    position_pct: float = Field(15.0, ge=0.0, le=100.0)


class PrecheckFlag(BaseModel):
    checklist_title: str
    status: Literal["pass", "warning", "high_risk"]
    explanation: str


class PrecheckResponse(BaseModel):
    summary: str
    historical_pattern_warnings: list[str]
    checklist_evaluations: list[PrecheckFlag]
    devil_advocate_questions: list[str]
    uncertainties: list[str]
    applied_checklist_count: int
    compliance: ComplianceAudit


class GroupReviewRequest(BaseModel):
    decision_ids: list[str] = Field(..., min_length=2)


class GroupReviewResponse(BaseModel):
    decision_count: int
    avg_process_score: float
    win_rate_pct: float
    quadrant_distribution: dict[str, int]
    top_biases: list[dict[str, Any]]
    meta_summary: str
    recurring_patterns: list[str]
    principles_playbook: list[str]
    compliance: ComplianceAudit
