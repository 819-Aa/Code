# 个性化健康膳食推荐 Agent

面向多人用餐的膳食推荐应用。用户用自然语言提出菜数、口味、食材和时间要求，Agent 结合参与者档案调用检索、健康审核与菜单规划工具；条件冲突时通过结构化问题继续协商。项目包含 FastAPI 后端和 Vue 3 对话界面。

当前实现：**LangGraph + 原生 Function Calling + 服务端执行校验**。模型选择下一步行动，菜谱身份、健康结论、菜单可行性和持久提交由程序验证。

## 核心能力

- **多人共享菜单**：加载参与者有效约束，在全员安全集合内兼顾口味与菜式多样性。
- **工具决策循环**：通过模型 API 的 `tools` / `tool_calls` 选择读取菜单、检索、补充召回、健康审核、规划、最终校验、提问和完成。
- **混合检索**：BM25 与 BGE-M3 向量召回，通过加权 RRF 融合和 BGE-Reranker 重排；多人偏好查询可并行执行。
- **健康双重检查**：审核候选后，再校验实际选定菜单；只有与当前方案绑定的最终 PASS 才能提交。
- **精确菜单条件**：保持已知菜数、锁定与拒绝菜；整桌烹饪时间按步骤依赖和厨房资源排程，明确时间上限采用严格比较。
- **多轮交互**：支持追加条件、单菜替换、重新推荐、菜单版本恢复和结构化澄清。
- **可靠提交与展示**：请求幂等、执行租约、版本冲突保护、取消、Outbox、SSE 续接及已提交结果恢复。

每轮原生工具调用必须恰好一条，多条调用会整轮拒绝。工具参数保留原始 JSON 到解析层，分别处理调用、JSON、Schema 和权限错误；模型不能绕过审核或擅自减少用户明确要求的菜数。

## 系统架构

```mermaid
flowchart TD
    UI[Vue 对话与菜单界面] --> API[FastAPI / 请求身份与幂等]
    API --> AG[LangGraph Agent / QueryPlan]
    AG --> FC[原生 tool_call / 单行动协议]
    FC --> G[Schema / 证据 / 前置条件 / 预算 Gate]
    G --> T[检索 / 健康审核 / 菜单规划 / 最终校验]
    T --> O[结构化 Observation]
    O --> AG
    G --> Q[结构化澄清]
    G --> F[finish 引用当前 PASS]
    F --> C[权威答案 / MySQL 事务提交]
    C --> E[Outbox / Redis 事件 / SSE]
    E --> UI
```

| 模块 | 职责 |
|---|---|
| `data_pipeline` | 固定来源、清洗、食材身份、审核输入、构建与质量门禁 |
| `health_profile`、`recipe_catalog` | 参与者档案、有效约束、菜谱与食材事实 |
| `retrieval` | BM25、Qdrant 向量、RRF、重排与多人召回 |
| `health_audit` | 候选硬过滤与最终全员健康校验 |
| `menu_planner`、`time_scheduler`、`nutrition` | 启发式菜单组合、CP-SAT 排程、可用营养特征评分 |
| `agent` | 意图、查询改写、工具协议、Gate、观察循环、澄清与答案构建 |
| `context`、`application` | 会话事实、租约与 fencing、事务提交、Outbox |
| `api`、`presentation`、`frontend` | HTTP/SSE、公开结果投影、Vue 页面 |

MySQL 保存固定领域数据和已提交会话事实；Redis 支撑运行状态、锁、取消和事件；Qdrant 保存菜谱向量。LangGraph 当前没有配置 checkpointer，持久恢复由应用层协议承担。源码位于 [`src/food_agent_v2`](src/food_agent_v2)，历史模块导入名保留兼容，包含 `python -m` 入口验证。

## 快速开始

### 1. 安装与配置

需要 Python 3.11–3.13、[uv](https://docs.astral.sh/uv/)、Node.js 20+、MySQL 8、Redis 和 Qdrant。以下命令以 PowerShell 为例，在项目根目录执行：

```powershell
Copy-Item .env.example .env
# 编辑 .env：填写数据库密码、LLM_API_KEY、SILICONFLOW_API_KEY
uv sync --locked

Set-Location frontend
npm ci
Set-Location ..
```

配置模板见 [`.env.example`](.env.example)。当前示例使用 DeepSeek 官方接口的 `deepseek-v4-pro`；Embedding 使用 SiliconFlow `BAAI/bge-m3`，重排使用 `BAAI/bge-reranker-v2-m3`。模型调用需要有效凭据，`.env` 与本地服务存储不会提交到仓库。

| 服务 | 示例地址或端口 |
|---|---|
| 用户界面 | `http://127.0.0.1:5174` |
| API / OpenAPI | `http://127.0.0.1:8003` / `http://127.0.0.1:8003/docs` |
| MySQL | `127.0.0.1:3309` |
| Redis | `127.0.0.1:6382` |
| Qdrant REST / gRPC | `127.0.0.1:6339` / `6340` |

### 2. 准备固定数据

先启动三个存储服务，在 MySQL 中创建 `.env` 指定的数据库并执行 [`db/schema_mysql.sql`](db/schema_mysql.sql)。服务部署方式可自行选择，本机的 `docker-compose.yml` 不属于仓库发布内容。

**已有通过校验的 ready 构建时，可直接进入启动步骤。** 新环境需要按[数据工程流程](docs/modules/01-data-engineering.md)准备固定输入、审核决策和离线时间图缓存，再生成 Build Manifest。时间图缓存 `data/cache/recipe_time_graphs.jsonl` 不随 Git 发布；普通 rebuild 只读取已验证缓存，不会隐式调用模型补齐。

缺少时间图时，可显式运行离线生成与复核入口，处理其冲突报告和审核输入后再构建。该步骤调用真实模型，`--sample` 可用于先检查小样本；完整构建需要覆盖全部所需菜谱。

```powershell
# 仅在需要生成或补齐离线时间图时执行
uv run food-agent-v2 data-review --kind time-graphs --output reports/data_review/time_graph_conflicts.jsonl
```

构建要求 Git 工作区干净、输出目录为空；核对并提交审核决策后执行：

```powershell
uv run food-agent-v2 data-rebuild --staging-dir .\build
uv run food-agent-v2 data-verify --manifest .\build\build_manifest.json
uv run food-agent-v2 data-initialize --manifest .\build\build_manifest.json --confirm-empty-v2
```

初始化只接受已验证 Manifest 和空的固定数据表、Qdrant Collection。不要将它当作覆盖已有菜单或运行数据的更新命令。数据库细节见 [`db/README.md`](db/README.md)。

### 3. 启动应用

分别打开两个终端：

```powershell
# 终端 1：项目根目录
uv run food-agent-v2 api-start
```

```powershell
# 终端 2：项目根目录
Set-Location frontend
npm run dev
```

打开 `http://127.0.0.1:5174`，选择匿名参与者后发送需求。`GET /ready` 检查固定构建、存储与检索能力；配置或依赖不满足时会返回不可用状态，不能仅用 HTTP 进程已启动判断推荐能力就绪。

## API 用法

向 `POST /v1/recommendation-requests` 提交需求：

```json
{
  "idempotency_key": "dinner-001",
  "message": "给 p1 推荐三道不含花生、40 分钟内完成的晚餐",
  "participants": [{"participant_ref": "p1"}]
}
```

公共接口使用 `p1`—`p50` 匿名引用，服务端映射固定档案；客户端不能直接提交内部 `user_id`。同一请求重试保持幂等键和请求体一致，不同内容复用同一键会冲突。

| 操作 | 接口 |
|---|---|
| 创建请求 | `POST /v1/recommendation-requests` |
| 查询请求状态与结果 | `GET /v1/recommendation-requests/{request_id}` |
| 订阅进度与提交事件 | `GET /v1/recommendation-requests/{request_id}/events` |
| 取消请求 | `POST /v1/recommendation-requests/{request_id}/cancel` |

需要澄清时，从 `active_clarification` 读取真实 `question_id` 和选项 `option_id`，后续请求携带当前 `session_id` 与 `clarification_response`。选项修改由服务器保存与消费，客户端不能传入内部修改对象。单菜替换还需绑定来源方案和菜单哈希。完整契约见运行中的 OpenAPI 与[请求生命周期](docs/scenarios/recommendation-lifecycle.md)。

SSE 断线使用事件身份续接，重复事件需去重；菜单以 `result_committed` 和数据库中的已提交版本为准，计算中的方案不自动成为当前菜单。

## 开发与验证

```powershell
# 后端回归与静态检查
uv run pytest tests -m "not live" -q
uv run ruff check src tests scripts db
uv run python scripts/verify_invariant_traceability.py

# 前端单元测试与构建
Set-Location frontend
npm test -- --run
npm run build
```

完整后端回归中的存储集成用例需要 MySQL、Redis 和 Qdrant 就绪；依赖不可用可能导致跳过或失败。Windows 未开放符号链接权限时，相关安全测试按条件跳过。真实模型与数据重建验收另行运行，不包含在 `not live` 范围内。

在配置和固定数据就绪后，可执行真实链路与浏览器验证：

```powershell
# 项目根目录：预检当前 H07 配置
powershell -ExecutionPolicy Bypass -File scripts/run_full_acceptance.ps1 -PreflightOnly

# 项目根目录：真实 HTTP 链路，报告使用新的名称
$env:NO_PROXY = "127.0.0.1,localhost"
$env:LIVE_AUDIT_DATE = "2026-10-12"
$env:LIVE_AUDIT_OUTPUT = "verification/artifacts/my-live-audit.json"
uv run python -m verification.live_chain_audit

# frontend 目录：真实浏览器验收
Set-Location frontend
$env:PLAYWRIGHT_REPORT_NAME = "my-browser-audit"
npm run test:e2e
```

浏览器验收使用独立 `5176` 预览服务，保留用户的 `5174` 页面。真实链路会调用已配置模型并创建测试会话。2026-10-12 的真实 HTTP、浏览器与最终边界补验按不同阶段记录，具体范围和发布前回归见[验证说明](verification/README.md)，不将单样本耗时当作性能统计。

## 文档与实现边界

- [文档索引](docs/README.md)：系统、模块、契约与场景入口。
- [全局不变量](docs/contracts/global-invariants.md)、[固定数据契约](docs/contracts/data-artifact-contracts.md)：业务与构建边界。
- [公开面经对应的项目问答](docs/interview-preparation.md)：五篇来源、32 道项目题、10 道基础题和 84 个完整追问答案。
- [测试说明](tests/README.md)、[验证证据](verification/README.md)：复现命令与结果范围。

当前主链是一位决策 Agent 调用领域工具；最终健康校验是确定性规则审核。菜单组合采用启发式，CP-SAT 的最优性针对固定菜单的步骤排程。预计时间与理论营养评分受输入模型范围限制。补充搜索有次数限制，尚未全局强制每次先向用户取得授权；完整企业租户隔离与通用多跳检索也不是当前已验证能力。本项目提供膳食推荐，不提供医学诊断或治疗建议。
