"""
agent/models.py

pydantic 数据模型定义。
Message / ToolCall / FinalAnswer / Thought 构成 Agent 内部的数据流转单元。
"""

from pydantic import BaseModel
from typing import Union


class Message(BaseModel):
    """单条对话消息"""
    role: str  # "user" | "assistant" | "tool" | "system"
    content: str


class ToolCall(BaseModel):
    """工具调用：名称 + JSON 参数字典"""
    name: str
    args: dict


class Thought(BaseModel):
    """LLM 的思考过程（仅进 trace 日志，不进 context）"""
    content: str


class FinalAnswer(BaseModel):
    """LLM 返回的最终答案"""
    content: str


# 解析后的响应可以是 Thinking / ToolCall / FinalAnswer 之一
ParsedResponse = Union[Thought, ToolCall, FinalAnswer]


class MalformedOutputError(Exception):
    """LLM 输出无法解析时抛出的异常"""
    pass
