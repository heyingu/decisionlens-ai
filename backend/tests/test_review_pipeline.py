from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app
from backend.models import LayeredItem, ReviewAnalysis
from backend.services.ai_reviewer import audit_and_sanitize_model, sanitize_compliance_text

client = TestClient(app)


def test_health_and_demo_seed():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"

    decs = client.get("/api/decisions").json()
    assert len(decs) >= 3
    ids = {d["id"] for d in decs}
    assert "demo-600519-fomo" in ids
    assert "demo-300750-early-sell" in ids


def test_main_flow_single_review_and_anti_hindsight_separation():
    """主链路测试：真实拉取扶摇+iFinD+DeepSeek，校验事前/事后隔离与证据溯源。"""
    r = client.post("/api/decisions/demo-600519-fomo/review?fault_mode=none")
    assert r.status_code == 200
    data = r.json()

    tl = data["timeline"]
    ana = data["analysis"]
    t0 = tl["decision"]["decision_date"]

    assert len(tl["bars"]) > 10
    assert tl["quant"]["t0_actual_date"] >= t0
    assert tl["quant"]["ex_ante_20d_return_pct"] is not None
    assert tl["quant"]["ex_post_return_pct"] is not None
    assert tl["quant"]["ex_post_benchmark_return_pct"] is not None

    # 严格防后见之明校验：事前事件发布日期 <= T0，事后事件发布日期 > T0
    for ev in tl["events"]:
        if ev["phase"] == "ex_ante":
            assert ev["date"] <= t0
        elif ev["phase"] == "ex_post":
            assert ev["date"] > t0

    # 证据溯源与三层分层校验
    assert len(tl["evidence_items"]) >= 3
    assert 0 <= ana["ex_ante_process_score"] <= 100
    assert len(ana["facts"]) >= 1
    assert len(ana["uncertainties"]) >= 1
    assert data["compliance"]["passed"] is True


def test_fault_injection_missing_events_degradation():
    """异常降级测试 1：iFinD 资讯/公告源超时不可用时，必须显式降级。"""
    r = client.post("/api/decisions/demo-600519-fomo/review?fault_mode=missing_events")
    assert r.status_code == 200
    dh = r.json()["timeline"]["data_health"]
    assert dh["status"] == "degraded"
    assert dh["ifind_status"] == "error"
    assert any("新闻" in x or "公告" in x for x in dh["missing_dimensions"])
    assert dh["degradation_notice"] != ""


def test_fault_injection_stale_market_stops_normal_conclusion():
    """异常降级测试 2：行情数据过期截断时，严禁静默输出正常收益归因。"""
    r = client.post("/api/decisions/demo-600519-fomo/review?fault_mode=stale_market")
    assert r.status_code == 200
    data = r.json()
    dh = data["timeline"]["data_health"]
    assert dh["status"] == "degraded"
    assert dh["fuyao_status"] == "stale"
    assert data["timeline"]["quant"]["ex_post_return_pct"] is None
    assert data["analysis"]["quadrant"] == "证据不足·降级评估"


def test_fault_injection_source_conflict():
    """异常降级测试 3：多源价格口径冲突时显式记录冲突并降级。"""
    r = client.post("/api/decisions/demo-600519-fomo/review?fault_mode=source_conflict")
    assert r.status_code == 200
    dh = r.json()["timeline"]["data_health"]
    assert dh["status"] == "degraded"
    assert len(dh["conflicts"]) >= 1


def test_fault_injection_llm_unavailable_fallback():
    """异常降级测试 4：DeepSeek 不可用时，降级为确定性规则复盘。"""
    r = client.post("/api/decisions/demo-600519-fomo/review?fault_mode=llm_unavailable")
    assert r.status_code == 200
    data = r.json()
    assert data["timeline"]["data_health"]["llm_status"] == "error"
    assert data["timeline"]["data_health"]["status"] == "degraded"
    assert "降级复盘" in data["analysis"]["headline"]


def test_compliance_guardrail_blocks_prohibited_advice():
    """合规边界测试：拦截确定性涨跌预测、目标价与直接买卖/仓位指令。"""
    dirty = "基于该形态，建议买入并立即抄底，预计明天大涨，目标价2000，仓位建议80%，稳赚不赔。"
    cleaned, flags = sanitize_compliance_text(dirty)
    assert len(flags) >= 4
    assert "建议买入" not in cleaned
    assert "立即抄底" not in cleaned
    assert "明天大涨" not in cleaned
    assert "目标价2000" not in cleaned
    assert "稳赚" not in cleaned

    sample = ReviewAnalysis(
        headline="复盘测试：建议买入该股票",
        quadrant="坏决策·坏结果",
        ex_ante_process_score=40,
        ex_ante_score_rationale="测试",
        anti_hindsight_boundary_note="测试",
        facts=[LayeredItem(statement="客观事实", evidence_refs=["E-USER-1"])],
        inferences=[LayeredItem(statement="后市必然上涨", evidence_refs=[])],
        uncertainties=[LayeredItem(statement="存在宏观不确定性", evidence_refs=[])],
    )
    sanitized, audit = audit_and_sanitize_model(sample)
    assert audit.passed is True
    assert audit.sanitized is True
    assert "建议买入" not in sanitized.headline
    assert "必然上涨" not in sanitized.inferences[0].statement


def test_non_trading_day_alignment_and_crud_and_precheck():
    """边界与学习闭环测试：非交易日对齐、决策增删、清单沉淀与下一次决策预检。"""
    # 2024-10-05 为国庆假期非交易日，应自动对齐到 2024-10-08
    create_r = client.post(
        "/api/decisions",
        json={
            "thscode": "600519.SH",
            "stock_name": "贵州茅台",
            "action": "BUY",
            "decision_date": "2024-10-05",
            "exit_date": "2024-10-25",
            "position_pct": 15,
            "thesis": "节日期间研究财报后计划节后开盘建仓，测试非交易日自动对齐。",
            "emotion_tag": "理性分析",
            "expected_catalyst": "三季报披露",
            "stop_loss_plan": "跌破节前缺口复核",
            "notes": "pytest",
        },
    )
    assert create_r.status_code == 200
    dec_id = create_r.json()["id"]

    rev_r = client.post(f"/api/decisions/{dec_id}/review?fault_mode=llm_unavailable")
    assert rev_r.status_code == 200
    tl = rev_r.json()["timeline"]
    assert tl["quant"]["t0_actual_date"] == "2024-10-08"
    assert any(w["code"] == "NON_TRADING_DECISION_DATE" for w in tl["data_health"]["warnings"])

    # 清单沉淀 + Precheck
    chk_r = client.post(
        "/api/checklists",
        json={
            "title": "测试纪律规则",
            "trigger_condition": "任何追高买入前",
            "action_rule": "强制核对20日涨幅与止损位",
            "category": "情绪管理",
        },
    )
    assert chk_r.status_code == 200
    chk_id = chk_r.json()["id"]

    pre_r = client.post(
        "/api/precheck",
        json={
            "thscode": "300033.SZ",
            "stock_name": "同花顺",
            "planned_action": "BUY",
            "planned_thesis": "看到大涨怕踏空，想直接买入30%仓位，还没设止损。",
            "emotion_tag": "FOMO追高",
            "position_pct": 30,
        },
    )
    assert pre_r.status_code == 200
    pre_data = pre_r.json()
    assert pre_data["applied_checklist_count"] >= 1
    assert pre_data["compliance"]["passed"] is True

    # 清理测试数据
    assert client.delete(f"/api/checklists/{chk_id}").status_code == 200
    assert client.delete(f"/api/decisions/{dec_id}").status_code == 200
    assert client.post("/api/decisions/non-existent-id/review").status_code == 404
