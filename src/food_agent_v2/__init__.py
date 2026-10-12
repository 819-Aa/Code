"""Food Agent V2 顶层包与语义化模块路径兼容层。

规范化模块命名映射（Canonical Semantic Package <- Legacy Task Code）：
- data_pipeline   <- b1（离线数据清洗、标准化与双库种子构建）
- health_profile  <- b2（用户健康档案与永久/临时约束派生）
- recipe_catalog  <- b3（菜谱目录、食材身份解析与只读视图）
- health_audit    <- b4（确定性健康规则审计与全员安全交集校验）
- time_scheduler  <- b5（烹饪任务图构建与并行时间调度器）
- nutrition       <- b6（营养目标评分与软证据分解）
- retrieval       <- c1（BM25 + 向量检索 + RRF + Reranker 混合检索）
- menu_planner    <- c2（CP-SAT / 贪心营养组合与硬约束求解器）
- agent           <- c3（LangGraph 混合编排器、Function Calling 决策与安全门卫）
- context         <- c4（跨轮会话上下文、Redis/MySQL 记忆与完整性哈希）
- api             <- d1（FastAPI 路由、请求幂等、执行租约与 SSE 投递）
- presentation    <- d2（响应格式化与前端展示适配）
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
from types import CodeType, ModuleType

LEGACY_TO_SEMANTIC: dict[str, str] = {
    "b1": "data_pipeline",
    "b2": "health_profile",
    "b3": "recipe_catalog",
    "b4": "health_audit",
    "b5": "time_scheduler",
    "b6": "nutrition",
    "c1": "retrieval",
    "c2": "menu_planner",
    "c3": "agent",
    "c4": "context",
    "d1": "api",
    "d2": "presentation",
}

SEMANTIC_TO_LEGACY: dict[str, str] = {v: k for k, v in LEGACY_TO_SEMANTIC.items()}


class _AliasCompatibleSourceLoader(importlib.machinery.SourceFileLoader):
    """A cached canonical spec can also supply code for its legacy name."""

    def get_code(self, fullname: str) -> CodeType | None:
        return super().get_code(self.name)


class _ModuleAliasLoader(importlib.abc.Loader):
    """将旧版任务代号模块路径重定向至规范语义模块实例（共享同一 sys.modules 对象）。"""

    def __init__(self, canonical_name: str, alias_name: str) -> None:
        self.canonical_name = canonical_name
        self.alias_name = alias_name

    def create_module(self, spec: importlib.machinery.ModuleSpec) -> ModuleType | None:
        return None

    def exec_module(self, module: ModuleType) -> None:
        real_mod = importlib.import_module(self.canonical_name)
        # runpy uses the shared module's canonical spec when the alias is cached.
        spec = real_mod.__spec__
        if (
            spec is not None
            and isinstance(spec.loader, importlib.machinery.SourceFileLoader)
            and not isinstance(spec.loader, _AliasCompatibleSourceLoader)
        ):
            loader = _AliasCompatibleSourceLoader(self.canonical_name, spec.loader.path)
            spec.loader = loader
            real_mod.__loader__ = loader
        sys.modules[self.alias_name] = real_mod
        sys.modules[self.canonical_name] = real_mod

    def get_code(self, fullname: str) -> CodeType | None:
        """Expose canonical code to runpy/python -m without duplicating source files."""
        spec = importlib.util.find_spec(self.canonical_name)
        get_code = getattr(spec.loader, "get_code", None) if spec is not None else None
        if get_code is None:
            raise ImportError(f"Cannot execute module alias {fullname}", name=fullname)
        return get_code(self.canonical_name)


class _ModuleAliasFinder(importlib.abc.MetaPathFinder):
    """MetaPathFinder：拦截 food_agent_v2.<b1..d2> 导入并映射到语义化包名。"""

    def find_spec(
        self,
        fullname: str,
        path: object = None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        if not fullname.startswith("food_agent_v2."):
            return None
        parts = fullname.split(".")
        if len(parts) < 2:
            return None
        subpkg = parts[1]
        if subpkg not in LEGACY_TO_SEMANTIC:
            return None

        canonical_name = ".".join(["food_agent_v2", LEGACY_TO_SEMANTIC[subpkg], *parts[2:]])
        real_spec = importlib.util.find_spec(canonical_name)
        if real_spec is None:
            return None

        is_pkg = real_spec.submodule_search_locations is not None
        spec = importlib.machinery.ModuleSpec(
            fullname,
            _ModuleAliasLoader(canonical_name, fullname),
            origin=real_spec.origin,
            is_package=is_pkg,
        )
        spec.has_location = real_spec.has_location
        if is_pkg and real_spec.submodule_search_locations is not None:
            spec.submodule_search_locations = list(real_spec.submodule_search_locations)
        return spec


def _install_alias_finder() -> None:
    if not any(isinstance(f, _ModuleAliasFinder) for f in sys.meta_path):
        sys.meta_path.insert(0, _ModuleAliasFinder())


_install_alias_finder()


def __getattr__(name: str) -> ModuleType:
    if name in LEGACY_TO_SEMANTIC:
        semantic = LEGACY_TO_SEMANTIC[name]
        mod = importlib.import_module(f"{__name__}.{semantic}")
        sys.modules[f"{__name__}.{name}"] = mod
        globals()[name] = mod
        globals()[semantic] = mod
        return mod
    if name in SEMANTIC_TO_LEGACY:
        legacy = SEMANTIC_TO_LEGACY[name]
        mod = importlib.import_module(f"{__name__}.{name}")
        sys.modules[f"{__name__}.{legacy}"] = mod
        globals()[name] = mod
        globals()[legacy] = mod
        return mod
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
