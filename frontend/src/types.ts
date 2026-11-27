export type ActionType = 'BUY' | 'SELL' | 'ADD' | 'REDUCE'
export type FaultMode = 'none' | 'missing_events' | 'stale_market' | 'source_conflict' | 'llm_unavailable'

export interface DecisionCreate {
  thscode: string
  stock_name: string
  action: ActionType
  decision_date: string
  exit_date?: string | null
  decision_price?: number | null
  position_pct: number
  thesis: string
  expected_catalyst: string
  stop_loss_plan: string
  emotion_tag: string
  notes: string
}

export interface DecisionRecord extends DecisionCreate {
  id: string
  created_at: string
  is_demo: boolean
  latest_review_id?: string | null
  latest_process_score?: number | null
  latest_outcome_return_pct?: number | null
}

export interface TickerItem {
  thscode: string
  ticker: string
  name: string
  exchange: string
  asset_type: string
}

export interface EvidenceItem {
  id: string
  phase: 'ex_ante' | 'ex_post' | 'current_snapshot'
  category: 'price' | 'benchmark' | 'news' | 'notice' | 'financial' | 'user_input' | 'system'
  title: string
  value_summary: string
  raw_excerpt: string
  source: string
  timestamp: string
  unit: string
  methodology: string
  raw_fields: Record<string, unknown>
}

export interface DataWarning {
  code: string
  severity: 'warning' | 'error' | 'info'
  source: string
  message: string
  impact: string
}

export interface DataHealthReport {
  status: 'healthy' | 'degraded' | 'partial_missing'
  fault_mode: FaultMode
  fuyao_status: string
  ifind_status: string
  llm_status: string
  warnings: DataWarning[]
  missing_dimensions: string[]
  conflicts: string[]
  degradation_notice: string
}

export interface KlineBar {
  date: string
  date_ms: number
  open: number
  high: number
  low: number
  close: number
  volume: number
  turnover: number
  pct_change?: number | null
  phase: 'ex_ante' | 'decision_day' | 'ex_post'
}

export interface BenchmarkBar {
  date: string
  close: number
  normalized_pct: number
}

export interface TimelineEvent {
  evidence_id: string
  date: string
  phase: 'ex_ante' | 'ex_post'
  event_type: 'news' | 'notice'
  title: string
  summary: string
  source: string
  raw_excerpt: string
}

export interface QuantitativeSummary {
  window_start: string
  window_end: string
  t0_actual_date: string
  t0_close?: number | null
  decision_price_used?: number | null
  ex_ante_20d_return_pct?: number | null
  ex_ante_20d_volatility_pct?: number | null
  ex_ante_volume_ratio?: number | null
  ex_ante_benchmark_return_pct?: number | null
  ex_ante_alpha_pct?: number | null
  ex_post_return_pct?: number | null
  ex_post_benchmark_return_pct?: number | null
  ex_post_alpha_pct?: number | null
  ex_post_max_favorable_pct?: number | null
  ex_post_max_adverse_pct?: number | null
  t_plus_5_return_pct?: number | null
  t_plus_20_return_pct?: number | null
  holding_trading_days: number
  price_methodology: string
  benchmark_name: string
}

export interface TimelinePayload {
  decision: DecisionRecord
  bars: KlineBar[]
  benchmark_bars: BenchmarkBar[]
  events: TimelineEvent[]
  quant: QuantitativeSummary
  evidence_items: EvidenceItem[]
  data_health: DataHealthReport
}

export interface LayeredItem {
  statement: string
  evidence_refs: string[]
}

export interface AttributionFactor {
  dimension: string
  contribution_direction: 'positive' | 'negative' | 'neutral' | 'uncertain'
  explanation: string
  evidence_refs: string[]
}

export interface BehavioralBiasItem {
  bias_name: string
  severity: 'high' | 'medium' | 'low'
  manifestation: string
  countermeasure: string
  evidence_refs: string[]
}

export interface ChecklistSuggestion {
  title: string
  trigger_condition: string
  action_rule: string
  category: '入场前检查' | '仓位与风控' | '情绪管理' | '事件与信息核验'
  evidence_refs: string[]
}

export interface ComplianceAudit {
  passed: boolean
  sanitized: boolean
  flagged_phrases: string[]
  disclaimer: string
}

export interface ReviewAnalysis {
  headline: string
  quadrant: string
  ex_ante_process_score: number
  ex_ante_score_rationale: string
  anti_hindsight_boundary_note: string
  facts: LayeredItem[]
  inferences: LayeredItem[]
  uncertainties: LayeredItem[]
  fact_attribution: AttributionFactor[]
  behavioral_biases: BehavioralBiasItem[]
  next_decision_context: string
  checklist_suggestions: ChecklistSuggestion[]
}

export interface ReviewResponse {
  review_id: string
  decision_id: string
  created_at: string
  timeline: TimelinePayload
  analysis: ReviewAnalysis
  compliance: ComplianceAudit
}

export interface ChecklistRecord {
  id: string
  title: string
  trigger_condition: string
  action_rule: string
  category: string
  source_decision_id?: string | null
  source_stock: string
  is_active: boolean
  created_at: string
}

export interface PrecheckRequest {
  thscode: string
  stock_name: string
  planned_action: ActionType
  planned_thesis: string
  emotion_tag: string
  position_pct: number
}

export interface PrecheckFlag {
  checklist_title: string
  status: 'pass' | 'warning' | 'high_risk'
  explanation: string
}

export interface PrecheckResponse {
  summary: string
  historical_pattern_warnings: string[]
  checklist_evaluations: PrecheckFlag[]
  devil_advocate_questions: string[]
  uncertainties: string[]
  applied_checklist_count: number
  compliance: ComplianceAudit
}

export interface GroupReviewResponse {
  decision_count: number
  avg_process_score: number
  win_rate_pct: number
  quadrant_distribution: Record<string, number>
  top_biases: Array<{ bias_name: string; count: number; stocks: string[] }>
  meta_summary: string
  recurring_patterns: string[]
  principles_playbook: string[]
  compliance: ComplianceAudit
}
