from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import settings
from backend.models import (
    ChecklistCreate,
    ChecklistRecord,
    DecisionCreate,
    DecisionRecord,
    FaultMode,
    GroupReviewRequest,
    GroupReviewResponse,
    PrecheckRequest,
    PrecheckResponse,
    ReviewResponse,
)
from backend.services.ai_reviewer import (
    generate_review_analysis,
    run_group_review,
    run_next_decision_precheck,
)
from backend.services.fuyao_client import fuyao_client
from backend.services.timeline_engine import build_timeline
from backend.storage import storage

app = FastAPI(
    title="DecisionLens AI · 明镜投资决策复盘与学习系统",
    description="基于同花顺扶摇 API、iFinD MCP 与 DeepSeek 的防后见之明投资决策复盘产品",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "fuyao_configured": bool(settings.FUYAO_API_KEY),
        "ifind_configured": bool(settings.IFIND_MCP_TOKEN),
        "deepseek_configured": bool(settings.DEEPSEEK_API_KEY),
    }


@app.get("/api/tickers/search")
def search_tickers(q: str = Query(..., min_length=1)) -> dict[str, Any]:
    res = fuyao_client.search_tickers(q.strip(), limit=10)
    if not res["ok"]:
        return {"ok": False, "error": res.get("error"), "items": []}
    return {"ok": True, "items": res.get("items", [])}


@app.get("/api/decisions", response_model=list[DecisionRecord])
def list_decisions() -> list[DecisionRecord]:
    return storage.list_decisions()


@app.post("/api/decisions", response_model=DecisionRecord)
def create_decision(payload: DecisionCreate) -> DecisionRecord:
    thscode = payload.thscode.strip().upper()
    stock_name = payload.stock_name.strip()
    if not stock_name:
        search_res = fuyao_client.search_tickers(thscode, limit=3)
        if search_res.get("ok") and search_res.get("items"):
            first = search_res["items"][0]
            stock_name = first.get("name") or thscode
            if "." not in thscode and first.get("thscode"):
                thscode = first["thscode"]
        else:
            stock_name = thscode
    updated = payload.model_copy(update={"thscode": thscode, "stock_name": stock_name})
    return storage.create_decision(updated)


@app.post("/api/decisions/import-csv")
async def import_decisions_csv(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    created: list[DecisionRecord] = []
    errors: list[str] = []
    for idx, row in enumerate(reader, start=2):
        try:
            thscode = (row.get("thscode") or row.get("代码") or "").strip().upper()
            if not thscode:
                continue
            action = (row.get("action") or row.get("方向") or "BUY").strip().upper()
            if action not in ("BUY", "SELL", "ADD", "REDUCE"):
                action = "BUY"
            decision_date = (row.get("decision_date") or row.get("决策日期") or "").strip()
            thesis = (row.get("thesis") or row.get("当时理由") or "历史导入交易记录").strip()
            if len(thesis) < 5:
                thesis = thesis + "（CSV导入）"
            rec = create_decision(
                DecisionCreate(
                    thscode=thscode,
                    stock_name=(row.get("stock_name") or row.get("名称") or "").strip(),
                    action=action,  # type: ignore
                    decision_date=decision_date,
                    exit_date=(row.get("exit_date") or row.get("退出日期") or "").strip() or None,
                    decision_price=float(row["decision_price"]) if row.get("decision_price") else None,
                    position_pct=float(row.get("position_pct") or row.get("仓位") or 20.0),
                    thesis=thesis,
                    expected_catalyst=(row.get("expected_catalyst") or row.get("预期催化") or "").strip(),
                    stop_loss_plan=(row.get("stop_loss_plan") or row.get("止损计划") or "").strip(),
                    emotion_tag=(row.get("emotion_tag") or row.get("情绪") or "理性分析").strip(),
                )
            )
            created.append(rec)
        except Exception as exc:
            errors.append(f"第 {idx} 行导入失败: {exc}")
    return {"imported_count": len(created), "errors": errors, "items": created}


@app.delete("/api/decisions/{decision_id}")
def delete_decision(decision_id: str) -> dict[str, Any]:
    ok = storage.delete_decision(decision_id)
    if not ok:
        raise HTTPException(status_code=404, detail="决策记录不存在")
    return {"deleted": True}


@app.post("/api/decisions/{decision_id}/review", response_model=ReviewResponse)
def execute_review(
    decision_id: str,
    fault_mode: FaultMode = Query("none", description="故障注入模式，用于测试异常降级"),
) -> ReviewResponse:
    decision = storage.get_decision(decision_id)
    if not decision:
        raise HTTPException(status_code=404, detail="决策记录不存在")

    timeline = build_timeline(decision, fault_mode=fault_mode)
    analysis, compliance = generate_review_analysis(timeline, fault_mode=fault_mode)

    response_obj = ReviewResponse(
        review_id="pending",
        decision_id=decision_id,
        created_at="",
        timeline=timeline,
        analysis=analysis,
        compliance=compliance,
    )
    payload_dict = response_obj.model_dump()
    rev_id = storage.save_review(
        decision_id=decision_id,
        fault_mode=fault_mode,
        process_score=analysis.ex_ante_process_score,
        outcome_return_pct=timeline.quant.ex_post_return_pct,
        payload_dict=payload_dict,
    )
    return ReviewResponse.model_validate(payload_dict)


@app.get("/api/decisions/{decision_id}/review/latest", response_model=ReviewResponse | None)
def get_latest_review(decision_id: str) -> ReviewResponse | None:
    data = storage.get_latest_review(decision_id)
    if not data:
        return None
    return ReviewResponse.model_validate(data)


@app.post("/api/reviews/group", response_model=GroupReviewResponse)
def execute_group_review(req: GroupReviewRequest) -> GroupReviewResponse:
    decisions: list[DecisionRecord] = []
    reviews: list[dict[str, Any]] = []
    for did in req.decision_ids:
        dec = storage.get_decision(did)
        if not dec:
            continue
        decisions.append(dec)
        latest = storage.get_latest_review(did)
        if not latest:
            # 若尚未复盘，自动先执行一次标准复盘
            rev = execute_review(did, fault_mode="none")
            latest = rev.model_dump()
        reviews.append(latest)

    if len(reviews) < 2:
        raise HTTPException(status_code=400, detail="至少需要 2 笔有效决策记录进行组合复盘")
    return run_group_review(decisions, reviews)


@app.get("/api/checklists", response_model=list[ChecklistRecord])
def list_checklists() -> list[ChecklistRecord]:
    return storage.list_checklists()


@app.post("/api/checklists", response_model=ChecklistRecord)
def create_checklist(payload: ChecklistCreate) -> ChecklistRecord:
    return storage.create_checklist(payload)


@app.patch("/api/checklists/{checklist_id}/toggle", response_model=ChecklistRecord)
def toggle_checklist(checklist_id: str) -> ChecklistRecord:
    item = storage.toggle_checklist(checklist_id)
    if not item:
        raise HTTPException(status_code=404, detail="清单条目不存在")
    return item


@app.delete("/api/checklists/{checklist_id}")
def delete_checklist(checklist_id: str) -> dict[str, Any]:
    ok = storage.delete_checklist(checklist_id)
    if not ok:
        raise HTTPException(status_code=404, detail="清单条目不存在")
    return {"deleted": True}


@app.post("/api/precheck", response_model=PrecheckResponse)
def execute_precheck(req: PrecheckRequest) -> PrecheckResponse:
    checklists = storage.list_checklists()
    recent = storage.list_recent_review_contexts(limit=6)
    return run_next_decision_precheck(req, checklists, recent)


# 生产模式静态托管前端构建产物
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        target = FRONTEND_DIST / full_path
        if target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
