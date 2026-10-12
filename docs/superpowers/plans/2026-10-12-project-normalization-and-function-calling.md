# Food Agent V2 项目规范化与原生 Function Calling 升级实施方案

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-step. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 Agent 决策层升级为原生 OpenAI Function Calling (`tools` + `tool_calls`)，将任务代号模块名（`b1`–`b6`、`c1`–`c4`、`d1`–`d2`）规范化为语义化工程包名并保持 100% 向后兼容，修复面经审计暴露的 3 处代码漏洞与死代码，并同步更新架构文档与面试手册。

**Architecture:**
1. **原生 Function Calling + 安全门卫双层架构**：在 `agent_actions.py` 中基于各动作 Pydantic Schema 自动导出标准 OpenAI `tools` JSON Schema（自动注入 `evidence_refs` 与 `summary` 元数据字段），由 `graph_orchestrator.py` 的 `_decide_next_action` 传入 `LLMClient.invoke(..., tools=...)`，优先解析 `resp["tool_calls"]` 构造 `AgentAction` 并交由 `AgentPolicy.validate_action_gate` 做强类型与证据门卫校验，同时保留 JSON `content` 解析作为兼容回退。
2. **语义化模块重命名 + 零破坏 `MetaPathFinder` 别名映射**：将 `src/food_agent_v2/` 下的 `b1`–`d2` 物理目录重命名为标准语义包名（`data_pipeline`、`health_profile`、`recipe_catalog`、`health_audit`、`time_scheduler`、`nutrition`、`retrieval`、`menu_planner`、`agent`、`context`、`api`、`presentation`），并在 `food_agent_v2/__init__.py` 注册 `MetaPathFinder` 保证新旧导入路径指向完全相同的 `sys.modules` 模块实例（兼容全部存量测试与 `unittest.mock.patch`）。
3. **面经漏洞闭环**：修复 `combine_nutritional_menu` 越权篡改 `dish_count_requested`（Q22）、`manifest_core` 漏算 `taboo_ingredient_id`（Q13）、多人检索合并丢失 `rerank_score` 排序（Q8），清理 `agent_tools.py` 死代码与 `src/food_agent/` 空目录。

**Tech Stack:** Python 3.11+, LangGraph, Pydantic v2, OpenAI SDK (`tools` / `tool_calls`), Pytest, Ruff.

---

## Task 1: 升级 Agent 决策层为原生 OpenAI Function Calling (`tools` / `tool_calls`)

**Files:**
- Modify: `src/food_agent_v2/c3/agent_actions.py` (后续重命名为 `src/food_agent_v2/agent/agent_actions.py`)
- Modify: `src/food_agent_v2/c3/agent_prompts.py`
- Modify: `src/food_agent_v2/c3/graph_orchestrator.py`
- Modify: `src/food_agent_v2/c3/llm_client.py`
- Test: `tests/c3/test_graph_orchestrator.py`

- [ ] **Step 1: 在 `agent_actions.py` 中实现 `build_agent_tool_schemas()` 与 `parse_agent_action_from_tool_call()`**
  - 为 `ActionType` 的 8 个动作（`read_menu`、`search_candidates`、`expand_candidates`、`audit_recipe_health`、`combine_nutritional_menu`、`validate_selected_menu`、`ask_user`、`finish`）建立 `(ArgsModel, description)` 映射表。
  - 生成符合 OpenAI Function Calling 标准的 `{"type": "function", "function": {"name": ..., "description": ..., "parameters": ...}}` 列表，自动在 `parameters.properties` 中注入 `evidence_refs`（`list[str]`）和 `summary`（`str`）。
  - 实现 `parse_agent_action_from_tool_call(tool_call: dict[str, Any]) -> AgentAction`，从 `tool_call["arguments"]` 中提取并剥离 `evidence_refs` 和 `summary`，使业务参数字典保持纯净以通过 `BaseActionArgs(extra="forbid")` 校验。
- [ ] **Step 2: 在 `graph_orchestrator.py` 的 `_decide_next_action` 中接入 `tools` 与 `tool_calls` 解析**
  - 当 `self._llm.invoke` 签名支持 `tools` 参数时，传入 `tools=build_agent_tool_schemas()`。
  - 当签名仅支持 `response_format` 且不支持 `tools`（如旧版测试桩 `JsonModeModel`）时，保持传入 `response_format={"type": "json_object"}`。
  - 优先检查 `resp.get("tool_calls")`：若非空，调用 `parse_agent_action_from_tool_call(tool_calls[0])` 构造 `AgentAction`；若 `tool_calls` 为空，回退解析 `resp.get("content")` JSON。
- [ ] **Step 3: 更新 `agent_prompts.py` 与 `llm_client.py` 文档注释**
  - 在 `AGENT_DECISION_SYSTEM_PROMPT` 中明确支持原生工具调用（Function Calling）或等价结构化输出，并保留对 `evidence_refs` 与业务约束的严格说明。
  - 更新 `llm_client.py` 中过时的“五模型”注释，对齐当前 4 个实际业务角色（`query_understanding`、`menu_decision`、`answer_generation`、`unified_review`）。
- [ ] **Step 4: 编写并运行 Function Calling 单元测试**
  - 在 `tests/c3/test_graph_orchestrator.py` 新增测试：验证 `tools` Schema 注入、原生 `tool_calls` 解析为 `AgentAction` 并通过 `AgentPolicy` 门卫、非法 `tool_calls` 名称触发 `MODEL_ACTION_SCHEMA_INVALID` fail-closed。

---

## Task 2: 修复面经暴露的 3 处代码漏洞（Q22 / Q13 / Q8）

**Files:**
- Modify: `src/food_agent_v2/c3/agent_policy.py`
- Modify: `src/food_agent_v2/c3/graph_orchestrator.py`
- Modify: `src/food_agent_v2/c4/__init__.py`
- Modify: `src/food_agent_v2/c1/__init__.py`
- Test: `tests/c3/test_graph_orchestrator.py`
- Test: `tests/c4/test_context_manifest.py`
- Test: `tests/c1/test_full_hybrid_retrieval.py`

- [ ] **Step 1: 修复 Q22 —— 禁止 `combine_nutritional_menu` 未经用户确认篡改 `dish_count_requested`**
  - 在 `graph_orchestrator.py` 的 `_node_agent_decide` 中，将 `query_plan.dish_count_requested` 同步至 `execution_context["requested_dish_count"]`。
  - 在 `AgentPolicy.validate_action_gate` 中，当 `action == ActionType.COMBINE_NUTRITIONAL_MENU` 且 `validated_args.dish_count` 与 `execution_context.get("requested_dish_count")` 不一致时，拒绝放行并返回 `UNAUTHORIZED_DISH_COUNT_CHANGE`。
  - 在 `graph_orchestrator.py` 的 `_node_execute_tool` 中，仅在 `query_plan.dish_count_requested is None` 时才允许用 `action.arguments["dish_count"]` 填充默认菜数。
- [ ] **Step 2: 修复 Q13 —— `manifest_core` 纳入 `taboo_ingredient_id`**
  - 在 `src/food_agent_v2/c4/__init__.py` 的 `manifest_core()` 中，将 `"taboo_ingredient_id": c.taboo_ingredient_id` 加入 `constraints` 摘要字典，确保任何食材级临时禁忌变更或丢失都能被 SHA-256 `context_hash` 捕获。
- [ ] **Step 3: 修复 Q8 —— `multi_person_retrieve` 保持 `rerank_score` 排序**
  - 在 `src/food_agent_v2/c1/__init__.py` 的 `multi_person_retrieve()` 合并多路候选后，按 `key=lambda c: -(c.rerank_score if c.rerank_score is not None else c.score)` 排序截取 `top_k`，防止退化回 RRF 粗排分。
- [ ] **Step 4: 为 Q22、Q13、Q8 编写回归测试并验证通过**

---

## Task 3: 清理死代码与历史残留

**Files:**
- Delete: `src/food_agent_v2/c3/agent_tools.py`
- Delete: `src/food_agent/README.md`
- Modify: `pyproject.toml`
- Modify: `src/food_agent_v2/c3/__init__.py`

- [ ] **Step 1: 删除从未被引用且签名损坏的 `src/food_agent_v2/c3/agent_tools.py` 及空目录 `src/food_agent/`**
- [ ] **Step 2: 在 `pyproject.toml` 的 `[tool.pytest.ini_options]` 中补充 `pythonpath = ["."]`，消除直接运行 `uv run pytest` 时的 `No module named 'db'` 报错**
- [ ] **Step 3: 清理 `src/food_agent_v2/c3/__init__.py` 中过时的五模型文档描述**

---

## Task 4: 模块命名规范化（`b1`–`d2` -> 语义化包名 + 双向兼容映射）

**Files:**
- Rename (`git mv`):
  - `src/food_agent_v2/b1` -> `src/food_agent_v2/data_pipeline`
  - `src/food_agent_v2/b2` -> `src/food_agent_v2/health_profile`
  - `src/food_agent_v2/b3` -> `src/food_agent_v2/recipe_catalog`
  - `src/food_agent_v2/b4` -> `src/food_agent_v2/health_audit`
  - `src/food_agent_v2/b5` -> `src/food_agent_v2/time_scheduler`
  - `src/food_agent_v2/b6` -> `src/food_agent_v2/nutrition`
  - `src/food_agent_v2/c1` -> `src/food_agent_v2/retrieval`
  - `src/food_agent_v2/c2` -> `src/food_agent_v2/menu_planner`
  - `src/food_agent_v2/c3` -> `src/food_agent_v2/agent`
  - `src/food_agent_v2/c4` -> `src/food_agent_v2/context`
  - `src/food_agent_v2/d1` -> `src/food_agent_v2/api`
  - `src/food_agent_v2/d2` -> `src/food_agent_v2/presentation`
- Modify: `src/food_agent_v2/__init__.py`
- Modify: `tests/architecture/test_b3_never_parses_raw.py`
- Modify: `tests/architecture/test_module_imports.py`
- Modify: `tests/architecture/test_online_offline_boundary.py`

- [ ] **Step 1: 使用 `git mv` 将 `src/food_agent_v2/` 下的 `b1`–`d2` 重命名为语义化包目录**
- [ ] **Step 2: 在 `src/food_agent_v2/__init__.py` 中实现 `_ModuleAliasFinder` 与 `_ModuleAliasLoader`**
  - 支持 `food_agent_v2.<legacy>` 与 `food_agent_v2.<semantic>` 双向映射，确保新旧包路径在 `sys.modules` 中指向完全相同的 `ModuleType` 实例，100% 兼容 `unittest.mock.patch` 与存量测试。
- [ ] **Step 3: 将 `src/food_agent_v2/` 内部的导入语句更新为语义化包路径**
- [ ] **Step 4: 更新 `tests/architecture/` 下的 3 个静态架构守卫测试以适配语义化目录名，并新增模块别名一致性测试**

---

## Task 5: 同步更新面试准备文档与项目架构文档

**Files:**
- Modify: `docs/interview-preparation.md`
- Modify: `README.md`
- Modify: `docs/README.md`
- Modify: `docs/00-system-overview.md`

- [ ] **Step 1: 更新 `docs/interview-preparation.md`**
  - 新增/补充语义化模块架构对照表（同时保留与历史任务代号 `B1`–`D2` 的映射说明）。
  - 更新 Q11、Q22、Q13、Q8 等题目的代码讲解：体现原生 OpenAI Function Calling + `AgentPolicy` 门卫双层机制、已修复的菜数防篡改门卫、`taboo_ingredient_id` 哈希覆盖与多人检索 `rerank_score` 排序。
- [ ] **Step 2: 更新 `README.md`、`docs/README.md`、`docs/00-system-overview.md` 中的代码结构树与工具调用说明**

---

## Task 6: 全量验证与代码静态检查

- [ ] **Step 1: 运行单元测试与架构守卫测试 (`uv run pytest ...`)**
- [ ] **Step 2: 运行不变量追踪矩阵校验 (`uv run python scripts/verify_invariant_traceability.py`)**
- [ ] **Step 3: 运行 `uv run ruff check` 确保零 Lint 报错**
