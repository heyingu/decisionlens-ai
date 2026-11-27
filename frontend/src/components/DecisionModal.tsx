import { useState } from 'react'
import { Search, Upload, X, Loader2 } from 'lucide-react'
import { api } from '../api'
import type { ActionType, DecisionCreate, TickerItem } from '../types'

interface Props {
  open: boolean
  onClose: () => void
  onCreated: () => Promise<void>
}

export function DecisionModal({ open, onClose, onCreated }: Props) {
  const [query, setQuery] = useState('')
  const [candidates, setCandidates] = useState<TickerItem[]>([])
  const [searching, setSearching] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const [form, setForm] = useState<DecisionCreate>({
    thscode: '600519.SH',
    stock_name: '贵州茅台',
    action: 'BUY',
    decision_date: '2024-10-08',
    exit_date: '2024-11-15',
    decision_price: null,
    position_pct: 20,
    thesis: '',
    expected_catalyst: '',
    stop_loss_plan: '',
    emotion_tag: '理性分析',
    notes: '',
  })

  if (!open) return null

  const handleSearch = async () => {
    if (!query.trim()) return
    setSearching(true)
    try {
      const res = await api.searchTickers(query.trim())
      setCandidates(res.items || [])
    } catch {
      setCandidates([])
    } finally {
      setSearching(false)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (form.thesis.trim().length < 5) {
      setError('请至少填写 5 个字的当时决策理由')
      return
    }
    setSubmitting(true)
    try {
      await api.createDecision(form)
      await onCreated()
      onClose()
    } catch (err) {
      setError(String(err))
    } finally {
      setSubmitting(false)
    }
  }

  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setSubmitting(true)
    setError('')
    try {
      await api.importDecisionsCsv(file)
      await onCreated()
      onClose()
    } catch (err) {
      setError(`CSV 导入失败: ${err}`)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="录入历史投资决策"
      onClick={onClose}
    >
      <div
        className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 pb-3">
          <h3 className="text-base font-bold text-slate-900">录入历史投资决策（支持扶摇标的检索 / CSV 导入）</h3>
          <button type="button" onClick={onClose} className="rounded-lg p-1 text-slate-500 hover:bg-slate-100">
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* 扶摇标的搜索 */}
        <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-3">
          <label className="text-xs font-semibold text-slate-700">快速检索 A 股标的（实时调用扶摇代码表）</label>
          <div className="mt-1.5 flex gap-2">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), handleSearch())}
              placeholder="输入股票简称或代码，例如：平安、300750、同花顺"
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs outline-none focus:border-indigo-500"
            />
            <button
              type="button"
              onClick={handleSearch}
              className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-900"
            >
              {searching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />}
              检索
            </button>
          </div>
          {candidates.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {candidates.map((c) => (
                <button
                  key={c.thscode}
                  type="button"
                  onClick={() => {
                    setForm((f) => ({ ...f, thscode: c.thscode, stock_name: c.name }))
                    setCandidates([])
                  }}
                  className="rounded-md border border-indigo-200 bg-white px-2.5 py-1 text-xs text-slate-800 hover:bg-indigo-50"
                >
                  {c.name} <span className="font-mono text-slate-500">{c.thscode}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3 text-xs">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <div>
              <label className="font-semibold text-slate-700">标的代码 *</label>
              <input
                required
                value={form.thscode}
                onChange={(e) => setForm({ ...form, thscode: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 font-mono"
              />
            </div>
            <div>
              <label className="font-semibold text-slate-700">股票名称</label>
              <input
                value={form.stock_name}
                onChange={(e) => setForm({ ...form, stock_name: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5"
              />
            </div>
            <div>
              <label className="font-semibold text-slate-700">交易方向 *</label>
              <select
                value={form.action}
                onChange={(e) => setForm({ ...form, action: e.target.value as ActionType })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5"
              >
                <option value="BUY">BUY 买入建仓</option>
                <option value="ADD">ADD 加仓</option>
                <option value="SELL">SELL 卖出清仓</option>
                <option value="REDUCE">REDUCE 减仓</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <label className="font-semibold text-slate-700">决策日期 T0 *</label>
              <input
                type="date"
                required
                value={form.decision_date}
                onChange={(e) => setForm({ ...form, decision_date: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
            </div>
            <div>
              <label className="font-semibold text-slate-700">退出/截止日期</label>
              <input
                type="date"
                value={form.exit_date || ''}
                onChange={(e) => setForm({ ...form, exit_date: e.target.value || null })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
            </div>
            <div>
              <label className="font-semibold text-slate-700">仓位占比 (%)</label>
              <input
                type="number"
                min={0}
                max={100}
                value={form.position_pct}
                onChange={(e) => setForm({ ...form, position_pct: Number(e.target.value) })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
            </div>
            <div>
              <label className="font-semibold text-slate-700">当时情绪标签</label>
              <select
                value={form.emotion_tag}
                onChange={(e) => setForm({ ...form, emotion_tag: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
              >
                <option value="理性分析">理性分析</option>
                <option value="FOMO追高">FOMO追高</option>
                <option value="恐慌割肉">恐慌割肉</option>
                <option value="落袋焦虑">落袋焦虑</option>
                <option value="冲动交易">冲动交易</option>
                <option value="逆向抄底">逆向抄底</option>
              </select>
            </div>
          </div>

          <div>
            <label className="font-semibold text-slate-700">当时的核心理由与假设（事前自述）*</label>
            <textarea
              required
              rows={3}
              value={form.thesis}
              onChange={(e) => setForm({ ...form, thesis: e.target.value })}
              placeholder="还原你在决策当天的真实想法，例如：看到行业政策催化或财报超预期，认为估值处于低位..."
              className="mt-1 w-full rounded-lg border border-slate-300 p-2.5 outline-none focus:border-indigo-500"
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="font-semibold text-slate-700">预期催化/验证条件</label>
              <input
                value={form.expected_catalyst}
                onChange={(e) => setForm({ ...form, expected_catalyst: e.target.value })}
                placeholder="例如：季报营收增速保持 20% 以上"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5"
              />
            </div>
            <div>
              <label className="font-semibold text-slate-700">事前止损/退出计划</label>
              <input
                value={form.stop_loss_plan}
                onChange={(e) => setForm({ ...form, stop_loss_plan: e.target.value })}
                placeholder="例如：跌破关键支撑位或核心假设证伪时退出"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5"
              />
            </div>
          </div>

          {error && <div className="rounded-lg bg-red-50 p-2.5 text-red-700">{error}</div>}

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-3">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-100">
              <Upload className="h-3.5 w-3.5" />
              批量导入 CSV
              <input type="file" accept=".csv" onChange={handleCsvUpload} className="hidden" />
            </label>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-slate-200 px-4 py-1.5 font-medium text-slate-600 hover:bg-slate-50"
              >
                取消
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-lg bg-indigo-600 px-5 py-1.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {submitting ? '保存中...' : '保存并进入复盘'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  )
}
