# 明镜复盘 · DecisionLens AI

> **在线体验地址（公网 Web URL）**：https://decisionlens-ai-six.vercel.app/  
> **GitHub 源码仓库**：https://github.com/heyingu/decisionlens-ai  
> **面向 A 股个人与专业投资者的「防后见之明」投资决策复盘与学习工作台**  
> 同花顺 AI 产品笔试（题目 11：投资决策复盘与学习）完整可运行 Web 产品

---

## 1. 产品定位与目标用户

- **目标用户**：希望摆脱“只记得盈亏、记不清当时逻辑与情绪”困境的 A 股个人投资者与投研人员。
- **核心痛点**：传统交易日志只记录买卖价格和盈亏结果，导致投资者极易陷入**后见之明偏差（Hindsight Bias）**——用事后涨跌倒推事前决策对错，把大盘 Beta 当成选股 Alpha，或在情绪波动中反复踩同一个坑。
- **产品解法**：将用户的历史交易记录、当时理由/情绪，与**同花顺扶摇金融数据 API**（前复权日K、沪深300基准）及 **iFinD MCP**（历史新闻、上市公司公告）严格对齐到以决策日 `T0` 为分界的时间轴上，构建**「事实还原 → 防后见之明归因 → 行为偏差诊断 → 检查清单沉淀 → 下一次决策前预检」**的完整学习闭环。

---

## 2. 核心设计亮点

1. **严格防后见之明（Point-in-Time / As-of `T0` 隔离）**：
   - 时间线引擎以决策日 `T0` 作为硬截止线，将行情量价与新闻公告严格切分为**事前可知窗口（Ex-ante, `<= T0`）**与**事后验证窗口（Ex-post, `> T0`）**。
   - K 线图提供**「时光机遮罩」**按钮，可一键隐藏事后走势，让用户沉浸式回到决策当天审视信息环境。
   - AI 的**事前决策过程分（0–100）**严格限定仅依据事前信息打分，与事后盈亏独立，形成**过程-结果四象限**（好决策·好结果 / 好决策·坏结果 / 坏决策·好结果 / 坏决策·坏结果）。
2. **证据可溯源 + 认知三层分离**：
   - 所有市场数据与事件均生成唯一证据编号（如 `E-USER-1`、`E-MKT-ANTE-1`、`E-BMK-POST-1`、`E-EV-ANTE-1`），并保留**来源、有效时点、单位、统计口径与原文/原始字段**。
   - 复盘报告强制分离**客观事实（Facts）**、**逻辑推断（Inferences）**与**不确定因素与盲区（Uncertainties）**；点击任意证据编号即可侧滑展开原文与原始 JSON 字段。
3. **显式降级与一键故障注入**：
   - 内置 4 种故障测试模式（资讯/公告超时、行情数据过期、多源价格口径冲突、AI 服务不可用）。
   - 数据异常时**严禁静默输出“正常”结论**，系统自动输出显式降级预警横幅、缺失维度列表，并切换为诚实的确定性规则降级报告。
4. **可复用学习闭环（Checklist + Pre-mortem 预检 + 多笔组合复盘）**：
   - 单笔复盘结论可一键沉淀至个人**检查清单库**。
   - **下一次决策前预检**自动将已启用的个人清单与历史复盘教训注入 AI 上下文，以“魔鬼代言人（Pre-mortem）”视角提示潜在重复犯错模式。
   - **多笔组合复盘**支持跨交易统计平均过程分、四象限分布与高频行为偏差，生成个人投资纪律手册。

---

## 3. AI 的角色与合规边界

- **AI 模型**：DeepSeek (`deepseek-chat`)，负责证据约束下的结构化行为归因、偏差诊断、跨笔规律总结与事前反方拷问。
- **确定性边界**：所有收益率、波动率、量比、最大有利/不利波动（MFE/MAE）、沪深300相对超额收益（Alpha）以及事前/事后时间过滤均由 **Python 确定性代码计算**，不交由 LLM 估算。
- **合规硬拦截器**：后端内置合规审查模块（`backend/services/ai_reviewer.py`），在系统提示词约束之外，对模型输出执行正则扫描与脱敏拦截，严禁输出确定性涨跌预测、目标价、收益承诺或直接买卖/仓位建议。

---

## 4. 数据来源与统计口径

| 数据维度 | 来源 | 接口 / 工具 | 统计口径与说明 |
| :--- | :--- | :--- | :--- |
| A 股标的检索与代码消歧 | 同花顺扶摇 API | `GET /api/meta/tickers/search` | 实时解析简称/代码为标准 `thscode` |
| 个股历史日 K 线 | 同花顺扶摇 API | `GET /api/a-share/prices/historical` | 币种 CNY，默认前复权（`adjust=forward`），时区 `Asia/Shanghai` |
| 市场基准历史 K 线 | 同花顺扶摇 API | `GET /api/a-share-index/prices/historical` | 沪深300（`000300.SH`），用于剥离大盘 Beta 计算超额 Alpha |
| 历史新闻与上市公司公告 | 同花顺 iFinD MCP | `news` 服务：`search_news` / `search_notice` | 按发布日期严格过滤入事前/事后窗口，附带原文摘录与来源 |
| 预置演示交易样本 | 本地 SQLite 匿名构造 | `backend/storage.py` | 3 笔匿名构造的历史典型场景（贵州茅台/宁德时代/比亚迪），不含真实个人隐私 |

---

## 5. 本地启动方式

### 环境要求
- Python 3.11+（推荐使用独立虚拟环境 `.venv`）
- Node.js 20+（用于构建前端静态产物）

### 步骤 1：配置环境变量
复制 `.env.example` 为 `.env`，填入你的凭证（**切勿将 `.env` 提交至公开仓库**）：
```bash
cp .env.example .env
```
关键变量：
- `DEEPSEEK_API_KEY`：DeepSeek API Key
- `FUYAO_API_KEY`：同花顺扶摇金融数据 API Key
- `IFIND_MCP_TOKEN`：同花顺 iFinD MCP Auth Token

### 步骤 2：安装后端依赖（Python 虚拟环境）
```bash
python -m venv .venv
# Windows
.\.venv\Scripts\pip.exe install -r requirements.txt
# macOS / Linux
source .venv/bin/activate && pip install -r requirements.txt
```

### 步骤 3：构建前端并启动一体化 Web 服务
```bash
cd frontend
npm install
npm run build
cd ..

# 启动 FastAPI（同时托管 API 与前端 SPA）
.\.venv\Scripts\uvicorn.exe backend.main:app --host 0.0.0.0 --port 8000
```
访问：`http://127.0.0.1:8000`

### 步骤 4：运行自动化测试
```bash
.\.venv\Scripts\python.exe -m pytest backend/tests/test_review_pipeline.py -v
```

---

## 6. 公网部署方式

项目已内置多阶段 `Dockerfile` 与 `render.yaml`，支持一键部署至 **Render / Railway / Zeabur / Fly.io** 等任意容器托管平台：
1. 将仓库推送至 GitHub（`.gitignore` 已排除 `.env` 与本地数据库）。
2. 在 Render / Railway 新建 Web Service，选择 Docker 部署，监听端口 `8000`。
3. 在平台 Environment Variables 中配置 `DEEPSEEK_API_KEY`、`FUYAO_API_KEY`、`IFIND_MCP_TOKEN`。
4. 构建完成后即可获得公网 HTTPS 访问链接。

---

## 7. 已知边界与未做事项

- **数据粒度边界**：当前时间线以日线（`1d`）为最小粒度，未接入盘中分钟级成交分时，因此日内 T+0 买卖滑点与盘中瞬时情绪波动无法精确还原。
- **历史估值时间序列边界**：扶摇公开估值快照接口返回最新截面估值而非历史每日 PE/PB 序列，为防止后见之明污染，本产品未将“当前估值快照”混入历史事前窗口。
- **事件检索覆盖边界**：iFinD 语义检索返回按相关性排序的有限条数（默认每窗口前 4~5 条），无法保证覆盖历史上所有细碎快讯；无明确发布日期的条目已做保守边界标注。
- **未做事项**：多账户实盘券商交割单自动同步、持仓组合资金曲线归因（Brinson 归因）、多用户登录与云端权限隔离。

---

## 8. 配套交付文档

- AI 使用与验证记录：`docs/AI_USAGE_AND_VERIFICATION.md`
- 测试说明与覆盖清单：`docs/TEST_REPORT.md`
- CSV 导入示例：`sample_decisions.csv`
