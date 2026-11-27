# 测试说明（Test Report）

## 1. 测试范围与执行方式

所有自动化测试位于 `backend/tests/test_review_pipeline.py`，覆盖**主链路、数据缺失/过期/冲突/接口失败降级、非交易日边界、合规硬拦截与学习闭环**。

执行命令：
```bash
.\.venv\Scripts\python.exe -m pytest backend/tests/test_review_pipeline.py -v
```

---

## 2. 测试用例清单

| 类别 | 用例名称 | 覆盖场景 | 预期验收标准 |
| :--- | :--- | :--- | :--- |
| 基础健康与初始化 | `test_health_and_demo_seed` | 服务健康检查 + 预置 3 个匿名经典案例自动初始化 | `/api/health` 返回 `ok`，决策列表包含 3 个预置样本 |
| 核心主链路 | `test_main_flow_single_review_and_anti_hindsight_separation` | 真实调用扶摇日K + 沪深300基准 + iFinD 资讯公告 + DeepSeek 复盘 | 事前事件日期全部 `<= T0`，事后事件全部 `> T0`；产出证据清单、过程分、事实/推断/不确定三层结果与合规通过标记 |
| 异常降级 1 | `test_fault_injection_missing_events_degradation` | 故障注入 `missing_events`（模拟 iFinD 资讯公告超时） | `data_health.status == "degraded"`，`ifind_status == "error"`，显式列出缺失维度并输出降级提示 |
| 异常降级 2 | `test_fault_injection_stale_market_stops_normal_conclusion` | 故障注入 `stale_market`（模拟行情数据过期截断至 `T0-5`） | `fuyao_status == "stale"`，事后收益为 `None`，强制中止正常归因并输出 `证据不足·降级评估` |
| 异常降级 3 | `test_fault_injection_source_conflict` | 故障注入 `source_conflict`（模拟多源成交价偏差 +18%） | `data_health.status == "degraded"`，`conflicts` 非空并记录口径冲突说明 |
| 异常降级 4 | `test_fault_injection_llm_unavailable_fallback` | 故障注入 `llm_unavailable`（模拟 DeepSeek 不可用） | `llm_status == "error"`，自动无缝降级为确定性规则复盘报告，不报错不崩溃 |
| 合规边界 | `test_compliance_guardrail_blocks_prohibited_advice` | 注入含“建议买入、立即抄底、明天大涨、目标价2000、仓位建议80%、稳赚”的越界输出 | 正则合规拦截器全部捕获并脱敏，`compliance.sanitized == True` |
| 极端边界 & 学习闭环 | `test_non_trading_day_alignment_and_crud_and_precheck` | 国庆假期非交易日 `2024-10-05` 录入 + 清单沉淀 + 下一次决策 Pre-mortem 预检 + 不存在 ID 404 | 自动对齐至首个交易日 `2024-10-08` 并附带 `NON_TRADING_DECISION_DATE` 提示；预检正确加载启用清单；异常 ID 返回 404 |

---

## 3. 前端与交互验证项

1. **防后见之明时光机**：在单笔复盘页点击「时光机：遮蔽事后走势（仅看事前）」，K 线与事件标记严格截断至 `T0`，再次点击恢复完整对照视图。
2. **证据侧滑溯源**：点击报告中任意 `[E-...]` 蓝色标签或 K 线事件圆点，右侧抽屉完整展示数据来源、有效时点、统计口径、原文摘录与原始 JSON 字段。
3. **故障注入交互验证**：在顶部下拉框切换任意 4 种故障注入模式并点击「重新运行复盘」，页面顶部立即呈现红色显式降级预警横幅。
4. **多笔组合复盘与清单闭环**：切换至「多笔组合复盘」勾选 2 笔以上记录生成个人纪律手册；在「清单与下次决策预检」中启停规则并执行新计划体检。
