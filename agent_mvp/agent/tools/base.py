"""
agent/tools/base.py

Tool 抽象基类：所有工具的统一接口。
"""

from abc import ABC, abstractmethod
from typing import Any


class Tool(ABC):
    """工具抽象基类"""

    @property
    @abstractmethod
    def name(self) -> str:
        """工具唯一标识名"""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """工具描述（供 LLM 理解用途）"""
        ...

    @property
    @abstractmethod
    def parameters(self) -> dict:
        """参数 JSON Schema（供 LLM 生成合法参数）"""
        ...

    @abstractmethod
    def execute(self, **kwargs: Any) -> str:
        """执行工具，返回文本结果"""
        ...

    # ------------------------------------------------------------------
    # 工具辅助方法
    # ------------------------------------------------------------------

    @staticmethod
    def _require_str(kwargs: dict, key: str, label: str) -> str | None:
        """从 kwargs 中提取并校验必填字符串参数。校验失败返回 None。"""
        val = kwargs.get(key, "")
        if not isinstance(val, str) or not val.strip():
            return None
        return val
