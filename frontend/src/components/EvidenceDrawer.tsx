import { X, Database, Clock, ShieldCheck } from 'lucide-react'
import type { EvidenceItem } from '../types'

interface Props {
  evidence: EvidenceItem | null
  onClose: () => void
}

export function EvidenceDrawer({ evidence, onClose }: Props) {
  if (!evidence) return null

  const phaseBadge =
    evidence.phase === 'ex_ante'
      ? { label: '事前可知 (Ex-ante)', cls: 'bg-sky-100 text-sky-800 border-sky-200' }
      : evidence.phase === 'ex_post'
        ? { label: '事后信息 (Ex-post · 当日不可知)', cls: 'bg-amber-100 text-amber-800 border-amber-200' }
        : { label: '当前快照', cls: 'bg-slate-100 text-slate-700 border-slate-200' }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="原始证据溯源详情"
      onClick={onClose}
    >
      <div
        className="flex h-full w-full max-w-lg flex-col bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <span className="rounded bg-indigo-600 px-2 py-0.5 font-mono text-xs font-semibold text-white">
              {evidence.id}
            </span>
            <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${phaseBadge.cls}`}>
              {phaseBadge.label}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
            aria-label="关闭证据详情"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5 text-sm">
          <div>
            <h4 className="text-base font-semibold text-slate-900">{evidence.title}</h4>
            <p className="mt-1 rounded-lg bg-slate-50 p-3 font-medium text-slate-800 tabular-nums">
              {evidence.value_summary}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-2 rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-600">
            <div className="flex items-start gap-2">
              <Database className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-600" />
              <div>
                <span className="font-semibold text-slate-800">数据来源：</span>
                {evidence.source}
              </div>
            </div>
            <div className="flex items-start gap-2">
              <Clock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-600" />
              <div>
                <span className="font-semibold text-slate-800">有效时点/区间：</span>
                <span className="tabular-nums">{evidence.timestamp}</span>
                {evidence.unit ? ` · 单位：${evidence.unit}` : ''}
              </div>
            </div>
            <div className="flex items-start gap-2">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-600" />
              <div>
                <span className="font-semibold text-slate-800">统计口径与时间边界：</span>
                {evidence.methodology || '原始接口字段'}
              </div>
            </div>
          </div>

          <div>
            <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
              原始字段 / 原文摘录
            </div>
            <div className="whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs leading-relaxed text-slate-700">
              {evidence.raw_excerpt || '无原文文本'}
            </div>
          </div>

          {Object.keys(evidence.raw_fields || {}).length > 0 && (
            <div>
              <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                结构化原始字段 (Raw Fields)
              </div>
              <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3.5 font-mono text-xs text-slate-100">
                {JSON.stringify(evidence.raw_fields, null, 2)}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
