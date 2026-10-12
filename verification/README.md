# 当前实现验证与 GitHub 发布记录

最新整理日期：2026-10-12。当前入口为语义化模块、LangGraph 单行动循环和原生 Function Calling，示例模型为 DeepSeek 官方 `deepseek-v4-pro`。持久恢复由应用层协议承担。

## 2026-10-12 发布前复核

本次发布前重新执行后端回归、前端测试、构建、Ruff 和不变量追踪校验；没有重新运行真实模型浏览器全量验收。

| 检查 | 本次结果 | 证据 |
|---|---|---|
| 完整非 live 后端 | 1614 passed、3 skipped、5 deselected；1 条依赖弃用 warning，112.51 秒 | [发布前后端日志](artifacts/github-publish-backend-2026-10-12.log) |
| 前端单元测试 | 7 个文件、80 项通过，2.83 秒 | [前端日志](artifacts/github-publish-frontend-2026-10-12.log) |
| 前端生产构建 | 成功，742ms | [构建日志](artifacts/github-publish-build-2026-10-12.log) |
| 静态检查 | `ruff check src tests scripts db` 通过 | [发布汇总](artifacts/github-publish-summary-2026-10-12.json) |
| 不变量追踪 | `TRACEABILITY_OK` | [发布汇总](artifacts/github-publish-summary-2026-10-12.json) |

首次运行时本机三个存储容器处于停止状态，导致一条 MySQL 连接失败及大量依赖跳过。恢复原有容器和数据后，该失败用例单独通过，随后完整复跑得到上表结果。未通过修改测试或重置数据库规避失败；环境未就绪的首次结果不作为通过结论。

本次包含原生工具多调用拒绝、原始参数保留与错误分类、旧模块 `python -m` 入口兼容，并同步菜数权限、禁忌食材身份哈希与多人重排合并等已有优化。具体协议边界见 [8 个工具调用用例](../tests/c3/test_native_tool_call_boundaries.py)和 [3 个入口用例](../tests/architecture/test_module_alias_entrypoints.py)。

## 2026-10-12 真实依赖验证的阶段范围

| 阶段 | 结果 | 证据与边界 |
|---|---|---|
| 最终三项边界修复之前：真实 HTTP | 40/40 检查通过，非 mock | [HTTP 报告](artifacts/runtime-native-fc-2026-10-12.json)：推荐、替换、幂等、并发版本保护、澄清与取消；该轮未做 HTTP 存储故障注入 |
| 同阶段：真实浏览器 | 10 项通过，0 unexpected、0 flaky、0 skipped，约 4.8 分钟 | [浏览器报告](artifacts/runtime-browser-native-fc-2026-10-12.json)：刷新与菜单恢复、锁恢复、重连、查询回退及澄清等 |
| 最终边界修复之后：后端回归 | 1614 passed、3 skipped、5 deselected，109.14 秒 | [修复后日志](artifacts/native-fc-boundary-fixes-backend-2026-10-12.log)；本次发布前又复跑一次，见上表 |
| 最终边界修复之后：真实协议与推荐补验 | 原生调用 1 条，原始参数为 str；推荐 completed、3 道菜、最终 PASS、MySQL 绑定与 result_committed 交付正确，约 30.06 秒 | [真实补验](artifacts/native-fc-boundary-fixes-live-2026-10-12.json)；单样本不是 P95 或成功率统计 |

较早的 [原生协议记录](artifacts/runtime-native-fc-protocol-2026-10-12.json)和 [阶段汇总](artifacts/runtime-summary-2026-10-12.json)属于最终边界修复之前。阶段汇总的 `remaining_boundaries` 记录当时发现的问题，已由后续修复解决；当前状态以修复后记录与发布前回归为准。

## 复现入口

需要自行复制 `.env.example` 并配置凭据、启动存储、准备已校验的固定数据。仓库不发布 `.env`、本机 Docker 配置、数据库卷、模型缓存、浏览器临时目录与普通运行日志。主部署步骤见 [README](../README.md)。

```powershell
uv run pytest tests -m "not live" -q
uv run ruff check src tests scripts db
uv run python scripts/verify_invariant_traceability.py
powershell -ExecutionPolicy Bypass -File scripts/run_full_acceptance.ps1 -PreflightOnly
```

真实 HTTP：

```powershell
$env:NO_PROXY = "127.0.0.1,localhost"
$env:LIVE_AUDIT_DATE = "2026-10-12"
$env:LIVE_AUDIT_OUTPUT = "verification/artifacts/my-live-audit.json"
uv run python -m verification.live_chain_audit
```

前端目录：

```powershell
npm test -- --run
npm run build
$env:NO_PROXY = "127.0.0.1,localhost"
$env:PLAYWRIGHT_REPORT_NAME = "my-browser-audit"
npm run test:e2e
```

真实验收创建独立会话并调用已配置模型，浏览器使用 `5176` 预览服务。新测量使用新报告名；浏览器报告名仅使用字母、数字、下划线和连字符。取消、版本冲突等场景的预期失败终态需要按契约判定，不能直接视为测试失败。

## 2026-10-04 历史验收

以下记录保留用于追溯，不代替当前原生工具协议与模块规范化后的结论：

- [HTTP 43/43](artifacts/final-clean-http-2026-10-04.json)。
- [浏览器 10 场景](artifacts/final-clean-verified-browser-2026-10-04.json)。
- [重启与冷 SSE 16/16](artifacts/final-clean-restart-after-2026-10-04.json)。
- [历史后端日志](artifacts/final-clean-exclusive-backend-2026-10-04.log)：1596 项通过。
- [历史汇总](artifacts/completion-summary-2026-10-04.json)。

此前提供商故障、分类反例、事务故障注入及清理过程仍保存在历史报告与 [2026-10-04 实施记录](../docs/superpowers/plans/2026-10-04-clean-chain-acceptance.md)。历史配置、进程 ID 和一次测量的耗时不应作为当前运行状态。
