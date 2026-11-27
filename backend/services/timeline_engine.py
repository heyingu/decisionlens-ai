from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

from backend.models import (
    BenchmarkBar,
    DataHealthReport,
    DataWarning,
    DecisionRecord,
    EvidenceItem,
    FaultMode,
    KlineBar,
    QuantitativeSummary,
    TimelineEvent,
    TimelinePayload,
)
from backend.services.fuyao_client import fuyao_client, ms_to_date_str
from backend.services.ifind_client import ifind_client

BENCHMARK_CODE = "000300.SH"


def _shift_date(date_str: str, days: int) -> str:
    dt = datetime.strptime(date_str[:10], "%Y-%m-%d") + timedelta(days=days)
    return dt.strftime("%Y-%m-%d")


def _safe_pct(new_val: float | None, old_val: float | None) -> float | None:
    if new_val is None or old_val is None or old_val == 0:
        return None
    return round((new_val - old_val) / old_val * 100.0, 2)


def _direction_adjusted_return(action: str, raw_pct: float | None) -> float | None:
    if raw_pct is None:
        return None
    # 卖出/减仓后若股价下跌，表示规避了回撤（正向结果）；若大涨，表示卖飞（负向机会成本）
    if action in ("SELL", "REDUCE"):
        return round(-raw_pct, 2)
    return raw_pct


def build_timeline(
    decision: DecisionRecord,
    fault_mode: FaultMode = "none",
) -> TimelinePayload:
    """
    构建严格区分「事前可知（Ex-ante, <= T0）」与「事后变化（Ex-post, > T0）」的决策复盘时间线。
    """
    t0 = decision.decision_date[:10]
    window_start = _shift_date(t0, -40)
    if decision.exit_date:
        t_end = decision.exit_date[:10]
        # 退出后再多取 10 天便于观察卖飞/止损后表现
        fetch_end = _shift_date(t_end, 15)
    else:
        t_end = _shift_date(t0, 45)
        fetch_end = t_end

    # 限制不超过今天
    today_str = datetime.now().strftime("%Y-%m-%d")
    if fetch_end > today_str:
        fetch_end = today_str
    if t_end > today_str:
        t_end = today_str

    health = DataHealthReport(fault_mode=fault_mode)
    evidence_items: list[EvidenceItem] = []

    # 0. 用户原始决策记录作为第一条事前主观证据
    evidence_items.append(
        EvidenceItem(
            id="E-USER-1",
            phase="ex_ante",
            category="user_input",
            title=f"决策者当时记录（{decision.action} {decision.stock_name or decision.thscode}）",
            value_summary=f"日期 {t0} | 方向 {decision.action} | 仓位 {decision.position_pct}% | 情绪：{decision.emotion_tag}",
            raw_excerpt=(
                f"核心理由：{decision.thesis}"
                + (f"；预期催化：{decision.expected_catalyst}" if decision.expected_catalyst else "")
                + (f"；止损/退出计划：{decision.stop_loss_plan}" if decision.stop_loss_plan else "")
            ),
            source="用户历史决策记录",
            timestamp=t0,
            unit="% / CNY",
            methodology="决策者事前自述（需与客观市场数据交叉核验）",
            raw_fields={
                "decision_date": t0,
                "action": decision.action,
                "position_pct": decision.position_pct,
                "emotion_tag": decision.emotion_tag,
                "decision_price": decision.decision_price,
            },
        )
    )

    # 1. 拉取扶摇个股历史 K 线
    stock_res = fuyao_client.get_stock_kline(decision.thscode, window_start, fetch_end, adjust="forward")
    raw_bars: list[dict[str, Any]] = []
    fuyao_req_id = stock_res.get("request_id", "")
    fuyao_ts_ms = stock_res.get("data_timestamp")

    if not stock_res["ok"] or not stock_res.get("bars"):
        health.fuyao_status = "error"
        health.status = "degraded"
        health.missing_dimensions.append("个股历史K线行情")
        health.warnings.append(
            DataWarning(
                code="FUYAO_KLINE_UNAVAILABLE",
                severity="error",
                source="扶摇金融数据API",
                message=stock_res.get("error") or f"未查询到 {decision.thscode} 在 {window_start}~{fetch_end} 的历史日K数据",
                impact="无法计算准确的区间涨跌幅、波动率与最大回撤，复盘将降级为纯文本逻辑体检。",
            )
        )
    else:
        raw_bars = stock_res["bars"]

    # 故障注入：stale_market（模拟行情数据截断/过期，无法获取 T0 之后或近期行情）
    if fault_mode == "stale_market" and raw_bars:
        cutoff_stale = _shift_date(t0, -5)
        raw_bars = [b for b in raw_bars if b["date"] <= cutoff_stale]
        health.fuyao_status = "stale"
        health.status = "degraded"
        health.missing_dimensions.append("T0决策日及事后行情数据（数据过期）")
        health.warnings.append(
            DataWarning(
                code="MARKET_DATA_STALE",
                severity="error",
                source="扶摇金融数据API [故障注入: stale_market]",
                message=f"行情数据源最新有效日期停留在 {cutoff_stale}，落后于决策日 {t0}。",
                impact="T0 成交环境与事后走势归因已中止，禁止基于过期行情生成正常收益归因结论。",
            )
        )

    # 2. 拉取沪深300基准 K 线
    bmk_res = fuyao_client.get_index_kline(BENCHMARK_CODE, window_start, fetch_end)
    bmk_map: dict[str, float] = {}
    if bmk_res["ok"] and bmk_res.get("bars"):
        for b in bmk_res["bars"]:
            bmk_map[b["date"]] = b["close"]
    else:
        health.missing_dimensions.append("沪深300基准行情")
        health.warnings.append(
            DataWarning(
                code="BENCHMARK_UNAVAILABLE",
                severity="warning",
                source="扶摇指数历史K线API",
                message=bmk_res.get("error") or "沪深300历史数据缺失",
                impact="无法精确剥离大盘 Beta 与个股 Alpha 超额收益。",
            )
        )
        if health.status == "healthy":
            health.status = "partial_missing"

    # 3. 切分事前/事后 K 线并计算严格 Point-in-Time 指标
    bars: list[KlineBar] = []
    benchmark_bars: list[BenchmarkBar] = []
    quant = QuantitativeSummary(window_start=window_start, window_end=fetch_end)

    t0_idx: int | None = None
    for i, b in enumerate(raw_bars):
        if b["date"] >= t0:
            t0_idx = i
            break
    if t0_idx is None and raw_bars and fault_mode != "stale_market":
        t0_idx = len(raw_bars) - 1

    prev_close: float | None = None
    for i, b in enumerate(raw_bars):
        pct = _safe_pct(b["close"], prev_close) if prev_close is not None else None
        prev_close = b["close"]
        if t0_idx is not None and i == t0_idx:
            phase = "decision_day"
        elif b["date"] <= t0:
            phase = "ex_ante"
        else:
            phase = "ex_post"
        bars.append(
            KlineBar(
                date=b["date"],
                date_ms=b["date_ms"],
                open=b["open"],
                high=b["high"],
                low=b["low"],
                close=b["close"],
                volume=b["volume"],
                turnover=b["turnover"],
                pct_change=pct,
                phase=phase,
            )
        )

    if t0_idx is not None and bars:
        t0_bar = bars[t0_idx]
        quant.t0_actual_date = t0_bar.date
        quant.t0_close = t0_bar.close
        quant.decision_price_used = decision.decision_price or t0_bar.close

        if t0_bar.date != t0:
            health.warnings.append(
                DataWarning(
                    code="NON_TRADING_DECISION_DATE",
                    severity="info",
                    source="时间线对齐引擎",
                    message=f"决策日期 {t0} 为非交易日，行情对齐至其后首个交易日 {t0_bar.date}。",
                    impact="事前窗口截止于该交易日收盘，事后窗口从下一交易日起算。",
                )
            )

        # 故障注入：source_conflict（模拟用户填写的成交价或外部数据源与扶摇前复权区间严重冲突）
        if fault_mode == "source_conflict":
            fake_conflict_price = round(t0_bar.close * 1.18, 2)
            health.status = "degraded"
            health.conflicts.append(
                f"成交价口径冲突：备用源/录入价 {fake_conflict_price} CNY 超出扶摇 {t0_bar.date} 区间 [{t0_bar.low}, {t0_bar.high}] CNY（偏差 +18.0%，疑似未复权与前复权混用）。"
            )
            health.warnings.append(
                DataWarning(
                    code="PRICE_SOURCE_CONFLICT",
                    severity="error",
                    source="多源一致性校验 [故障注入: source_conflict]",
                    message=health.conflicts[-1],
                    impact="已暂停自动采信冲突价格，请在核对复权口径后再解读绝对盈亏数字。",
                )
            )
        elif decision.decision_price is not None:
            # 真实价格一致性检查（允许一定复权差异，超过 35% 提示复权口径差异）
            dev = abs(decision.decision_price - t0_bar.close) / max(t0_bar.close, 0.01)
            if dev > 0.35:
                msg = (
                    f"录入成交价 {decision.decision_price} 元与扶摇前复权收盘价 {t0_bar.close} 元偏差 {dev*100:.1f}%，"
                    "可能存在除权除息或录入误差；图表与区间收益统一采用前复权口径。"
                )
                health.conflicts.append(msg)
                health.warnings.append(
                    DataWarning(
                        code="ADJUST_PRICE_MISMATCH",
                        severity="warning",
                        source="价格口径校验",
                        message=msg,
                        impact="收益率计算以扶摇前复权收盘价为准，避免复权失真。",
                    )
                )

        # 事前窗口（最多取 T0 往前 20 个交易日）
        ante_start_idx = max(0, t0_idx - 20)
        ante_bars = bars[ante_start_idx : t0_idx + 1]
        if len(ante_bars) >= 2:
            quant.ex_ante_20d_return_pct = _safe_pct(ante_bars[-1].close, ante_bars[0].close)
            daily_rets = [x.pct_change for x in ante_bars[1:] if x.pct_change is not None]
            if len(daily_rets) >= 2:
                mean_r = sum(daily_rets) / len(daily_rets)
                var_r = sum((r - mean_r) ** 2 for r in daily_rets) / (len(daily_rets) - 1)
                quant.ex_ante_20d_volatility_pct = round(math.sqrt(var_r) * math.sqrt(252), 2)
            vols = [x.volume for x in ante_bars[:-1] if x.volume > 0]
            if vols and t0_bar.volume > 0:
                avg_vol = sum(vols) / len(vols)
                quant.ex_ante_volume_ratio = round(t0_bar.volume / avg_vol, 2)

            bmk_ante_start = bmk_map.get(ante_bars[0].date)
            bmk_t0 = bmk_map.get(t0_bar.date)
            if bmk_ante_start and bmk_t0:
                quant.ex_ante_benchmark_return_pct = _safe_pct(bmk_t0, bmk_ante_start)
                if quant.ex_ante_20d_return_pct is not None and quant.ex_ante_benchmark_return_pct is not None:
                    quant.ex_ante_alpha_pct = round(
                        quant.ex_ante_20d_return_pct - quant.ex_ante_benchmark_return_pct, 2
                    )

            evidence_items.append(
                EvidenceItem(
                    id="E-MKT-ANTE-1",
                    phase="ex_ante",
                    category="price",
                    title=f"决策前 {len(ante_bars)-1} 个交易日量价状态（截止 {t0_bar.date}）",
                    value_summary=(
                        f"T0前复权收盘 {t0_bar.close} CNY | 决策前20日涨跌 {quant.ex_ante_20d_return_pct}% | "
                        f"量比 {quant.ex_ante_volume_ratio}x | 年化波动率 {quant.ex_ante_20d_volatility_pct}%"
                    ),
                    raw_excerpt=(
                        f"起始日 {ante_bars[0].date} 收盘 {ante_bars[0].close} -> 决策日 {t0_bar.date} "
                        f"开 {t0_bar.open}/高 {t0_bar.high}/低 {t0_bar.low}/收 {t0_bar.close}，成交额 {t0_bar.turnover/1e8:.2f} 亿元。"
                    ),
                    source=f"扶摇金融数据API (/api/a-share/prices/historical, req={fuyao_req_id[:10]})",
                    timestamp=f"{ante_bars[0].date} ~ {t0_bar.date}",
                    unit="CNY / % / 倍",
                    methodology="前复权日线 (adjust=forward)，严格截断至决策日 T0",
                    raw_fields={
                        "t0_date": t0_bar.date,
                        "t0_close": t0_bar.close,
                        "ex_ante_20d_return_pct": quant.ex_ante_20d_return_pct,
                        "ex_ante_volume_ratio": quant.ex_ante_volume_ratio,
                        "ex_ante_20d_volatility_pct": quant.ex_ante_20d_volatility_pct,
                    },
                )
            )

        # 事后窗口（T0 之后至 exit_date 或可用末端）
        post_bars = [b for b in bars[t0_idx + 1 :] if b.date <= t_end]
        if not post_bars and len(bars) > t0_idx + 1:
            post_bars = bars[t0_idx + 1 :]
        if post_bars:
            quant.holding_trading_days = len(post_bars)
            end_bar = post_bars[-1]
            raw_post_ret = _safe_pct(end_bar.close, t0_bar.close)
            quant.ex_post_return_pct = _direction_adjusted_return(decision.action, raw_post_ret)

            max_high = max(b.high for b in post_bars)
            min_low = min(b.low for b in post_bars)
            if decision.action in ("SELL", "REDUCE"):
                quant.ex_post_max_favorable_pct = _safe_pct(t0_bar.close, min_low)
                quant.ex_post_max_adverse_pct = _safe_pct(t0_bar.close, max_high)
            else:
                quant.ex_post_max_favorable_pct = _safe_pct(max_high, t0_bar.close)
                quant.ex_post_max_adverse_pct = _safe_pct(min_low, t0_bar.close)

            if len(post_bars) >= 5:
                quant.t_plus_5_return_pct = _direction_adjusted_return(
                    decision.action, _safe_pct(post_bars[4].close, t0_bar.close)
                )
            if len(post_bars) >= 20:
                quant.t_plus_20_return_pct = _direction_adjusted_return(
                    decision.action, _safe_pct(post_bars[19].close, t0_bar.close)
                )

            bmk_t0 = bmk_map.get(t0_bar.date)
            bmk_end = bmk_map.get(end_bar.date)
            if bmk_t0 and bmk_end:
                quant.ex_post_benchmark_return_pct = _safe_pct(bmk_end, bmk_t0)
                if raw_post_ret is not None and quant.ex_post_benchmark_return_pct is not None:
                    raw_alpha = round(raw_post_ret - quant.ex_post_benchmark_return_pct, 2)
                    quant.ex_post_alpha_pct = _direction_adjusted_return(decision.action, raw_alpha)

            evidence_items.append(
                EvidenceItem(
                    id="E-MKT-POST-1",
                    phase="ex_post",
                    category="price",
                    title=f"决策后 {len(post_bars)} 个交易日走势验证（{post_bars[0].date} ~ {end_bar.date}）",
                    value_summary=(
                        f"个股区间涨跌 {raw_post_ret}% | 方向调整收益 {quant.ex_post_return_pct}% | "
                        f"最大有利 {quant.ex_post_max_favorable_pct}% | 最大回撤 {quant.ex_post_max_adverse_pct}%"
                    ),
                    raw_excerpt=(
                        f"T0({t0_bar.date}) 收盘 {t0_bar.close} -> 评估截止日({end_bar.date}) 收盘 {end_bar.close}；"
                        f"期间最高 {max_high}，最低 {min_low}；T+5 方向收益 {quant.t_plus_5_return_pct}%，T+20 方向收益 {quant.t_plus_20_return_pct}%。"
                    ),
                    source=f"扶摇金融数据API (/api/a-share/prices/historical, req={fuyao_req_id[:10]})",
                    timestamp=f"{post_bars[0].date} ~ {end_bar.date}",
                    unit="CNY / %",
                    methodology="前复权日线，严格属于事后信息（决策当日不可知）",
                    raw_fields={
                        "end_date": end_bar.date,
                        "end_close": end_bar.close,
                        "raw_post_return_pct": raw_post_ret,
                        "direction_adjusted_return_pct": quant.ex_post_return_pct,
                        "max_high": max_high,
                        "min_low": min_low,
                    },
                )
            )

            if quant.ex_post_benchmark_return_pct is not None:
                evidence_items.append(
                    EvidenceItem(
                        id="E-BMK-POST-1",
                        phase="ex_post",
                        category="benchmark",
                        title="事后同期沪深300基准对比（Alpha / Beta 拆解）",
                        value_summary=(
                            f"沪深300同期 {quant.ex_post_benchmark_return_pct}% | "
                            f"相对基准超额收益 {quant.ex_post_alpha_pct}%"
                        ),
                        raw_excerpt=(
                            f"沪深300 (000300.SH) 在 {t0_bar.date} 收盘 {bmk_t0} -> {end_bar.date} 收盘 {bmk_end}。"
                        ),
                        source="扶摇金融数据API (/api/a-share-index/prices/historical)",
                        timestamp=f"{t0_bar.date} ~ {end_bar.date}",
                        unit="点 / %",
                        methodology="超额收益 = 方向调整后个股收益 - 同方向沪深300基准收益",
                        raw_fields={
                            "benchmark_code": BENCHMARK_CODE,
                            "bmk_t0": bmk_t0,
                            "bmk_end": bmk_end,
                            "ex_post_benchmark_return_pct": quant.ex_post_benchmark_return_pct,
                            "ex_post_alpha_pct": quant.ex_post_alpha_pct,
                        },
                    )
                )

        # 构建基准归一化曲线（以 T0 = 0% 为基准）
        bmk_t0_val = bmk_map.get(t0_bar.date)
        if bmk_t0_val:
            for b in bars:
                bv = bmk_map.get(b.date)
                if bv is not None:
                    benchmark_bars.append(
                        BenchmarkBar(
                            date=b.date,
                            close=bv,
                            normalized_pct=round((bv - bmk_t0_val) / bmk_t0_val * 100.0, 2),
                        )
                    )

    # 4. 拉取 iFinD MCP 事前/事后新闻与公告事件
    events: list[TimelineEvent] = []
    stock_label = decision.stock_name or decision.thscode
    if fault_mode == "missing_events":
        health.ifind_status = "error"
        health.status = "degraded"
        health.missing_dimensions.append("iFinD 历史新闻与上市公司公告")
        health.warnings.append(
            DataWarning(
                code="IFIND_EVENTS_UNAVAILABLE",
                severity="error",
                source="同花顺 iFinD MCP [故障注入: missing_events]",
                message="模拟资讯与公告检索接口超时不可用，无法还原决策前后的公告与舆论催化。",
                impact="本次复盘缺少事件面证据，AI 将在不确定因素中显式标注信息盲区，不凭空编造催化事件。",
            )
        )
    else:
        ante_ev_start = _shift_date(t0, -25)
        ante_res = ifind_client.fetch_window_events(stock_label, decision.thscode, ante_ev_start, t0, size=4)

        post_ev_start = _shift_date(t0, 1)
        post_ev_end = t_end if t_end >= post_ev_start else post_ev_start
        post_res = ifind_client.fetch_window_events(stock_label, decision.thscode, post_ev_start, post_ev_end, size=4)

        if not ante_res["ok"] and not post_res["ok"]:
            health.ifind_status = "error"
            if health.status == "healthy":
                health.status = "partial_missing"
            health.missing_dimensions.append("iFinD 历史新闻与公告")
            health.warnings.append(
                DataWarning(
                    code="IFIND_MCP_FAILED",
                    severity="warning",
                    source="同花顺 iFinD MCP",
                    message="；".join(ante_res.get("partial_error", [])[:2]) or "iFinD MCP 资讯/公告调用失败",
                    impact="事件面证据缺失，复盘结论仅依据行情数据与用户自述，需注意信息完整性边界。",
                )
            )
        elif ante_res.get("partial_error") or post_res.get("partial_error"):
            health.ifind_status = "partial"
            if health.status == "healthy":
                health.status = "partial_missing"

        for idx, ev in enumerate(ante_res.get("events", [])[:5], start=1):
            ev_id = f"E-EV-ANTE-{idx}"
            events.append(
                TimelineEvent(
                    evidence_id=ev_id,
                    date=ev["date"],
                    phase="ex_ante",
                    event_type=ev["event_type"],
                    title=ev["title"],
                    summary=ev["summary"],
                    source=ev["source"],
                    raw_excerpt=ev["raw_excerpt"],
                )
            )
            evidence_items.append(
                EvidenceItem(
                    id=ev_id,
                    phase="ex_ante",
                    category=ev["event_type"],
                    title=f"[事前] {ev['title']}",
                    value_summary=f"发布日期 {ev['date']} | 类型：{'公告' if ev['event_type']=='notice' else '新闻'}",
                    raw_excerpt=ev["raw_excerpt"],
                    source=ev["source"],
                    timestamp=ev["date"],
                    methodology=f"严格过滤发布日期 <= {t0}（{ev['raw_date_field']}）",
                )
            )

        for idx, ev in enumerate(post_res.get("events", [])[:5], start=1):
            ev_id = f"E-EV-POST-{idx}"
            events.append(
                TimelineEvent(
                    evidence_id=ev_id,
                    date=ev["date"],
                    phase="ex_post",
                    event_type=ev["event_type"],
                    title=ev["title"],
                    summary=ev["summary"],
                    source=ev["source"],
                    raw_excerpt=ev["raw_excerpt"],
                )
            )
            evidence_items.append(
                EvidenceItem(
                    id=ev_id,
                    phase="ex_post",
                    category=ev["event_type"],
                    title=f"[事后] {ev['title']}",
                    value_summary=f"发布日期 {ev['date']} | 类型：{'公告' if ev['event_type']=='notice' else '新闻'}",
                    raw_excerpt=ev["raw_excerpt"],
                    source=ev["source"],
                    timestamp=ev["date"],
                    methodology=f"严格过滤发布日期 > {t0}，属于决策当日不可知的事后信息",
                )
            )

    if health.status != "healthy":
        parts = []
        if health.missing_dimensions:
            parts.append("缺失维度：" + "、".join(health.missing_dimensions))
        if health.conflicts:
            parts.append("数据冲突：" + "；".join(health.conflicts))
        health.degradation_notice = (
            "系统检测到数据源异常或故障注入，已进入显式降级模式（"
            + "；".join(parts)
            + "）。本报告严禁对缺失维度做正常化推断。"
        )

    return TimelinePayload(
        decision=decision,
        bars=bars,
        benchmark_bars=benchmark_bars,
        events=events,
        quant=quant,
        evidence_items=evidence_items,
        data_health=health,
    )
