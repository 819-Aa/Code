# 部署指南

本指南用于从源码运行膳食推荐应用。后端读取已经处理并初始化的固定领域数据，前端通过 HTTP 与 SSE 调用后端。

## 环境与依赖

准备 Python 3.11–3.13、uv、Node.js 22（≥22.13）或 24+，以及 MySQL 8、Redis 和 Qdrant。

在项目根目录安装依赖并创建配置：

```powershell
uv sync --locked
Copy-Item .env.example .env
Set-Location frontend
npm ci
Set-Location ..
```

已有 `.env` 时直接编辑现有配置。

## 配置服务

配置模板见 [`.env.example`](../.env.example)。填写以下设置：

| 配置 | 用途 |
|---|---|
| `MYSQL_*` | 数据库地址、数据库名称与访问凭据 |
| `REDIS_*` | Redis 地址、端口与项目键前缀 |
| `QDRANT_*` | 向量服务地址、端口与 Collection |
| `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL_*` | 决策模型与 API 参数 |
| `SILICONFLOW_API_KEY`、`SILICONFLOW_*_MODEL` | Embedding 与重排服务 |
| `API_HOST`、`API_PORT`、`CORS_ORIGINS` | HTTP 服务与前端跨域配置 |

默认示例使用 DeepSeek 官方 `deepseek-v4-pro`，Embedding 为 `BAAI/bge-m3`，重排为 `BAAI/bge-reranker-v2-m3`。模型后端需要支持工具调用；更换后端时核对请求格式及模型参数。

本地示例端口：

| 服务 | 地址 |
|---|---|
| MySQL | `127.0.0.1:3309` |
| Redis | `127.0.0.1:6382` |
| Qdrant REST / gRPC | `127.0.0.1:6339` / `6340` |
| 后端 API | `127.0.0.1:8003` |
| 前端 | `127.0.0.1:5174` |

可按自己的部署方式启动这些服务，并同步调整 `.env`。在 MySQL 中创建配置指定的数据库，执行 [`db/schema_mysql.sql`](../db/schema_mysql.sql)；数据库结构说明见 [`db/README.md`](../db/README.md)。

## 首次数据初始化

已有 ready 构建时可以跳到启动应用。新环境需要准备固定输入、审核决策和离线时间图缓存，再构建并初始化数据。

菜谱、参与者档案与参考数据位于 `data/`；构建读取的输入和审核规则见[数据工程文档](modules/01-data-engineering.md)及[固定数据契约](contracts/data-artifact-contracts.md)。原始行、食材身份、健康关系、营养与时间特征必须属于同一构建。

### 准备时间图

离线缓存 `data/cache/recipe_time_graphs.jsonl` 不包含在仓库中。普通 `data-rebuild` 只读取有效缓存，缺失时不会自动调用模型补齐。

需要生成缓存时，显式运行：

```powershell
uv run food-agent-v2 data-review --kind time-graphs --output reports/data_review/time_graph_conflicts.jsonl
```

该命令调用配置的真实模型生成与复核时间图，输出需要处理的冲突。可增加 `--sample 5` 先检查小样本；完整构建需要覆盖全部所需菜谱。依据冲突报告处理审核决策后，补齐有效缓存。

### 构建与导入

确认构建代码与审核决策已提交，Git 工作区干净，staging 输出目录为空，再执行：

```powershell
uv run food-agent-v2 data-rebuild --staging-dir .\build
uv run food-agent-v2 data-verify --manifest .\build\build_manifest.json
uv run food-agent-v2 data-initialize --manifest .\build\build_manifest.json --confirm-empty-v2
```

`data-initialize` 只用于空的固定数据表和 Qdrant Collection，不用于覆盖已有运行数据。初始化完成后，后端读取同一 ready 构建。

## 启动应用

项目根目录启动后端：

```powershell
uv run food-agent-v2 api-start
```

另开终端启动前端：

```powershell
Set-Location frontend
npm run dev
```

打开 `http://127.0.0.1:5174` 使用应用。OpenAPI 位于 `http://127.0.0.1:8003/docs`，`GET /ready` 返回领域数据、存储与检索能力的就绪状态。

## 接口集成

创建推荐请求：`POST /v1/recommendation-requests`。

```json
{
  "idempotency_key": "dinner-001",
  "message": "推荐三道不含花生、40 分钟内完成的晚餐",
  "participants": [{"participant_ref": "p1"}]
}
```

公共参与者引用为 `p1`—`p50`，服务端映射固定档案。请求重试时保持幂等键与请求体一致；新需求使用新键，多轮请求携带当前会话身份。

- 查询结果：`GET /v1/recommendation-requests/{request_id}`。
- 订阅进度：`GET /v1/recommendation-requests/{request_id}/events`。
- 取消请求：`POST /v1/recommendation-requests/{request_id}/cancel`。

需要澄清时，读取 `active_clarification` 的 `question_id` 和选项 `option_id`，通过 `clarification_response` 提交选择。选项对应的条件修改由服务器管理。单菜替换需要携带来源方案与菜单身份；完整字段见 OpenAPI 和[请求生命周期](scenarios/recommendation-lifecycle.md)。
