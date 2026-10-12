"""Agent 强类型行动、参数 Schema、观察结果与澄清契约（Section 5）。"""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ActionType(StrEnum):
    READ_MENU = "read_menu"
    SEARCH_CANDIDATES = "search_candidates"
    EXPAND_CANDIDATES = "expand_candidates"
    AUDIT_RECIPE_HEALTH = "audit_recipe_health"
    COMBINE_NUTRITIONAL_MENU = "combine_nutritional_menu"
    VALIDATE_SELECTED_MENU = "validate_selected_menu"
    ASK_USER = "ask_user"
    FINISH = "finish"


class BaseActionArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadMenuArgs(BaseActionArgs):
    target: Literal["current", "previous_committed"] = "current"


class SearchCandidatesArgs(BaseActionArgs):
    query: str
    meal_type: str | None = None


class ExpandCandidatesArgs(BaseActionArgs):
    query: str
    retrieval_evidence_ref: str | None = None


class AuditRecipeHealthArgs(BaseActionArgs):
    candidate_recipe_ids: list[int] = Field(default_factory=list)


class CombineNutritionalMenuArgs(BaseActionArgs):
    health_receipt_ref: str | None = None
    dish_count: int | None = None


class ValidateSelectedMenuArgs(BaseActionArgs):
    plan_id: str
    recipe_ids: list[int] = Field(default_factory=list)
    feasible_menu_ref: str | None = None


class AskUserArgs(BaseActionArgs):
    inquiry_category: str = "constraint"
    reason: str = ""
    options: list[dict[str, Any]] = Field(default_factory=list)


class FinishArgs(BaseActionArgs):
    plan_id: str
    final_validation_ref: str


class AgentAction(BaseModel):
    """Agent 类型化行动信封。禁止额外字段，公共字段包含 action, arguments, evidence_refs, summary。"""

    model_config = ConfigDict(extra="forbid")

    action: ActionType
    arguments: dict[str, Any] = Field(default_factory=dict)
    evidence_refs: list[str] = Field(default_factory=list)
    summary: str = ""


ACTION_TOOL_SPECS: dict[ActionType, tuple[type[BaseActionArgs], str]] = {
    ActionType.READ_MENU: (
        ReadMenuArgs,
        "读取当前菜单或上一版已提交菜单。",
    ),
    ActionType.SEARCH_CANDIDATES: (
        SearchCandidatesArgs,
        "根据用户需求检索候选菜品。",
    ),
    ActionType.EXPAND_CANDIDATES: (
        ExpandCandidatesArgs,
        "补充搜索候选菜品（单次请求最多执行一次）。",
    ),
    ActionType.AUDIT_RECIPE_HEALTH: (
        AuditRecipeHealthArgs,
        "对候选菜谱执行确定性健康与过敏禁忌硬过滤审核。",
    ),
    ActionType.COMBINE_NUTRITIONAL_MENU: (
        CombineNutritionalMenuArgs,
        "基于已通过健康审核的安全菜品集合，规划营养均衡且耗时合规的可行菜单方案。",
    ),
    ActionType.VALIDATE_SELECTED_MENU: (
        ValidateSelectedMenuArgs,
        "对选定的可行菜单方案执行最终全员健康安全校验（INV-007）。",
    ),
    ActionType.ASK_USER: (
        AskUserArgs,
        "当约束冲突、信息不足或规划无解时，向用户提出 2~3 个结构化澄清与协商选项。",
    ),
    ActionType.FINISH: (
        FinishArgs,
        "在最终健康校验通过（PASS）后，引用最终校验产物提交方案并完成推荐。",
    ),
}


def build_agent_tool_schemas() -> list[dict[str, Any]]:
    """导出标准 OpenAI Function Calling tools JSON Schema 列表。"""
    tools: list[dict[str, Any]] = []
    for action_type, (args_cls, description) in ACTION_TOOL_SPECS.items():
        raw_schema = args_cls.model_json_schema()
        properties = dict(raw_schema.get("properties") or {})
        properties["evidence_refs"] = {
            "type": "array",
            "items": {"type": "string"},
            "default": [],
            "description": "当前决策依赖的已验证证据引用列表（必须从当前可用证据引用中原样选取）",
        }
        properties["summary"] = {
            "type": "string",
            "default": "",
            "description": "本次行动的简要决策说明",
        }
        parameters: dict[str, Any] = {
            "type": "object",
            "properties": properties,
            "additionalProperties": False,
        }
        if raw_schema.get("required"):
            parameters["required"] = list(raw_schema["required"])
        if "$defs" in raw_schema:
            parameters["$defs"] = raw_schema["$defs"]
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": action_type.value,
                    "description": description,
                    "parameters": parameters,
                },
            }
        )
    return tools


def parse_agent_action_from_tool_call(tool_call: dict[str, Any]) -> AgentAction:
    """将 OpenAI Function Calling 返回的单个 tool_call 解析为强类型 AgentAction。"""
    if not isinstance(tool_call, dict):
        raise ValueError(f"tool_call 必须为字典，实际为: {type(tool_call)}")

    fn_block = tool_call.get("function") if isinstance(tool_call.get("function"), dict) else {}
    name = tool_call.get("name") or fn_block.get("name")
    if not name or not isinstance(name, str):
        raise ValueError(f"tool_call 缺少合法的工具名称 name: {tool_call!r}")

    raw_args = tool_call.get("arguments")
    if raw_args is None and "arguments" in fn_block:
        raw_args = fn_block.get("arguments")
    if raw_args is None:
        raw_args = {}
    elif isinstance(raw_args, str):
        raw_args = json.loads(raw_args) if raw_args.strip() else {}

    if not isinstance(raw_args, dict):
        raise ValueError(f"tool_call arguments 必须为 JSON 对象，实际为: {type(raw_args)}")

    args_copy = dict(raw_args)
    evidence_refs = args_copy.pop("evidence_refs", None)
    summary = args_copy.pop("summary", None)

    if (
        "arguments" in args_copy
        and isinstance(args_copy["arguments"], dict)
        and set(args_copy.keys()) == {"arguments"}
    ):
        inner = dict(args_copy["arguments"])
        if evidence_refs is None:
            evidence_refs = inner.pop("evidence_refs", [])
        if summary is None:
            summary = inner.pop("summary", "")
        clean_args = inner
    else:
        clean_args = args_copy

    return AgentAction(
        action=name,
        arguments=clean_args,
        evidence_refs=evidence_refs if evidence_refs is not None else [],
        summary=summary if summary is not None else "",
    )


class Observation(BaseModel):
    """脱敏观察结果，用于向 Agent 反馈工具事实。"""

    model_config = ConfigDict(extra="ignore")

    action: ActionType
    status: Literal["ok", "no_solution", "error"]
    desensitized_facts: dict[str, Any] = Field(default_factory=dict)
    evidence_ref: str | None = None
    error_code: str | None = None
    message: str = ""
