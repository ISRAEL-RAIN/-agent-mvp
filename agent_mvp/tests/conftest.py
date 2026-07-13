"""
tests/conftest.py

共享 Fixtures：
  - FakeProvider：脚本化 LLM Provider，按顺序吐出预设响应文本
"""

from typing import List

from agent.llm.base import LLMProvider


class FakeProvider(LLMProvider):
    """
    测试用虚假 LLM Provider。
    构造时传入响应文本列表，每次 complete() 顺序返回一条。

    Example:
        provider = FakeProvider([
            '<call><name>calculator</name><args>{"expression": "2+3"}</args></call>',
            '<final>5</final>',
        ])
        r1 = provider.complete("", [], [])  # 返回第一条
        r2 = provider.complete("", [], [])  # 返回第二条
    """

    def __init__(self, responses: List[str]) -> None:
        self.responses = responses
        self.idx = 0

    def complete(
        self,
        system: str = "",
        messages: List[dict] | None = None,
        tools_schema: List[dict] | None = None,
    ) -> str:
        if self.idx >= len(self.responses):
            raise RuntimeError(
                f"FakeProvider exhausted: {len(self.responses)} responses consumed, "
                f"but complete() called again"
            )
        resp = self.responses[self.idx]
        self.idx += 1
        return resp
