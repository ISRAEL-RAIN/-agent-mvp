"""
agent/context.py

ContextManager：构建 LLM 调用时的完整上下文。

职责：
  1. 拼装 system prompt（角色说明 + 工具调用格式规则 + 工具 Schema）
  2. 从历史消息中剥离 <thinking> 标签（省 token、避免干扰模型决策）
  3. 最大轮次检测：触顶时注入强制收尾提示
  4. 滑窗压缩：消息超阈值时保留最近 K 条，用摘要占位符替换前文

设计要点：
  - 思考过程不进 context（只进 trace 日志），见 CLAUDE.md 设计要点#2
  - 压缩不做 LLM 语义摘要，只做滑窗截断 —— 见"够了线"
"""

import re
from typing import List, Optional

from .session.session import Session

# =============================================================================
# 常量
# =============================================================================

MAX_TURNS = 10
"""超过此轮次后注入强制收尾提示，不再允许工具调用"""

WINDOW_SIZE = 15
"""历史消息条数阈值；超过时触发滑窗压缩"""

SYSTEM_PROMPT = """You are a helpful AI assistant that MUST use tools to answer user questions whenever a relevant tool is available.

## Output Format (MANDATORY)

You MUST wrap your responses in the appropriate tags. Every single response must contain at least one of these tags:

- <thinking>Your reasoning here</thinking> — your internal reasoning (optional)
- <call><name>tool_name</name><args>{"param": "value"}</args></call> — to invoke a tool. IMPORTANT: the content inside <args> MUST be a valid JSON object (double quotes only), NOT XML tags.
- <final>Your answer here</final> — your final answer to the user

## Tool Usage Rules

1. When the user asks for information, facts, data, or knowledge, use the "search" tool FIRST before answering. Do NOT answer from your own knowledge.
2. When the user asks for a calculation, use the "calculator" tool FIRST.
3. Call tools proactively — do not apologize for lacking information when you have a tool that can help.
4. After receiving tool results, synthesize them and provide a final answer using <final>.</final>
5. NEVER provide a final answer without using <final> tags. Your output MUST be parseable."""

_FORCED_WRAP_PROMPT = (
    "You have reached the maximum number of turns ({MAX_TURNS}). "
    "You MUST provide your final answer now using <final>...</final>. "
    "Do NOT call any tools."
)

_THINKING_RE = re.compile(r"<thinking>.*?</thinking>", re.DOTALL)

_SUMMARY_PLACEHOLDER = (
    "Earlier conversation context has been compressed. "
    "Continue based on the remaining messages below."
)


# =============================================================================
# 内部工具函数
# =============================================================================

def _strip_thinking(text: str) -> str:
    """移除文本中的 <thinking> 标签及其内容"""
    return _THINKING_RE.sub("", text).strip()


def _build_tool_schema_text(schemas: List[dict]) -> str:
    """将工具 Schema 列表渲染为 human-readable 文本"""
    lines = ["\nAvailable tools:"]
    for s in schemas:
        import json
        params = json.dumps(s.get("parameters", {}), ensure_ascii=False)
        lines.append(f"  - {s['name']}: {s['description']}")
        lines.append(f"    Parameters: {params}")
    lines.append(
        '\nTo invoke a tool, use:\n'
        '  <call><name>tool_name</name><args>{"key": "value"}</args></call>\n'
        'The <args> content MUST be a valid JSON object with double quotes only.'
    )
    return "\n".join(lines)


def _build_history(session_messages: List) -> List[dict]:
    """
    从 Session 消息列表构建 LLM 历史消息。
    对 assistant 消息剥离 <thinking> 标签。
    """
    history: List[dict] = []
    for msg in session_messages:
        if msg.role == "assistant":
            content = _strip_thinking(msg.content)
            if not content:
                continue  # 纯思考消息跳过
            history.append({"role": "assistant", "content": content})
        else:
            history.append({"role": msg.role, "content": msg.content})
    return history


def _compress_history(history: List[dict], window: int) -> List[dict]:
    """
    滑窗压缩：保留最近 window 条，前置一条摘要占位。
    """
    kept = history[-window:]
    kept.insert(0, {"role": "system", "content": _SUMMARY_PLACEHOLDER})
    return kept


# =============================================================================
# ContextManager
# =============================================================================

class ContextManager:
    """上下文管理器"""

    def __init__(
        self,
        max_turns: int = MAX_TURNS,
        window_size: int = WINDOW_SIZE,
    ) -> None:
        self.max_turns = max_turns
        self.window_size = window_size

    def build_messages(
        self,
        session: Session,
        tools_schema: Optional[List[dict]] = None,
    ) -> List[dict]:
        """
        为 LLM 调用构建完整的消息列表。

        Args:
            session: 当前 Session。
            tools_schema: 工具 Schema 列表（来自 ToolRegistry.list_schemas()）。

        Returns:
            list[dict]: 每条包含 role 和 content 的消息列表。
        """
        # 1. System prompt
        system = SYSTEM_PROMPT
        if tools_schema:
            system += _build_tool_schema_text(tools_schema)
        messages: List[dict] = [{"role": "system", "content": system}]

        # 2. 最大轮次检测
        if session.turn_count >= self.max_turns:
            messages.append({"role": "system", "content": _FORCED_WRAP_PROMPT})
            # 仍附上最近几轮历史，让 LLM 能参考上下文收尾
            history = _build_history(session.messages)
            if history:
                recent = history[-min(6, len(history)):]
                messages.extend(recent)
            return messages

        # 3. 构建历史（剥离 thinking）
        history = _build_history(session.messages)

        # 4. 滑窗压缩
        if len(history) > self.window_size:
            history = _compress_history(history, self.window_size)

        messages.extend(history)
        return messages
