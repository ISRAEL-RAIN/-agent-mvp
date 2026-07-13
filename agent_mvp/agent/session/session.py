"""
agent/session/session.py

Session 数据类：一个对话 session 的生命周期数据。
"""

import uuid
from datetime import datetime, timezone
from typing import List

from pydantic import BaseModel, Field

from agent.models import Message


class Session(BaseModel):
    """一个对话会话"""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str = "New Session"
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    messages: List[Message] = Field(default_factory=list)
    turn_count: int = 0  # 用户轮次数（用于 max_turns 检查）

    def add_user_message(self, content: str) -> None:
        self.messages.append(Message(role="user", content=content))
        self.turn_count += 1

    def add_assistant_message(self, content: str) -> None:
        self.messages.append(Message(role="assistant", content=content))

    def add_tool_result(self, tool_name: str, result: str) -> None:
        """工具执行结果回写入 session（用 user 角色，因走纯文本协议而非原生 function calling）"""
        self.messages.append(Message(role="user", content=f"[Tool result: {tool_name}]\n{result}"))
