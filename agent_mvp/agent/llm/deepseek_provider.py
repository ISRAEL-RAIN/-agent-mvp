"""
agent/llm/deepseek_provider.py

DeepSeekProvider：通过 OpenAI 兼容 SDK 调用 DeepSeek API。
  - 使用 openai.OpenAI 客户端，仅改 base_url
  - 纯文本模式（不 use 原生 function calling）
  - tools_schema 已由 ContextManager 拼入 system prompt，provider 不再重复处理
  - 超时：连接 10s + 读取 60s
  - API 错误抛 RuntimeError 供上层退避重试
"""

from typing import List

from openai import OpenAI, APIError

from .base import LLMProvider


class DeepSeekProvider(LLMProvider):
    """DeepSeek LLM 调用实现"""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com/v1",
        model: str = "deepseek-chat",
    ) -> None:
        self._client = OpenAI(api_key=api_key, base_url=base_url, timeout=(10, 60))
        self._model = model

    def complete(
        self,
        system: str,
        messages: List[dict],
        tools_schema: List[dict] | None = None,
    ) -> str:
        """
        调用 DeepSeek API。

        Args:
            system: system prompt（已包含工具 Schema，由 ContextManager 构建）。
            messages: 历史消息列表。
            tools_schema: 保留以兼容接口，但不再使用（已并入 system）。
        """
        try:
            resp = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system},
                    *messages,
                ],
                stream=False,
            )
        except APIError as e:
            raise RuntimeError(f"DeepSeek API call failed: {e}") from e

        content = resp.choices[0].message.content
        if content is None:
            raise RuntimeError("DeepSeek returned empty response")

        return content
