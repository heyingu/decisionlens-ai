import { useCallback, useEffect, useState } from 'react'
import {
  BookOpenCheck,
  Compass,
  Layers,
  Plus,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { api } from './api'
import type {
  ChecklistRecord,
  DecisionRecord,
  EvidenceItem,
  FaultMode,
  ReviewResponse,
} from './types'
import { ReviewWorkspace } from './components/ReviewWorkspace'
import { EvidenceDrawer } from './components/EvidenceDrawer'
import { DecisionModal } from './components/DecisionModal'
import { LearningHub } from './components/LearningHub'
import { GroupReviewPanel } from './components/GroupReviewPanel'

type TabKey = 'single' | 'group' | 'learning'

export default function App() {
  const [tab, setTab] = useState<TabKey>('single')
  const [decisions, setDecisions] = useState<DecisionRecord[]>([])
  const [selectedId, setSelectedId] = useState<string>('')
  const [review, setReview] = useState<ReviewResponse | null>(null)
  const [reviewLoading, setReviewLoading] = useState(false)
  const [faultMode, setFaultMode] = useState<FaultMode>('none')
  const [activeEvidence, setActiveEvidence] = useState<EvidenceItem | null>(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [checklists, setChecklists] = useState<ChecklistRecord[]>([])
  const [errorBanner, setErrorBanner] = useState('')

  const loadDecisions = useCallback(async () => {
    const list = await api.listDecisions()
    setDecisions(list)
    setSelectedId((prev) => (prev && list.some((d) => d.id === prev) ? prev : list[0]?.id || ''))
  }, [])

  const loadChecklists = useCallback(async () => {
    const list = await api.listChecklists()
    setChecklists(list)
  }, [])

  useEffect(() => {
    loadDecisions().catch((e) => setErrorBanner(`加载决策列表失败：${e}`))
    loadChecklists().catch(() => {})
  }, [loadDecisions, loadChecklists])

  useEffect(() => {
    if (!selectedId) {
      setReview(null)
      return
    }
    api
      .getLatestReview(selectedId)
      .then((rev) => setReview(rev))
      .catch(() => setReview(null))
  }, [selectedId])

  const selectedDecision = decisions.find((d) => d.id === selectedId) || null

  const handleRunReview = async (mode: FaultMode) => {
    if (!selectedId) return
    setReviewLoading(true)
    setErrorBanner('')
    try {
      const res = await api.runReview(selectedId, mode)
      setReview(res)
      await loadDecisions()
    } catch (err) {
      setErrorBanner(`复盘执行失败：${err}`)
    } finally {
      setReviewLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* 顶部导航栏 */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <Compass className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-extrabold tracking-tight text-slate-900">
                明镜复盘 <span className="font-semibold text-indigo-600">DecisionLens AI</span>
              </h1>
              <p className="text-[11px] text-slate-500">
                防后见之明 · 证据可溯源 · 扶摇行情 × iFinD MCP × DeepSeek
              </p>
            </div>
          </div>

          <nav className="flex items-center gap-1 rounded-xl bg-slate-100 p-1" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'single'}
              onClick={() => setTab('single')}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                tab === 'single' ? 'bg-white text-indigo-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              单笔深度复盘
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'group'}
              onClick={() => setTab('group')}
              className={`inline-flex items-center gap-1 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                tab === 'group' ? 'bg-white text-indigo-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Layers className="h-3.5 w-3.5" />
              多笔组合复盘
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'learning'}
              onClick={() => setTab('learning')}
              className={`inline-flex items-center gap-1 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                tab === 'learning' ? 'bg-white text-indigo-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <BookOpenCheck className="h-3.5 w-3.5" />
              清单与下次决策预检
            </button>
          </nav>

          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800"
          >
            <Plus className="h-3.5 w-3.5" />
            录入历史决策
          </button>
        </div>
      </header>

      {errorBanner && (
        <div className="mx-auto mt-3 max-w-7xl px-4">
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
            {errorBanner}
          </div>
        </div>
      )}

      <main className="mx-auto max-w-7xl px-4 py-5">
        {tab === 'single' && (
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* 左侧决策列表 */}
            <aside className="space-y-2.5 lg:col-span-3">
              <div className="flex items-center justify-between px-1">
                <span className="text-xs font-bold uppercase tracking-wide text-slate-500">
                  历史决策记录（{decisions.length}）
                </span>
              </div>
              <div className="space-y-2">
                {decisions.map((d) => {
                  const active = d.id === selectedId
                  return (
                    <div
                      key={d.id}
                      onClick={() => setSelectedId(d.id)}
                      className={`group cursor-pointer rounded-xl border p-3.5 transition ${
                        active
                          ? 'border-indigo-500 bg-white ring-2 ring-indigo-100 shadow-xs'
                          : 'border-slate-200 bg-white hover:border-slate-300'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                              d.action === 'BUY' || d.action === 'ADD'
                                ? 'bg-red-50 text-red-700'
                                : 'bg-emerald-50 text-emerald-700'
                            }`}
                          >
                            {d.action}
                          </span>
                          <span className="text-sm font-bold text-slate-900">{d.stock_name || d.thscode}</span>
                        </div>
                        {!d.is_demo && (
                          <button
                            type="button"
                            onClick={async (e) => {
                              e.stopPropagation()
                              await api.deleteDecision(d.id)
                              await loadDecisions()
                            }}
                            className="opacity-0 transition group-hover:opacity-100 text-slate-400 hover:text-red-600"
                            aria-label="删除记录"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                      <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500 tabular-nums">
                        <span className="font-mono">{d.thscode}</span>
                        <span>{d.decision_date}</span>
                      </div>
                      <p className="mt-1.5 line-clamp-2 text-xs text-slate-600">{d.thesis}</p>
                      <div className="mt-2 flex items-center justify-between border-t border-slate-100 pt-2 text-[11px]">
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600">{d.emotion_tag}</span>
                        {d.latest_process_score !== null && d.latest_process_score !== undefined ? (
                          <span className="font-semibold text-indigo-700 tabular-nums">
                            过程分 {d.latest_process_score}
                          </span>
                        ) : (
                          <span className="text-slate-400">未复盘</span>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            </aside>

            {/* 右侧复盘工作台 */}
            <section className="lg:col-span-9">
              {selectedDecision ? (
                <ReviewWorkspace
                  decision={selectedDecision}
                  review={review}
                  loading={reviewLoading}
                  faultMode={faultMode}
                  onFaultModeChange={setFaultMode}
                  onRunReview={handleRunReview}
                  onSelectEvidence={(ev) => setActiveEvidence(ev)}
                  onSaveChecklist={async (item) => {
                    await api.createChecklist(item)
                    await loadChecklists()
                  }}
                />
              ) : (
                <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
                  请先录入一笔历史投资决策。
                </div>
              )}
            </section>
          </div>
        )}

        {tab === 'group' && (
          <GroupReviewPanel decisions={decisions} onRefreshDecisions={loadDecisions} />
        )}

        {tab === 'learning' && (
          <LearningHub checklists={checklists} onRefreshChecklists={loadChecklists} />
        )}
      </main>

      <footer className="mt-8 border-t border-slate-200 bg-white py-4">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 text-[11px] text-slate-500">
          <div className="flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            <span>
              合规边界声明：本产品仅用于历史投资决策复盘与行为学习，不构成任何证券买卖建议、收益承诺或未来涨跌预测。内置样本为匿名构造数据。
            </span>
          </div>
          <span>DecisionLens AI · Powered by 扶摇API + iFinD MCP + DeepSeek</span>
        </div>
      </footer>

      <EvidenceDrawer evidence={activeEvidence} onClose={() => setActiveEvidence(null)} />
      <DecisionModal open={modalOpen} onClose={() => setModalOpen(false)} onCreated={loadDecisions} />
    </div>
  )
}
