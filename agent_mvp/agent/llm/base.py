"""
agent/llm/base.py

LLMProvider 抽象接口：统一所有 LLM 后端的调用方式。
"""

from abc import ABC, abstractmethod
from typing import List


class LLMProvider(ABC):
    """LLM 调用抽象接口"""

    @abstractmethod
    def complete(
        self,
        system: str,
        messages: List[dict],
        tools_schema: List[dict],
    ) -> str:
        """
        调用 LLM 并返回纯文本响应。

        Args:
            system: system prompt 文本。
            messages: 历史消息列表 [{"role": "...", "content": "..."}, ...]。
            tools_schema: 工具 Schema 列表（拼入 system prompt）。

        Returns:
            LLM 返回的纯文本。
        """
        ...
