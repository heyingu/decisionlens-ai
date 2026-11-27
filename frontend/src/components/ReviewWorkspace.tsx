import { useState } from 'react'
import {
  AlertTriangle,
  BookOpen,
  Brain,
  CheckCircle2,
  FlaskConical,
  HelpCircle,
  Loader2,
  PlusCircle,
  RefreshCw,
  Scale,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import type { DecisionRecord, EvidenceItem, FaultMode, ReviewResponse } from '../types'
import { TimelineChart } from './TimelineChart'

interface Props {
  decision: DecisionRecord
  review: ReviewResponse | null
  loading: boolean
  faultMode: FaultMode
  onFaultModeChange: (m: FaultMode) => void
  onRunReview: (mode: FaultMode) => void
  onSelectEvidence: (ev: EvidenceItem) => void
  onSaveChecklist: (item: {
    title: string
    trigger_condition: string
    action_rule: string
    category: string
    source_decision_id: string
    source_stock: string
  }) => Promise<void>
}

const FAULT_OPTIONS: Array<{ value: FaultMode; label: string }> = [
  { value: 'none', label: '正常模式（真实扶摇 + iFinD + DeepSeek）' },
  { value: 'missing_events', label: '故障注入：资讯/公告接口超时' },
  { value: 'stale_market', label: '故障注入：行情数据过期截断' },
  { value: 'source_conflict', label: '故障注入：多源价格口径冲突' },
  { value: 'llm_unavailable', label: '故障注入：AI 服务不可用降级' },
]

export function ReviewWorkspace({
  decision,
  review,
  loading,
  faultMode,
  onFaultModeChange,
  onRunReview,
  onSelectEvidence,
  onSaveChecklist,
}: Props) {
  const [savedTitles, setSavedTitles] = useState<Set<string>>(new Set())

  const evidenceMap = new Map<string, EvidenceItem>(
    (review?.timeline.evidence_items || []).map((e) => [e.id, e]),
  )

  const renderRefPills = (refs: string[]) => {
    if (!refs || refs.length === 0) return null
    return (
      <span className="ml-1.5 inline-flex flex-wrap gap-1 align-middle">
        {refs.map((id) => {
          const ev = evidenceMap.get(id)
          return (
            <button
              key={id}
              type="button"
              onClick={() => ev && onSelectEvidence(ev)}
              disabled={!ev}
              className="rounded border border-indigo-200 bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
              title={ev ? `点击溯源：${ev.title}` : id}
            >
              {id}
            </button>
          )
        })}
      </span>
    )
  }

  const handleSave = async (s: {
    title: string
    trigger_condition: string
    action_rule: string
    category: string
  }) => {
    await onSaveChecklist({
      ...s,
      source_decision_id: decision.id,
      source_stock: decision.stock_name || decision.thscode,
    })
    setSavedTitles((prev) => new Set(prev).add(s.title))
  }

  const fmtPct = (v?: number | null) => {
    if (v === null || v === undefined) return '—'
    return `${v > 0 ? '+' : ''}${v.toFixed(2)}%`
  }

  return (
    <div className="space-y-5">
      {/* 顶部控制条 */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-indigo-600 px-2 py-0.5 text-xs font-bold text-white">
                {decision.action}
              </span>
              <h2 className="text-lg font-bold text-slate-900">
                {decision.stock_name || decision.thscode}
              </h2>
              <span className="font-mono text-xs text-slate-500">{decision.thscode}</span>
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-600 tabular-nums">
                T0: {decision.decision_date}
                {decision.exit_date ? ` → ${decision.exit_date}` : ''}
              </span>
              <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 border border-amber-200">
                情绪：{decision.emotion_tag}
              </span>
            </div>
            <p className="mt-2 text-sm text-slate-700">
              <span className="font-semibold text-slate-900">当时理由：</span>
              {decision.thesis}
            </p>
            {(decision.expected_catalyst || decision.stop_loss_plan) && (
              <div className="mt-1.5 flex flex-wrap gap-4 text-xs text-slate-500">
                {decision.expected_catalyst && <span>预期催化：{decision.expected_catalyst}</span>}
                <span>
                  事前退出/止损计划：{decision.stop_loss_plan || '（未记录）'}
                </span>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5">
              <FlaskConical className="h-3.5 w-3.5 text-slate-500" />
              <select
                value={faultMode}
                onChange={(e) => onFaultModeChange(e.target.value as FaultMode)}
                className="bg-transparent text-xs font-medium text-slate-700 outline-none"
                aria-label="选择数据或异常测试模式"
              >
                {FAULT_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              disabled={loading}
              onClick={() => onRunReview(faultMode)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700 disabled:opacity-60"
            >
              {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
              {loading ? '正在取数与深度复盘...' : review ? '重新运行复盘' : '开始 AI 复盘'}
            </button>
          </div>
        </div>
      </div>

      {!review && !loading && (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <Brain className="mx-auto h-10 w-10 text-indigo-500" />
          <h3 className="mt-3 text-base font-semibold text-slate-900">尚未对该笔决策执行复盘</h3>
          <p className="mx-auto mt-1 max-w-md text-xs text-slate-500">
            点击右上角「开始 AI 复盘」，系统将自动调用扶摇历史 K 线、沪深300基准与 iFinD 公告资讯，按 T0 信息截止线隔离事前/事后证据并生成结构化复盘报告。
          </p>
          <button
            type="button"
            onClick={() => onRunReview(faultMode)}
            className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            立即生成防后见之明复盘报告
          </button>
        </div>
      )}

      {loading && (
        <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-8 text-center">
          <Loader2 className="mx-auto h-8 w-8 animate-spin text-indigo-600" />
          <p className="mt-3 text-sm font-medium text-indigo-900">
            正在并行拉取扶摇前复权行情、沪深300基准、iFinD 事前/事后新闻公告，并执行 DeepSeek 归因分析...
          </p>
          <p className="mt-1 text-xs text-indigo-700">通常耗时 5–15 秒，请稍候</p>
        </div>
      )}

      {review && !loading && (
        <>
          {/* 数据健康与显式降级提示横幅 */}
          {review.timeline.data_health.status !== 'healthy' && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
              <div className="flex items-start gap-2.5">
                <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-red-600" />
                <div className="space-y-1.5">
                  <div className="font-semibold">
                    数据源异常 / 显式降级预警（状态：{review.timeline.data_health.status}）
                  </div>
                  <p className="text-xs leading-relaxed text-red-800">
                    {review.timeline.data_health.degradation_notice}
                  </p>
                  {review.timeline.data_health.warnings.length > 0 && (
                    <ul className="list-disc space-y-1 pl-4 text-xs text-red-800">
                      {review.timeline.data_health.warnings.map((w, i) => (
                        <li key={i}>
                          <span className="font-semibold">[{w.source}]</span> {w.message} —— {w.impact}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* 核心评分与四象限概览 */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs md:col-span-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-indigo-600">核心复盘结论</span>
                <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-800">
                  {review.analysis.quadrant}
                </span>
              </div>
              <h3 className="mt-1.5 text-base font-bold text-slate-900">{review.analysis.headline}</h3>
              <p className="mt-2 rounded-lg bg-sky-50/80 px-3 py-2 text-xs leading-relaxed text-sky-900 border border-sky-100">
                <span className="font-semibold">防后见之明边界：</span>
                {review.analysis.anti_hindsight_boundary_note}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="text-xs font-medium text-slate-500">事前决策过程分（独立于结果）</div>
              <div className="mt-2 flex items-baseline gap-1.5">
                <span className="text-3xl font-extrabold text-indigo-600 tabular-nums">
                  {review.analysis.ex_ante_process_score}
                </span>
                <span className="text-xs text-slate-400">/ 100</span>
              </div>
              <p className="mt-2 line-clamp-3 text-xs text-slate-600">
                {review.analysis.ex_ante_score_rationale}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="text-xs font-medium text-slate-500">事后方向收益 & 相对沪深300 Alpha</div>
              <div className="mt-2 flex items-baseline gap-2 tabular-nums">
                <span
                  className={`text-2xl font-extrabold ${
                    (review.timeline.quant.ex_post_return_pct ?? 0) >= 0
                      ? 'text-red-600'
                      : 'text-emerald-600'
                  }`}
                >
                  {fmtPct(review.timeline.quant.ex_post_return_pct)}
                </span>
                <span className="text-xs text-slate-500">
                  Alpha {fmtPct(review.timeline.quant.ex_post_alpha_pct)}
                </span>
              </div>
              <div className="mt-2 space-y-0.5 text-[11px] text-slate-500 tabular-nums">
                <div>决策前20日：{fmtPct(review.timeline.quant.ex_ante_20d_return_pct)}</div>
                <div>
                  事后 MFE / MAE：{fmtPct(review.timeline.quant.ex_post_max_favorable_pct)} /{' '}
                  {fmtPct(review.timeline.quant.ex_post_max_adverse_pct)}
                </div>
              </div>
            </div>
          </div>

          {/* K 线 + 沪深300 + T0截止线 + 事件对齐图表 */}
          <TimelineChart
            timeline={review.timeline}
            onSelectEvidence={(id) => {
              const ev = evidenceMap.get(id)
              if (ev) onSelectEvidence(ev)
            }}
          />

          {/* 事前可知 vs 事后变化 双栏事件与证据面板 */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-sky-200 bg-sky-50/30 p-4">
              <div className="mb-3 flex items-center justify-between">
                <h4 className="text-sm font-bold text-sky-950">
                  事前可知信息窗口（Ex-ante · ≤ {review.decision_id ? review.timeline.decision.decision_date : ''}）
                </h4>
                <span className="rounded bg-sky-100 px-2 py-0.5 text-[11px] font-medium text-sky-800">
                  决策当时可见
                </span>
              </div>
              <div className="space-y-2">
                {review.timeline.evidence_items
                  .filter((e) => e.phase === 'ex_ante')
                  .map((ev) => (
                    <button
                      key={ev.id}
                      type="button"
                      onClick={() => onSelectEvidence(ev)}
                      className="w-full rounded-lg border border-sky-100 bg-white p-3 text-left transition hover:border-sky-300 hover:shadow-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[11px] font-bold text-sky-700">{ev.id}</span>
                        <span className="text-[11px] text-slate-400 tabular-nums">{ev.timestamp}</span>
                      </div>
                      <div className="mt-1 text-xs font-semibold text-slate-900">{ev.title}</div>
                      <div className="mt-0.5 text-xs text-slate-600 line-clamp-2">{ev.value_summary}</div>
                    </button>
                  ))}
              </div>
            </div>

            <div className="rounded-xl border border-amber-200 bg-amber-50/30 p-4">
              <div className="mb-3 flex items-center justify-between">
                <h4 className="text-sm font-bold text-amber-950">
                  事后变化与验证窗口（Ex-post · &gt; {review.timeline.decision.decision_date}）
                </h4>
                <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                  决策当日不可知
                </span>
              </div>
              <div className="space-y-2">
                {review.timeline.evidence_items.filter((e) => e.phase === 'ex_post').length === 0 ? (
                  <div className="rounded-lg border border-amber-200/70 bg-white p-4 text-xs text-amber-800">
                    无可用事后窗口证据（可能受故障注入或日期边界影响）。
                  </div>
                ) : (
                  review.timeline.evidence_items
                    .filter((e) => e.phase === 'ex_post')
                    .map((ev) => (
                      <button
                        key={ev.id}
                        type="button"
                        onClick={() => onSelectEvidence(ev)}
                        className="w-full rounded-lg border border-amber-100 bg-white p-3 text-left transition hover:border-amber-300 hover:shadow-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[11px] font-bold text-amber-700">{ev.id}</span>
                          <span className="text-[11px] text-slate-400 tabular-nums">{ev.timestamp}</span>
                        </div>
                        <div className="mt-1 text-xs font-semibold text-slate-900">{ev.title}</div>
                        <div className="mt-0.5 text-xs text-slate-600 line-clamp-2">{ev.value_summary}</div>
                      </button>
                    ))
                )}
              </div>
            </div>
          </div>

          {/* 事实 / 推断 / 不确定 三层分离 */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <h4 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                客观事实（Facts）
              </h4>
              <ul className="mt-3 space-y-2.5 text-xs leading-relaxed text-slate-700">
                {review.analysis.facts.map((item, idx) => (
                  <li key={idx} className="rounded-lg bg-slate-50 p-2.5">
                    {item.statement}
                    {renderRefPills(item.evidence_refs)}
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <h4 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
                <Scale className="h-4 w-4 text-indigo-600" />
                逻辑推断（Inferences）
              </h4>
              <ul className="mt-3 space-y-2.5 text-xs leading-relaxed text-slate-700">
                {review.analysis.inferences.map((item, idx) => (
                  <li key={idx} className="rounded-lg bg-indigo-50/40 p-2.5">
                    {item.statement}
                    {renderRefPills(item.evidence_refs)}
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <h4 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
                <HelpCircle className="h-4 w-4 text-amber-600" />
                不确定因素与盲区（Uncertainties）
              </h4>
              <ul className="mt-3 space-y-2.5 text-xs leading-relaxed text-slate-700">
                {review.analysis.uncertainties.map((item, idx) => (
                  <li key={idx} className="rounded-lg bg-amber-50/50 p-2.5">
                    {item.statement}
                    {renderRefPills(item.evidence_refs)}
                  </li>
                ))}
              </ul>
            </div>
          </div>

          {/* 事实归因 & 行为偏差 */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <h4 className="text-sm font-bold text-slate-900">事实归因拆解（Beta / Alpha / 时点与事件）</h4>
              <div className="mt-3 space-y-2.5">
                {review.analysis.fact_attribution.map((f, i) => (
                  <div key={i} className="rounded-lg border border-slate-100 bg-slate-50/80 p-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-900">{f.dimension}</span>
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                          f.contribution_direction === 'positive'
                            ? 'bg-emerald-100 text-emerald-800'
                            : f.contribution_direction === 'negative'
                              ? 'bg-red-100 text-red-800'
                              : 'bg-slate-200 text-slate-700'
                        }`}
                      >
                        {f.contribution_direction}
                      </span>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-700">
                      {f.explanation}
                      {renderRefPills(f.evidence_refs)}
                    </p>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <h4 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
                <AlertTriangle className="h-4 w-4 text-rose-500" />
                行为偏差诊断（Behavioral Biases）
              </h4>
              <div className="mt-3 space-y-2.5">
                {review.analysis.behavioral_biases.length === 0 ? (
                  <p className="text-xs text-slate-500">本次复盘未检出显著高风险行为偏差。</p>
                ) : (
                  review.analysis.behavioral_biases.map((b, i) => (
                    <div key={i} className="rounded-lg border border-rose-100 bg-rose-50/40 p-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-rose-950">{b.bias_name}</span>
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                            b.severity === 'high'
                              ? 'bg-rose-600 text-white'
                              : b.severity === 'medium'
                                ? 'bg-amber-100 text-amber-800'
                                : 'bg-slate-200 text-slate-700'
                          }`}
                        >
                          {b.severity === 'high' ? '高风险' : b.severity === 'medium' ? '中风险' : '低风险'}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-700">
                        <span className="font-semibold">具体表现：</span>
                        {b.manifestation}
                        {renderRefPills(b.evidence_refs)}
                      </p>
                      <p className="mt-1 text-xs text-emerald-800">
                        <span className="font-semibold">改进对策：</span>
                        {b.countermeasure}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* 学习沉淀：下次决策上下文 + 一键加入检查清单 */}
          <div className="rounded-xl border border-indigo-200 bg-gradient-to-br from-indigo-50/70 to-white p-5 shadow-xs">
            <div className="flex items-center gap-2">
              <BookOpen className="h-5 w-5 text-indigo-600" />
              <h4 className="text-sm font-bold text-slate-900">
                可复用学习沉淀（自动注入下一次决策预检上下文）
              </h4>
            </div>
            <p className="mt-2 rounded-lg border border-indigo-100 bg-white p-3 text-xs leading-relaxed text-slate-700">
              {review.analysis.next_decision_context}
            </p>

            <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
              {review.analysis.checklist_suggestions.map((s, idx) => {
                const saved = savedTitles.has(s.title)
                return (
                  <div
                    key={idx}
                    className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-3.5"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-slate-900">{s.title}</span>
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] text-slate-600">
                          {s.category}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs text-slate-600">
                        <span className="font-semibold text-slate-800">触发条件：</span>
                        {s.trigger_condition}
                      </p>
                      <p className="mt-1 text-xs text-slate-600">
                        <span className="font-semibold text-slate-800">核验动作：</span>
                        {s.action_rule}
                        {renderRefPills(s.evidence_refs)}
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={saved}
                      onClick={() => handleSave(s)}
                      className={`mt-3 inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                        saved
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : 'bg-indigo-600 text-white hover:bg-indigo-700'
                      }`}
                    >
                      {saved ? <CheckCircle2 className="h-3.5 w-3.5" /> : <PlusCircle className="h-3.5 w-3.5" />}
                      {saved ? '已沉淀至我的检查清单' : '一键沉淀至检查清单'}
                    </button>
                  </div>
                )
              })}
            </div>
          </div>

          {/* 合规校验声明 */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5 text-[11px] text-slate-500">
            <div className="flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              <span>{review.compliance.disclaimer}</span>
            </div>
            <span className="font-mono text-[10px] text-slate-400">
              合规校验：{review.compliance.sanitized ? '已触发敏感词脱敏拦截' : '通过（无买卖/涨跌预测越界）'}
            </span>
          </div>
        </>
      )}
    </div>
  )
}
