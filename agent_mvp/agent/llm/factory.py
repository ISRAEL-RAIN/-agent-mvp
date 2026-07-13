"""
agent/llm/factory.py

create_provider()：从环境变量读取配置并创建 LLMProvider 实例。
"""

import os

from dotenv import load_dotenv

from .base import LLMProvider
from .deepseek_provider import DeepSeekProvider


def create_provider() -> LLMProvider:
    """
    读取 .env 配置，创建并返回 LLMProvider 实例。

    环境变量：
        DEEPSEEK_API_KEY   — DeepSeek API 密钥
        DEEPSEEK_BASE_URL  — API 端点（默认 https://api.deepseek.com/v1）
        MODEL              — 模型名（默认 deepseek-chat）
    """
    load_dotenv()

    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError(
            "DEEPSEEK_API_KEY not set. "
            "Copy .env.example to .env and fill in your key."
        )

    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    model = os.getenv("MODEL", "deepseek-chat")

    return DeepSeekProvider(api_key=api_key, base_url=base_url, model=model)
