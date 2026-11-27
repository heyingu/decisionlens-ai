import { useState } from 'react'
import {
  CheckSquare,
  Loader2,
  Plus,
  ShieldCheck,
  Sparkles,
  Trash2,
  AlertTriangle,
} from 'lucide-react'
import { api } from '../api'
import type { ActionType, ChecklistRecord, PrecheckResponse } from '../types'

interface Props {
  checklists: ChecklistRecord[]
  onRefreshChecklists: () => Promise<void>
}

export function LearningHub({ checklists, onRefreshChecklists }: Props) {
  const [newRule, setNewRule] = useState({
    title: '',
    trigger_condition: '',
    action_rule: '',
    category: '入场前检查',
  })
  const [adding, setAdding] = useState(false)

  const [plan, setPlan] = useState({
    thscode: '300033.SZ',
    stock_name: '同花顺',
    planned_action: 'BUY' as ActionType,
    planned_thesis: '近期成交量放大且AI金融产品热度上升，担心踏空想先建仓25%，还没想好具体止损位。',
    emotion_tag: 'FOMO追高',
    position_pct: 25,
  })
  const [precheckLoading, setPrecheckLoading] = useState(false)
  const [precheckResult, setPrecheckResult] = useState<PrecheckResponse | null>(null)

  const handleAddRule = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newRule.title.trim() || !newRule.action_rule.trim()) return
    setAdding(true)
    try {
      await api.createChecklist(newRule)
      setNewRule({ title: '', trigger_condition: '', action_rule: '', category: '入场前检查' })
      await onRefreshChecklists()
    } finally {
      setAdding(false)
    }
  }

  const handleRunPrecheck = async (e: React.FormEvent) => {
    e.preventDefault()
    setPrecheckLoading(true)
    try {
      const res = await api.runPrecheck(plan)
      setPrecheckResult(res)
    } finally {
      setPrecheckLoading(false)
    }
  }

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* 左侧：沉淀的个人检查清单库 */}
      <div className="space-y-4 lg:col-span-5">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <CheckSquare className="h-4 w-4 text-indigo-600" />
              我的复盘检查清单库（{checklists.filter((c) => c.is_active).length}/{checklists.length} 启用）
            </h3>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            启用的清单条目会在右侧「下一次决策前预检」时自动注入 AI 上下文，防止重复踩坑。
          </p>

          <div className="mt-3 space-y-2.5">
            {checklists.map((c) => (
              <div
                key={c.id}
                className={`rounded-lg border p-3 transition ${
                  c.is_active ? 'border-slate-200 bg-white' : 'border-slate-100 bg-slate-50 opacity-60'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <label className="flex cursor-pointer items-center gap-2">
                    <input
                      type="checkbox"
                      checked={c.is_active}
                      onChange={async () => {
                        await api.toggleChecklist(c.id)
                        await onRefreshChecklists()
                      }}
                      className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                    />
                    <span className="text-xs font-bold text-slate-900">{c.title}</span>
                  </label>
                  <div className="flex items-center gap-1.5">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">
                      {c.category}
                    </span>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.deleteChecklist(c.id)
                        await onRefreshChecklists()
                      }}
                      className="text-slate-400 hover:text-red-600"
                      aria-label="删除清单"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <p className="mt-1.5 text-[11px] text-slate-600">触发：{c.trigger_condition}</p>
                <p className="mt-0.5 text-[11px] text-slate-700">动作：{c.action_rule}</p>
                {c.source_stock && (
                  <div className="mt-1 text-[10px] text-indigo-600">沉淀来源：{c.source_stock} 复盘</div>
                )}
              </div>
            ))}
          </div>

          <form onSubmit={handleAddRule} className="mt-4 space-y-2 border-t border-slate-200 pt-3 text-xs">
            <div className="font-semibold text-slate-800">手动新增个人纪律</div>
            <input
              value={newRule.title}
              onChange={(e) => setNewRule({ ...newRule, title: e.target.value })}
              placeholder="规则名称（如：财报前不重仓押注）"
              className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
            <input
              value={newRule.trigger_condition}
              onChange={(e) => setNewRule({ ...newRule, trigger_condition: e.target.value })}
              placeholder="触发条件"
              className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
            <input
              value={newRule.action_rule}
              onChange={(e) => setNewRule({ ...newRule, action_rule: e.target.value })}
              placeholder="具体核验动作"
              className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
            <button
              type="submit"
              disabled={adding}
              className="inline-flex w-full items-center justify-center gap-1 rounded-lg bg-slate-800 py-1.5 font-semibold text-white hover:bg-slate-900"
            >
              <Plus className="h-3.5 w-3.5" />
              添加到检查清单
            </button>
          </form>
        </div>
      </div>

      {/* 右侧：下一次决策前 Pre-mortem 预检 */}
      <div className="space-y-4 lg:col-span-7">
        <div className="rounded-xl border border-indigo-200 bg-white p-5 shadow-xs">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
            <Sparkles className="h-4 w-4 text-indigo-600" />
            下一次决策前预检（Pre-mortem 魔鬼代言人）
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            输入你拟执行的一笔新计划，AI 将自动加载左侧所有启用的个人检查清单与历史复盘教训，提示潜在重复犯错模式（严禁输出买卖建议）。
          </p>

          <form onSubmit={handleRunPrecheck} className="mt-4 space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div>
                <label className="font-semibold text-slate-700">拟交易代码</label>
                <input
                  value={plan.thscode}
                  onChange={(e) => setPlan({ ...plan, thscode: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 font-mono"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">标的简称</label>
                <input
                  value={plan.stock_name}
                  onChange={(e) => setPlan({ ...plan, stock_name: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">拟定方向</label>
                <select
                  value={plan.planned_action}
                  onChange={(e) => setPlan({ ...plan, planned_action: e.target.value as ActionType })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
                >
                  <option value="BUY">BUY 买入</option>
                  <option value="ADD">ADD 加仓</option>
                  <option value="SELL">SELL 卖出</option>
                  <option value="REDUCE">REDUCE 减仓</option>
                </select>
              </div>
              <div>
                <label className="font-semibold text-slate-700">当前情绪</label>
                <select
                  value={plan.emotion_tag}
                  onChange={(e) => setPlan({ ...plan, emotion_tag: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
                >
                  <option value="FOMO追高">FOMO追高</option>
                  <option value="冷静观察">冷静观察</option>
                  <option value="恐慌割肉">恐慌割肉</option>
                  <option value="落袋焦虑">落袋焦虑</option>
                </select>
              </div>
            </div>

            <div>
              <label className="font-semibold text-slate-700">拟定交易理由与计划</label>
              <textarea
                rows={3}
                value={plan.planned_thesis}
                onChange={(e) => setPlan({ ...plan, planned_thesis: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 p-2.5"
              />
            </div>

            <button
              type="submit"
              disabled={precheckLoading}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {precheckLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              {precheckLoading ? '正在对照个人历史教训体检...' : '运行决策前清单预检'}
            </button>
          </form>

          {precheckResult && (
            <div className="mt-5 space-y-4 border-t border-slate-200 pt-4">
              <div className="rounded-lg bg-indigo-50 p-3 text-xs font-medium text-indigo-950">
                {precheckResult.summary}（已自动比对 {precheckResult.applied_checklist_count} 条启用清单）
              </div>

              {precheckResult.historical_pattern_warnings.length > 0 && (
                <div>
                  <h4 className="flex items-center gap-1 text-xs font-bold text-rose-700">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    历史重复犯错模式预警
                  </h4>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-slate-700">
                    {precheckResult.historical_pattern_warnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div>
                <h4 className="text-xs font-bold text-slate-900">个人清单逐条核验</h4>
                <div className="mt-2 space-y-2">
                  {precheckResult.checklist_evaluations.map((ev, i) => (
                    <div key={i} className="rounded-lg border border-slate-200 p-2.5 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-900">{ev.checklist_title}</span>
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-bold ${
                            ev.status === 'high_risk'
                              ? 'bg-rose-600 text-white'
                              : ev.status === 'warning'
                                ? 'bg-amber-100 text-amber-800'
                                : 'bg-emerald-100 text-emerald-800'
                          }`}
                        >
                          {ev.status === 'high_risk' ? '高风险触发' : ev.status === 'warning' ? '需补充核验' : '通过'}
                        </span>
                      </div>
                      <p className="mt-1 text-slate-600">{ev.explanation}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h4 className="text-xs font-bold text-slate-900">魔鬼代言人反方拷问（Pre-mortem）</h4>
                <ul className="mt-1.5 list-decimal space-y-1 pl-4 text-xs text-slate-700">
                  {precheckResult.devil_advocate_questions.map((q, i) => (
                    <li key={i}>{q}</li>
                  ))}
                </ul>
              </div>

              <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                {precheckResult.compliance.disclaimer}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
