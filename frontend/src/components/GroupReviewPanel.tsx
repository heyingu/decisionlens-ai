import { useState } from 'react'
import { Layers, Loader2, ShieldCheck, BookMarked } from 'lucide-react'
import { api } from '../api'
import type { DecisionRecord, GroupReviewResponse } from '../types'

interface Props {
  decisions: DecisionRecord[]
  onRefreshDecisions: () => Promise<void>
}

export function GroupReviewPanel({ decisions, onRefreshDecisions }: Props) {
  const [selected, setSelected] = useState<string[]>(decisions.slice(0, 3).map((d) => d.id))
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<GroupReviewResponse | null>(null)
  const [error, setError] = useState('')

  const toggle = (id: string) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))
  }

  const handleRun = async () => {
    if (selected.length < 2) {
      setError('请至少勾选 2 笔历史决策进行组合横向复盘')
      return
    }
    setError('')
    setLoading(true)
    try {
      const res = await api.runGroupReview(selected)
      setResult(res)
      await onRefreshDecisions()
    } catch (err) {
      setError(String(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-1.5 text-base font-bold text-slate-900">
              <Layers className="h-4 w-4 text-indigo-600" />
              多笔历史决策横向组合复盘
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              勾选一组历史交易，跨笔统计过程质量分、四象限分布与高频行为偏差，沉淀个人投资纪律手册（未复盘样本会自动补齐单笔复盘）。
            </p>
          </div>
          <button
            type="button"
            disabled={loading || selected.length < 2}
            onClick={handleRun}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Layers className="h-3.5 w-3.5" />}
            {loading ? '正在跨笔汇总复盘...' : `对已选 ${selected.length} 笔决策生成组合复盘`}
          </button>
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 pr-3">选择</th>
                <th className="py-2 pr-3">标的</th>
                <th className="py-2 pr-3">方向</th>
                <th className="py-2 pr-3">决策日期 T0</th>
                <th className="py-2 pr-3">情绪标签</th>
                <th className="py-2 pr-3">事前过程分</th>
                <th className="py-2">事后方向收益</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {decisions.map((d) => (
                <tr key={d.id} className="hover:bg-slate-50">
                  <td className="py-2.5 pr-3">
                    <input
                      type="checkbox"
                      checked={selected.includes(d.id)}
                      onChange={() => toggle(d.id)}
                      className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                    />
                  </td>
                  <td className="py-2.5 pr-3 font-semibold text-slate-900">
                    {d.stock_name} <span className="font-mono text-slate-400">{d.thscode}</span>
                  </td>
                  <td className="py-2.5 pr-3">{d.action}</td>
                  <td className="py-2.5 pr-3 tabular-nums">{d.decision_date}</td>
                  <td className="py-2.5 pr-3">{d.emotion_tag}</td>
                  <td className="py-2.5 pr-3 tabular-nums">
                    {d.latest_process_score !== null && d.latest_process_score !== undefined
                      ? `${d.latest_process_score} 分`
                      : '待复盘'}
                  </td>
                  <td className="py-2.5 tabular-nums">
                    {d.latest_outcome_return_pct !== null && d.latest_outcome_return_pct !== undefined
                      ? `${d.latest_outcome_return_pct > 0 ? '+' : ''}${d.latest_outcome_return_pct.toFixed(2)}%`
                      : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
      </div>

      {result && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="text-xs text-slate-500">组合平均事前流程分</div>
              <div className="mt-1 text-3xl font-extrabold text-indigo-600 tabular-nums">
                {result.avg_process_score}
              </div>
              <div className="mt-1 text-xs text-slate-500">样本数：{result.decision_count} 笔</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="text-xs text-slate-500">事后方向调整胜率</div>
              <div className="mt-1 text-3xl font-extrabold text-slate-900 tabular-nums">
                {result.win_rate_pct}%
              </div>
              <div className="mt-1 text-xs text-slate-500">结果不等同于过程质量</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="text-xs text-slate-500">过程-结果四象限分布</div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {Object.entries(result.quadrant_distribution).map(([k, v]) => (
                  <span
                    key={k}
                    className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-800"
                  >
                    {k} × {v}
                  </span>
                ))}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h4 className="text-sm font-bold text-slate-900">高频行为偏差与共性模式</h4>
              <p className="mt-2 text-xs leading-relaxed text-slate-700">{result.meta_summary}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {result.top_biases.map((b, i) => (
                  <span
                    key={i}
                    className="rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-semibold text-rose-800"
                  >
                    {b.bias_name}（{b.count}次 · {b.stocks.join('、')}）
                  </span>
                ))}
              </div>
              <ul className="mt-3 list-disc space-y-1.5 pl-4 text-xs text-slate-700">
                {result.recurring_patterns.map((p, i) => (
                  <li key={i}>{p}</li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-5 shadow-xs">
              <h4 className="flex items-center gap-1.5 text-sm font-bold text-indigo-950">
                <BookMarked className="h-4 w-4 text-indigo-600" />
                个人投资纪律手册（Principles Playbook）
              </h4>
              <ol className="mt-3 list-decimal space-y-2 pl-4 text-xs leading-relaxed text-slate-800">
                {result.principles_playbook.map((p, i) => (
                  <li key={i} className="rounded-lg bg-white p-2.5 border border-indigo-100">
                    {p}
                  </li>
                ))}
              </ol>
            </div>
          </div>

          <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            {result.compliance.disclaimer}
          </div>
        </div>
      )}
    </div>
  )
}
