# 测试与验收入口

当前本地验收配置是 H07：MySQL `3309`、Redis `6382`、Qdrant `6339/6340`；示例生成模型为 DeepSeek 官方 `deepseek-v4-pro`，检索使用 SiliconFlow 的 BGE-M3 和 BGE-Reranker。运行参数以 `.env` 与 `core/config.py` 为准。

后端主链使用 LangGraph 与原生 Function Calling。测试覆盖单行动工具协议、Schema 与错误分类、菜数权限、上下文核心字段、检索排序、最终健康校验、执行身份、事务提交及事件恢复。历史模块代号仍用于部分测试目录与兼容导入，不代表当前源码目录结构。

## 推荐命令

项目根目录：

```powershell
uv run pytest tests -m "not live" -q
uv run ruff check src tests scripts db
uv run python scripts/verify_invariant_traceability.py
```

存储集成用例需要 MySQL、Redis 和 Qdrant 已启动。完整非 live 回归也包含部分真实存储测试；存储不可用时可能跳过或失败，不能将其视为完整集成验证。Windows 未开放符号链接权限时，相关别名安全用例按条件跳过。

当前 H07 配置可使用统一预检入口：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_full_acceptance.ps1 -PreflightOnly
powershell -ExecutionPolicy Bypass -File scripts/run_full_acceptance.ps1
```

真实模型链路另行运行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_full_acceptance.ps1 -IncludeModelLive
```

`live` 标记包含真实模型、端到端或依赖外部批准缓存的测试。全量数据重建需要未纳入 Git 的 `data/cache/recipe_time_graphs.jsonl`；普通 rebuild 不会隐式调用模型填缓存。

前端目录：

```powershell
npm test -- --run
npm run build
$env:PLAYWRIGHT_REPORT_NAME = "my-browser-audit"
npm run test:e2e
```

Playwright 默认访问 `http://localhost:8003`，可通过 `H07_API_BASE` 配置；独立预览服务使用 `5176`。真实验收会调用模型并创建会话，报告使用新名称。完整结果与时间范围见 [verification/README.md](../verification/README.md)。
