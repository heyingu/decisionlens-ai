from __future__ import annotations

import json
import re
from typing import Any
import requests

from backend.config import settings
from backend.models import (
    AttributionFactor,
    BehavioralBiasItem,
    ChecklistRecord,
    ChecklistSuggestion,
    ComplianceAudit,
    DecisionRecord,
    FaultMode,
    GroupReviewResponse,
    LayeredItem,
    PrecheckFlag,
    PrecheckRequest,
    PrecheckResponse,
    ReviewAnalysis,
    TimelinePayload,
)

# 合规红线检测：禁止确定性涨跌预测、收益承诺或直接买卖/仓位指令
PROHIBITED_PATTERNS = [
    r"(建议|推荐|应该|可以|立即|逢低|果断)(买入|卖出|抄底|加仓|减仓|清仓|满仓|重仓|建仓)",
    r"(明天|下周|未来|后市|必然|一定|肯定|必将)(大涨|上涨|暴涨|翻倍|下跌|暴跌|见底|突破)",
    r"(稳赚|包赚|保本| guaranteed|必胜|目标价\s*\d+)",
    r"仓位(建议|控制在|提升至|降至)\s*\d+%",
]
COMPILED_PROHIBITED = [re.compile(p, re.IGNORECASE) for p in PROHIBITED_PATTERNS]


def sanitize_compliance_text(text: str) -> tuple[str, list[str]]:
    flagged: list[str] = []
    cleaned = text
    for pat in COMPILED_PROHIBITED:
        for m in pat.finditer(cleaned):
            phrase = m.group(0)
            if phrase not in flagged:
                flagged.append(phrase)
        cleaned = pat.sub("[已按合规规则脱敏：不构成买卖/涨跌预测建议]", cleaned)
    return cleaned, flagged


def audit_and_sanitize_model(obj: Any) -> tuple[Any, ComplianceAudit]:
    """递归扫描 Pydantic 模型序列化后的所有字符串，执行合规拦截与脱敏。"""
    raw_dict = obj.model_dump()
    all_flagged: list[str] = []

    def walk(node: Any) -> Any:
        if isinstance(node, str):
            cleaned, flags = sanitize_compliance_text(node)
            for f in flags:
                if f not in all_flagged:
                    all_flagged.append(f)
            return cleaned
        if isinstance(node, list):
            return [walk(x) for x in node]
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        return node

    sanitized_dict = walk(raw_dict)
    rebuilt = type(obj).model_validate(sanitized_dict)
    audit = ComplianceAudit(
        passed=True,
        sanitized=len(all_flagged) > 0,
        flagged_phrases=all_flagged,
    )
    return rebuilt, audit


def _call_deepseek_json(system_prompt: str, user_prompt: str, timeout: int = 45) -> dict[str, Any]:
    if not settings.DEEPSEEK_API_KEY:
        return {"ok": False, "error": "DEEPSEEK_API_KEY 未配置", "data": None}
    url = f"{settings.DEEPSEEK_BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 2200,
        "response_format": {"type": "json_object"},
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        resp.raise_for_status()
        body = resp.json()
        content = body["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        return {"ok": True, "data": parsed}
    except requests.Timeout:
        return {"ok": False, "error": "DeepSeek API 调用超时", "data": None}
    except Exception as exc:
        return {"ok": False, "error": f"DeepSeek API 调用异常: {exc}", "data": None}


def _build_degraded_analysis(timeline: TimelinePayload, reason: str) -> ReviewAnalysis:
    """当 LLM 不可用或核心行情严重缺失时，输出诚实、可溯源的确定性降级复盘。"""
    q = timeline.quant
    dec = timeline.decision
    is_degraded = timeline.data_health.status == "degraded"

    facts: list[LayeredItem] = [
        LayeredItem(
            statement=f"决策者于 {dec.decision_date} 对 {dec.stock_name or dec.thscode} 执行 {dec.action}（仓位 {dec.position_pct}%），当时情绪标签为「{dec.emotion_tag}」。",
            evidence_refs=["E-USER-1"],
        )
    ]
    if q.t0_close is not None:
        facts.append(
            LayeredItem(
                statement=f"决策日（{q.t0_actual_date}）前复权收盘价 {q.t0_close} CNY，决策前20日涨跌幅 {q.ex_ante_20d_return_pct}%，量比 {q.ex_ante_volume_ratio}x。",
                evidence_refs=["E-MKT-ANTE-1"],
            )
        )
    if q.ex_post_return_pct is not None:
        facts.append(
            LayeredItem(
                statement=f"决策后 {q.holding_trading_days} 个交易日方向调整收益为 {q.ex_post_return_pct}%（同期沪深300 {q.ex_post_benchmark_return_pct}%，相对超额 {q.ex_post_alpha_pct}%）。",
                evidence_refs=["E-MKT-POST-1", "E-BMK-POST-1"],
            )
        )

    uncertainties = [
        LayeredItem(
            statement=f"系统处于降级模式：{reason}。未对缺失或冲突维度做正常化推断。",
            evidence_refs=["E-USER-1"],
        )
    ]
    for w in timeline.data_health.warnings:
        uncertainties.append(
            LayeredItem(statement=f"[{w.source}] {w.message}（影响：{w.impact}）", evidence_refs=[])
        )

    # 基于规则的保守事前流程分
    score = 55
    if dec.stop_loss_plan.strip():
        score += 12
    if dec.expected_catalyst.strip():
        score += 8
    if dec.emotion_tag in ("FOMO追高", "恐慌割肉", "冲动交易", "贪婪"):
        score -= 18
    if q.ex_ante_20d_return_pct is not None and q.ex_ante_20d_return_pct > 18 and dec.action in ("BUY", "ADD"):
        score -= 12
    score = max(15, min(90, score))

    biases: list[BehavioralBiasItem] = []
    if dec.emotion_tag in ("FOMO追高", "恐慌割肉", "冲动交易"):
        biases.append(
            BehavioralBiasItem(
                bias_name="情绪驱动交易（规则初筛）",
                severity="high",
                manifestation=f"事前记录的情绪标签为「{dec.emotion_tag}」，决策易受短期波动主导。",
                countermeasure="触发极端情绪标签时，强制延迟 1 个交易日复核并完成入场清单。",
                evidence_refs=["E-USER-1"],
            )
        )
    if not dec.stop_loss_plan.strip():
        biases.append(
            BehavioralBiasItem(
                bias_name="退出机制缺位（规则初筛）",
                severity="medium",
                manifestation="事前未记录明确的止损或逻辑证伪退出条件。",
                countermeasure="所有新决策必须写明“逻辑证伪条件”与“最大容忍回撤”后再执行。",
                evidence_refs=["E-USER-1"],
            )
        )

    return ReviewAnalysis(
        headline=f"【降级复盘】{dec.stock_name or dec.thscode}（{dec.decision_date}）证据核验报告",
        quadrant="证据不足·降级评估" if is_degraded else ("好决策·好结果" if score >= 65 and (q.ex_post_return_pct or 0) >= 0 else "坏决策·坏结果"),
        ex_ante_process_score=score,
        ex_ante_score_rationale=f"当前为确定性规则降级评估（原因：{reason}），仅依据已验证的事前记录与可得量价字段打分。",
        anti_hindsight_boundary_note="严格锁定决策日 T0 为信息截止线；缺失或过期数据已显式留白，未引入任何事后假设。",
        facts=facts,
        inferences=[
            LayeredItem(
                statement="在 AI 深度归因恢复前，建议先核对左侧时间线中的事前量价位置与退出计划完整性。",
                evidence_refs=["E-USER-1"],
            )
        ],
        uncertainties=uncertainties,
        fact_attribution=[
            AttributionFactor(
                dimension="数据完整性与降级说明",
                contribution_direction="uncertain",
                explanation=reason,
                evidence_refs=[],
            )
        ],
        behavioral_biases=biases,
        next_decision_context="下次决策前请确保行情与事件数据源完整，并提前写明证伪退出条件。",
        checklist_suggestions=[
            ChecklistSuggestion(
                title="事前退出与证伪条件核验",
                trigger_condition="任何单笔仓位 >= 10% 的建仓或加仓前",
                action_rule="明确写出“什么客观事件发生说明原逻辑失效”，避免事后陷入被动。",
                category="仓位与风控",
                evidence_refs=["E-USER-1"],
            )
        ],
    )


def generate_review_analysis(
    timeline: TimelinePayload,
    fault_mode: FaultMode = "none",
) -> tuple[ReviewAnalysis, ComplianceAudit]:
    """调用 DeepSeek 生成严格区分事前/事后、带证据 ID 溯源的复盘分析，并过合规拦截器。"""
    if fault_mode == "llm_unavailable":
        timeline.data_health.llm_status = "error"
        timeline.data_health.status = "degraded"
        timeline.data_health.missing_dimensions.append("AI 深度行为归因引擎")
        timeline.data_health.degradation_notice = (
            "已触发故障注入 [llm_unavailable]：DeepSeek AI 服务不可用，系统已自动切换为确定性量化与规则降级复盘模式。"
        )
        degraded = _build_degraded_analysis(timeline, "DeepSeek AI 服务不可用（故障注入）")
        return audit_and_sanitize_model(degraded)

    if fault_mode == "stale_market" and not timeline.quant.t0_actual_date:
        degraded = _build_degraded_analysis(
            timeline, "行情数据严重过期（缺少 T0 决策日及事后行情），按规范中止正常归因生成"
        )
        return audit_and_sanitize_model(degraded)

    evidence_brief = [
        {
            "id": ev.id,
            "phase": ev.phase,
            "category": ev.category,
            "title": ev.title,
            "value_summary": ev.value_summary,
            "raw_excerpt": ev.raw_excerpt[:300],
            "source": ev.source,
            "timestamp": ev.timestamp,
        }
        for ev in timeline.evidence_items
    ]

    system_prompt = """你是一位严谨、客观的机构级投资决策复盘教练（DecisionLens AI）。
你的唯一任务是帮助投资者复盘历史决策过程、避免后见之明偏差、识别行为偏差并沉淀可复用规则。

【绝对红线（必须100%遵守）】
1. 严禁输出任何对未来股价的涨跌预测、目标价、收益承诺、或直接买卖/加减仓/仓位建议！
2. 严格区分「事前可知信息 (phase=ex_ante)」与「事后信息 (phase=ex_post)」。评价决策过程质量（ex_ante_process_score）时，只能使用 phase=ex_ante 的信息，绝不能因为事后涨跌就倒推当时决策对错！
3. 明确区分三类陈述：facts（客观事实）、inferences（基于事实的合理推断）、uncertainties（无法证伪的不确定因素或信息盲区）。
4. 每一条事实、推断、归因、偏差、清单建议都必须在 evidence_refs 中引用真实存在的证据 ID（如 ["E-USER-1", "E-MKT-ANTE-1"]）。严禁编造不存在的数据或事件。
5. 如果 data_health.status 不是 "healthy"，必须在 headline、uncertainties 和 anti_hindsight_boundary_note 中显式说明数据缺失/冲突边界，绝不能假装数据完整！

请严格输出合法 JSON 对象，字段如下：
{
  "headline": "一句话核心复盘标题（<=35字）",
  "quadrant": "好决策·好结果 | 好决策·坏结果 | 坏决策·好结果 | 坏决策·坏结果 | 证据不足·降级评估",
  "ex_ante_process_score": 0到100的整数（仅基于事前决策质量打分，与事后盈亏独立）,
  "ex_ante_score_rationale": "仅基于事前信息给出的评分依据（2-3句话）",
  "anti_hindsight_boundary_note": "明确说明哪些是T0当天已知、哪些是事后才揭晓的变量，防止后见之明",
  "facts": [{"statement": "...", "evidence_refs": ["E-..."]}],
  "inferences": [{"statement": "...", "evidence_refs": ["E-..."]}],
  "uncertainties": [{"statement": "...", "evidence_refs": ["E-..."]}],
  "fact_attribution": [
    {"dimension": "大盘Beta影响 / 个股Alpha / 入场时点与量价位置 / 事后事件催化", "contribution_direction": "positive|negative|neutral|uncertain", "explanation": "...", "evidence_refs": ["E-..."]}
  ],
  "behavioral_biases": [
    {"bias_name": "如 FOMO追高 / 处置效应 / 锚定偏差 / 确认偏误 / 退出纪律缺失", "severity": "high|medium|low", "manifestation": "...", "countermeasure": "...", "evidence_refs": ["E-..."]}
  ],
  "next_decision_context": "一段精炼的可复用上下文摘要（供下一次拟做交易时自动注入提醒）",
  "checklist_suggestions": [
    {"title": "简短规则名", "trigger_condition": "何时触发检查", "action_rule": "具体可执行核验动作", "category": "入场前检查|仓位与风控|情绪管理|事件与信息核验", "evidence_refs": ["E-..."]}
  ]
}"""

    user_prompt = json.dumps(
        {
            "decision": timeline.decision.model_dump(),
            "quant_summary": timeline.quant.model_dump(),
            "data_health": timeline.data_health.model_dump(),
            "evidence_items": evidence_brief,
        },
        ensure_ascii=False,
    )

    res = _call_deepseek_json(system_prompt, user_prompt)
    if not res["ok"] or not res["data"]:
        timeline.data_health.llm_status = "error"
        if timeline.data_health.status == "healthy":
            timeline.data_health.status = "degraded"
        timeline.data_health.degradation_notice = (
            f"DeepSeek AI 调用失败（{res.get('error')}），已降级为确定性规则复盘。"
        )
        degraded = _build_degraded_analysis(timeline, res.get("error") or "LLM 服务不可用")
        return audit_and_sanitize_model(degraded)

    try:
        analysis = ReviewAnalysis.model_validate(res["data"])
    except Exception as exc:
        degraded = _build_degraded_analysis(timeline, f"AI 结构化输出校验失败: {exc}")
        return audit_and_sanitize_model(degraded)

    # 若处于严重数据冲突/过期状态，强制保留降级提示
    if timeline.data_health.status == "degraded" and timeline.data_health.conflicts:
        analysis.uncertainties.insert(
            0,
            LayeredItem(
                statement=f"【数据冲突预警】{'；'.join(timeline.data_health.conflicts)}",
                evidence_refs=[],
            ),
        )

    return audit_and_sanitize_model(analysis)


def run_next_decision_precheck(
    req: PrecheckRequest,
    checklists: list[ChecklistRecord],
    recent_contexts: list[dict[str, Any]],
) -> PrecheckResponse:
    """将历史上沉淀的 Checklist 与复盘教训注入下一次决策前预检（魔鬼代言人模式）。"""
    active_lists = [c for c in checklists if c.is_active]
    system_prompt = """你是一位投资决策“事前预检（Pre-mortem）”助手。
你的任务是将投资者过去复盘沉淀的检查清单与历史教训，对照其即将做出的新决策计划，提出客观的风险盲区与反方拷问。

【绝对红线】
1. 严禁给出买入/卖出/持有/加减仓建议，严禁预测标的未来涨跌！
2. 仅围绕“是否触发了历史重复犯错模式”和“事前论证是否存在逻辑漏洞”输出检查结果。

请严格输出合法 JSON：
{
  "summary": "一句话预检总览（非买卖建议）",
  "historical_pattern_warnings": ["结合历史教训识别出的潜在重复模式..."],
  "checklist_evaluations": [
    {"checklist_title": "清单名", "status": "pass|warning|high_risk", "explanation": "对照当前计划的核验结果"}
  ],
  "devil_advocate_questions": ["如果3个月后这笔决策失败了，最可能的原因是什么？..."],
  "uncertainties": ["当前计划中尚未验证的关键未知变量..."]
}"""

    user_prompt = json.dumps(
        {
            "planned_decision": req.model_dump(),
            "active_checklists": [c.model_dump() for c in active_lists],
            "recent_review_lessons": recent_contexts[:5],
        },
        ensure_ascii=False,
    )

    res = _call_deepseek_json(system_prompt, user_prompt, timeout=35)
    if res["ok"] and res["data"]:
        try:
            raw = res["data"]
            resp = PrecheckResponse(
                summary=str(raw.get("summary") or "已完成基于个人历史清单的事前体检。"),
                historical_pattern_warnings=list(raw.get("historical_pattern_warnings") or []),
                checklist_evaluations=[
                    PrecheckFlag.model_validate(x) for x in (raw.get("checklist_evaluations") or [])
                ],
                devil_advocate_questions=list(raw.get("devil_advocate_questions") or []),
                uncertainties=list(raw.get("uncertainties") or []),
                applied_checklist_count=len(active_lists),
                compliance=ComplianceAudit(),
            )
            rebuilt, audit = audit_and_sanitize_model(resp)
            rebuilt.compliance = audit
            return rebuilt
        except Exception:
            pass

    # 降级预检
    evals = [
        PrecheckFlag(
            checklist_title=c.title,
            status="warning",
            explanation=f"请人工核对：{c.action_rule}（触发条件：{c.trigger_condition}）",
        )
        for c in active_lists[:5]
    ]
    fallback = PrecheckResponse(
        summary="AI 预检服务暂时不可用，已切换为本地检查清单逐条核对模式。",
        historical_pattern_warnings=["请重点核查情绪状态与退出条件是否明确写入计划。"],
        checklist_evaluations=evals,
        devil_advocate_questions=[
            "若该标的在未来 10 个交易日反向波动 10%，你的原假设是否依然成立？",
            "本次计划是源于独立基本面证据，还是受到近期短期价格波动影响？",
        ],
        uncertainties=["当前未接入 AI 语义比对，需人工核对全部历史清单条目。"],
        applied_checklist_count=len(active_lists),
        compliance=ComplianceAudit(),
    )
    return fallback


def run_group_review(
    decisions: list[DecisionRecord],
    reviews: list[dict[str, Any]],
) -> GroupReviewResponse:
    """对一组历史决策进行横向组合复盘，提炼共性行为偏差与个人投资原则手册。"""
    scores: list[int] = []
    wins = 0
    evaluated_outcomes = 0
    quadrants: dict[str, int] = {}
    bias_counter: dict[str, dict[str, Any]] = {}
    briefs: list[dict[str, Any]] = []

    for rev in reviews:
        ana = rev.get("analysis") or {}
        tl = rev.get("timeline") or {}
        q = tl.get("quant") or {}
        dec = tl.get("decision") or {}

        sc = ana.get("ex_ante_process_score")
        if isinstance(sc, (int, float)):
            scores.append(int(sc))
        ret = q.get("ex_post_return_pct")
        if isinstance(ret, (int, float)):
            evaluated_outcomes += 1
            if ret >= 0:
                wins += 1
        quad = ana.get("quadrant") or "证据不足·降级评估"
        quadrants[quad] = quadrants.get(quad, 0) + 1

        for b in ana.get("behavioral_biases") or []:
            name = str(b.get("bias_name") or "未分类偏差")
            if name not in bias_counter:
                bias_counter[name] = {"bias_name": name, "count": 0, "stocks": []}
            bias_counter[name]["count"] += 1
            st = dec.get("stock_name") or dec.get("thscode") or ""
            if st and st not in bias_counter[name]["stocks"]:
                bias_counter[name]["stocks"].append(st)

        briefs.append(
            {
                "stock": dec.get("stock_name") or dec.get("thscode"),
                "date": dec.get("decision_date"),
                "action": dec.get("action"),
                "emotion": dec.get("emotion_tag"),
                "process_score": sc,
                "ex_post_return_pct": ret,
                "quadrant": quad,
                "next_decision_context": ana.get("next_decision_context", ""),
            }
        )

    avg_score = round(sum(scores) / len(scores), 1) if scores else 0.0
    win_rate = round(wins / evaluated_outcomes * 100.0, 1) if evaluated_outcomes else 0.0
    top_biases = sorted(bias_counter.values(), key=lambda x: x["count"], reverse=True)[:6]

    system_prompt = """你是一位资深的投资行为分析师。请根据用户的一组历史决策复盘汇总数据，提炼跨交易的共性模式与个人投资纪律手册。
严禁输出任何对未来市场的涨跌预测或买卖建议。
严格输出 JSON：
{
  "meta_summary": "2-3句话总结这组决策的过程质量与结果分布特征",
  "recurring_patterns": ["共性规律1...", "共性规律2...", "共性规律3..."],
  "principles_playbook": ["可长期复用的个人投资纪律1...", "原则2...", "原则3...", "原则4..."]
}"""
    res = _call_deepseek_json(
        system_prompt,
        json.dumps(
            {
                "count": len(reviews),
                "avg_process_score": avg_score,
                "win_rate_pct": win_rate,
                "quadrants": quadrants,
                "top_biases": top_biases,
                "decisions": briefs,
            },
            ensure_ascii=False,
        ),
        timeout=35,
    )

    if res["ok"] and res["data"]:
        meta_summary = str(res["data"].get("meta_summary") or "")
        recurring = list(res["data"].get("recurring_patterns") or [])
        playbook = list(res["data"].get("principles_playbook") or [])
    else:
        meta_summary = (
            f"共汇总 {len(reviews)} 笔历史决策，平均事前流程分 {avg_score} 分，方向调整胜率 {win_rate}%。"
        )
        recurring = [f"高频偏差：{b['bias_name']}（出现 {b['count']} 次）" for b in top_biases[:3]] or [
            "样本中存在过程分与事后结果背离的情况，需坚持过程与结果分开评价。"
        ]
        playbook = [
            "建立交易前强制冷静期：出现追高或恐慌情绪时延后 1 个交易日再评估。",
            "每笔交易入场前必须书面记录逻辑证伪条件，不以成本价作为锚点。",
            "定期对比个股收益与沪深300基准，避免将大盘 Beta 误认为个人选股 Alpha。",
        ]

    resp = GroupReviewResponse(
        decision_count=len(reviews),
        avg_process_score=avg_score,
        win_rate_pct=win_rate,
        quadrant_distribution=quadrants,
        top_biases=top_biases,
        meta_summary=meta_summary,
        recurring_patterns=recurring,
        principles_playbook=playbook,
        compliance=ComplianceAudit(),
    )
    rebuilt, audit = audit_and_sanitize_model(resp)
    rebuilt.compliance = audit
    return rebuilt
