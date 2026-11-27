import { useEffect, useRef, useState } from 'react'
import * as echarts from 'echarts'
import { Eye, EyeOff, Info } from 'lucide-react'
import type { TimelinePayload } from '../types'

interface Props {
  timeline: TimelinePayload
  onSelectEvidence: (id: string) => void
}

export function TimelineChart({ timeline, onSelectEvidence }: Props) {
  const chartRef = useRef<HTMLDivElement>(null)
  const [antiHindsightMask, setAntiHindsightMask] = useState(false)

  useEffect(() => {
    if (!chartRef.current || timeline.bars.length === 0) return
    const chart = echarts.init(chartRef.current)

    const visibleBars = antiHindsightMask
      ? timeline.bars.filter((b) => b.phase !== 'ex_post')
      : timeline.bars

    const dates = visibleBars.map((b) => b.date)
    const ohlc = visibleBars.map((b) => [b.open, b.close, b.low, b.high])
    const t0Date = timeline.quant.t0_actual_date || timeline.decision.decision_date

    const bmkMap = new Map(timeline.benchmark_bars.map((b) => [b.date, b.normalized_pct]))
    const t0Close = timeline.quant.t0_close || visibleBars[visibleBars.length - 1]?.close || 1
    // 将沪深300按 T0 基准价映射到同一价格坐标系便于直观对比相对强弱
    const bmkMappedPrice = dates.map((d) => {
      const pct = bmkMap.get(d)
      if (pct === undefined) return null
      return Number((t0Close * (1 + pct / 100)).toFixed(2))
    })

    const visibleEvents = timeline.events.filter((e) => !antiHindsightMask || e.phase === 'ex_ante')
    const markPoints: Array<Record<string, unknown>> = []

    const t0Bar = visibleBars.find((b) => b.date === t0Date)
    if (t0Bar) {
      markPoints.push({
        name: '决策日 T0',
        coord: [t0Date, t0Bar.high],
        value: `${timeline.decision.action} T0`,
        symbol: 'pin',
        symbolSize: 44,
        itemStyle: { color: '#4f46e5' },
        label: { color: '#fff', fontSize: 10, fontWeight: 700 },
      })
    }

    for (const ev of visibleEvents) {
      // 将事件对齐到最近的可视交易日
      const matched = visibleBars.find((b) => b.date >= ev.date) || visibleBars[visibleBars.length - 1]
      if (!matched) continue
      markPoints.push({
        name: ev.evidence_id,
        coord: [matched.date, matched.low * 0.985],
        value: ev.event_type === 'notice' ? '公告' : '资讯',
        symbol: 'circle',
        symbolSize: 22,
        itemStyle: { color: ev.phase === 'ex_ante' ? '#0284c7' : '#d97706' },
        label: { color: '#fff', fontSize: 9 },
        evidenceId: ev.evidence_id,
      })
    }

    const markAreas: Array<Array<Record<string, unknown>>> = []
    if (dates.length > 0 && dates.includes(t0Date)) {
      markAreas.push([
        {
          name: '事前可知窗口 (Ex-ante)',
          xAxis: dates[0],
          itemStyle: { color: 'rgba(14, 165, 233, 0.06)' },
          label: { color: '#0369a1', fontSize: 11, position: 'insideTopLeft' },
        },
        { xAxis: t0Date },
      ])
      if (!antiHindsightMask && dates[dates.length - 1] !== t0Date) {
        markAreas.push([
          {
            name: '事后变化窗口 (Ex-post · 当日不可知)',
            xAxis: t0Date,
            itemStyle: { color: 'rgba(245, 158, 11, 0.07)' },
            label: { color: '#b45309', fontSize: 11, position: 'insideTopRight' },
          },
          { xAxis: dates[dates.length - 1] },
        ])
      }
    }

    chart.setOption({
      animationDuration: 350,
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'cross' },
      },
      legend: {
        top: 6,
        left: 12,
        textStyle: { fontSize: 12, color: '#475569' },
        data: ['前复权日K', '沪深300同起点映射'],
      },
      grid: { left: 56, right: 24, top: 44, bottom: 32 },
      xAxis: {
        type: 'category',
        data: dates,
        boundaryGap: true,
        axisLine: { lineStyle: { color: '#cbd5e1' } },
        axisLabel: { color: '#64748b', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        scale: true,
        splitLine: { lineStyle: { color: '#f1f5f9' } },
        axisLabel: { color: '#64748b', fontSize: 11 },
      },
      series: [
        {
          name: '前复权日K',
          type: 'candlestick',
          data: ohlc,
          itemStyle: {
            color: '#ef4444',
            color0: '#10b981',
            borderColor: '#ef4444',
            borderColor0: '#10b981',
          },
          markLine: dates.includes(t0Date)
            ? {
                symbol: ['none', 'none'],
                silent: true,
                lineStyle: { color: '#4f46e5', width: 2, type: 'dashed' },
                label: {
                  formatter: `T0 信息截止线 (${t0Date})`,
                  color: '#4f46e5',
                  fontWeight: 700,
                  fontSize: 11,
                },
                data: [{ xAxis: t0Date }],
              }
            : undefined,
          markPoint: { data: markPoints },
          markArea: { silent: true, data: markAreas },
        },
        {
          name: '沪深300同起点映射',
          type: 'line',
          data: bmkMappedPrice,
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 1.8, color: '#64748b', type: 'dotted' },
        },
      ],
    })

    chart.on('click', (params: echarts.ECElementEvent) => {
      const payload = params.data as { evidenceId?: string } | null | undefined
      if (payload?.evidenceId) {
        onSelectEvidence(payload.evidenceId)
      }
    })

    const onResize = () => chart.resize()
    window.addEventListener('resize', onResize)
    return () => {
      window.removeEventListener('resize', onResize)
      chart.dispose()
    }
  }, [timeline, antiHindsightMask, onSelectEvidence])

  if (timeline.bars.length === 0) {
    return (
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-900">
        当前时间窗口内无可用行情 K 线（可能因数据源异常或已开启行情故障注入），已按规范留白展示。
      </div>
    )
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            行情与事件对齐时间轴 · {timeline.decision.stock_name} ({timeline.decision.thscode})
          </h3>
          <p className="mt-0.5 flex items-center gap-1 text-xs text-slate-500">
            <Info className="h-3.5 w-3.5 text-slate-400" />
            {timeline.quant.price_methodology}；虚线为沪深300同起点映射，点击圆点可查看原始事件证据
          </p>
        </div>

        <button
          type="button"
          onClick={() => setAntiHindsightMask((v) => !v)}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
            antiHindsightMask
              ? 'border-sky-600 bg-sky-600 text-white shadow-xs'
              : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
          }`}
        >
          {antiHindsightMask ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
          {antiHindsightMask ? '已开启防后见之明遮罩（点击揭示事后）' : '时光机：遮蔽事后走势（仅看事前）'}
        </button>
      </div>

      <div ref={chartRef} className="h-80 w-full" />
    </div>
  )
}
