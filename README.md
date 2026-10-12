# FangTai · 健康膳食推荐 Agent

基于大模型的多人膳食推荐应用，结合饮食偏好、健康禁忌、菜品数量与烹饪时间，帮助用户生成和调整日常菜单。

项目采用 **LangGraph + 原生 Function Calling + 混合检索**，提供 Vue 对话界面和 FastAPI 接口。用户描述需求后，Agent 调用菜谱检索、健康审核和菜单规划工具，根据结果继续决策；条件冲突时，通过结构化选项与用户协商。

[功能特性](#功能特性) · [快速开始](#快速开始) · [使用示例](#使用示例) · [系统架构](#系统架构) · [项目结构](#项目结构) · [文档](#文档)

## 功能特性

- **多人个性化推荐**：结合多位参与者的档案、忌口和偏好，筛选适合共同用餐的菜品。
- **自然语言交互**：直接描述想吃什么、需要几道菜、希望多久完成，支持多轮补充要求。
- **菜谱混合检索**：融合 BM25 关键词与 BGE-M3 语义召回，结合 RRF 和重排选择相关候选。
- **健康约束审核**：对候选菜品和最终菜单检查参与者的有效健康约束，推荐结果关联真实菜谱与食材。
- **菜单搭配与时间规划**：兼顾菜型、偏好、多样性和营养目标，按步骤依赖及厨房资源估算整桌完成时间。
- **菜单调整与历史会话**：支持锁定菜品、单菜替换、重新推荐和恢复已有菜单，保留连续对话体验。
- **实时生成进度**：通过 SSE 展示执行阶段与工具状态，支持停止生成和断线恢复。

## 快速开始

### 环境要求

| 依赖 | 要求 |
|---|---|
| Python | 3.11–3.13 |
| Node.js | 22（≥22.13）或 24+ |
| Python 包管理 | [uv](https://docs.astral.sh/uv/) |
| 存储服务 | MySQL 8、Redis、Qdrant |
| 模型服务 | 支持工具调用的 LLM API，以及 SiliconFlow 嵌入与重排 API |

### 1. 获取项目并安装依赖

以下命令以 PowerShell 为例：

```powershell
git clone https://github.com/819-Aa/FangTai.git
Set-Location FangTai

uv sync --locked
Set-Location frontend
npm ci
Set-Location ..
```

### 2. 配置环境与数据

```powershell
Copy-Item .env.example .env
```

编辑 `.env`，填写数据库连接信息、`LLM_API_KEY` 和 `SILICONFLOW_API_KEY`。默认示例使用 DeepSeek 官方模型接口，检索使用 SiliconFlow 的 BGE-M3 与 BGE-Reranker。

启动 MySQL、Redis 和 Qdrant，并准备菜谱、参与者档案及领域数据。**首次部署需要初始化固定数据**；已有数据环境可直接启动应用。完整步骤见[部署指南](docs/getting-started.md)。

### 3. 启动应用

在项目根目录启动后端：

```powershell
uv run food-agent-v2 api-start
```

另开终端启动前端：

```powershell
Set-Location frontend
npm run dev
```

- Web 界面：`http://127.0.0.1:5174`
- API 文档：`http://127.0.0.1:8003/docs`

打开页面，选择本次参与者，即可开始对话。

## 使用示例

**生成晚餐菜单**

> 推荐三道清淡的家常菜，整桌尽量在 40 分钟内完成，不要花生。

**调整已有菜单**

> 保留前两道菜，把汤换成别的，再清淡一点。

**增加搭配要求**

> 这次想要四菜一汤，优先考虑高蛋白的搭配。

需要调整菜数、时间等条件时，可以继续输入要求，也可以选择 Agent 提供的结构化选项。

### API 调用

`POST /v1/recommendation-requests`：

```json
{
  "idempotency_key": "dinner-001",
  "message": "推荐三道不含花生、40 分钟内完成的晚餐",
  "participants": [{"participant_ref": "p1"}]
}
```

响应返回 `request_id`，可通过请求查询接口获取结果，或订阅 `/v1/recommendation-requests/{request_id}/events` 接收生成进度。公共接口使用 `p1`—`p50` 匿名参与者引用；多轮请求沿用会话身份。更多字段见 OpenAPI 和[请求生命周期](docs/scenarios/recommendation-lifecycle.md)。

## 系统架构

```mermaid
flowchart TD
    U[用户需求] --> W[Vue 对话界面]
    W --> A[FastAPI]
    A --> G[LangGraph Agent]
    G --> R[混合检索]
    G --> H[健康审核]
    G --> P[菜单与时间规划]
    R --> Q[(Qdrant)]
    H --> D[(MySQL)]
    P --> D
    R --> G
    H --> G
    P --> G
    G --> C[澄清或最终菜单]
    C --> A
    A --> W
    A --> S[(Redis)]
```

模型通过原生 Function Calling 选择行动，领域工具负责检索、审核和计算。菜单生成后进行最终健康校验，再提交并展示；MySQL 保存领域数据与会话菜单，Qdrant 提供向量检索，Redis 支撑运行状态与事件。

### 技术栈

| 层次 | 技术 |
|---|---|
| 前端 | Vue 3、TypeScript、Pinia、Vite、Tailwind CSS |
| 后端 | Python、FastAPI、Pydantic |
| Agent | LangGraph、Function Calling |
| 检索 | BM25、BGE-M3、RRF、BGE-Reranker、Qdrant |
| 规划 | 启发式菜单组合、OR-Tools CP-SAT |
| 存储与通信 | MySQL、Redis、HTTP、SSE |

## 项目结构

```text
FangTai/
├── src/food_agent_v2/
│   ├── agent/            # 意图理解、工具决策与对话编排
│   ├── retrieval/        # 混合召回与重排
│   ├── health_profile/   # 参与者档案与约束
│   ├── health_audit/     # 健康审核
│   ├── recipe_catalog/   # 菜谱与食材视图
│   ├── menu_planner/     # 菜单搭配
│   ├── time_scheduler/   # 厨房资源与步骤排程
│   ├── nutrition/        # 营养目标评分
│   ├── data_pipeline/    # 离线数据处理
│   ├── context/          # 会话上下文
│   ├── application/      # 菜单提交与事件
│   └── api/              # 请求与进度接口
├── frontend/             # Vue Web 应用
├── data/                 # 固定输入与审核数据
├── db/                   # 数据库结构
└── docs/                 # 架构、模块与部署文档
```

## 文档

- [部署指南](docs/getting-started.md)
- [系统总体设计](docs/00-system-overview.md)
- [模块说明](docs/modules/README.md)
- [数据工程](docs/modules/01-data-engineering.md)
- [请求与会话流程](docs/scenarios/recommendation-lifecycle.md)

本项目面向日常膳食推荐，预计烹饪时间与营养评分以当前数据模型为依据，不提供医学诊断或治疗建议。
