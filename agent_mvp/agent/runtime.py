"""
agent/runtime.py

AgentRuntime：Agent 主循环。

流程：
  1. 用户输入 → session.append
  2. context.build_messages → 消息列表
  3. 内部循环（max_turns 限制）：
      a. provider.complete → LLM 原始文本
      b. parser.parse → ParsedResponse 列表
      c. 逐项处理：FinalAnswer → 返回；ToolCall → 执行 → 结果写回 session
      d. 无 FinalAnswer → 继续下一轮
  4. 超限则强制收尾
"""

import time
from typing import List, Optional, Tuple

from agent.llm.base import LLMProvider
from agent.tools.registry import ToolRegistry
from agent.context import ContextManager
from agent.session.manager import SessionManager
from agent.parser import parse as parse_response
from agent.models import (
    FinalAnswer,
    ToolCall,
    Thought,
    MalformedOutputError,
)
from agent.logging_setup import get_logger, sanitize

_RETRY_LLM_MAX = 3
_RETRY_PARSE_MAX = 3
_RETRY_BACKOFF = 2.0


# ──────────────────────────────────────────────────────────────
# 辅助类型：_TurnResult = (final_answer | None, should_stop | None)
#   ("答案", None)  → 正常完成
#   (None, None)    → 继续下一轮
#   (None, "parse") → 解析失败需要重试
# ──────────────────────────────────────────────────────────────


class AgentRuntime:
    """Agent 主循环运行时"""

    def __init__(
        self,
        provider: LLMProvider,
        registry: ToolRegistry,
        context_mgr: ContextManager,
        session_mgr: SessionManager,
    ) -> None:
        self._provider = provider
        self._registry = registry
        self._context_mgr = context_mgr
        self._session_mgr = session_mgr
        self._logger = None  # lazy init on first run

    # ══════════════════════════════════════════════════════════
    # 公共入口
    # ══════════════════════════════════════════════════════════

    def run(self, user_input: str) -> str:
        """接收用户输入，驱动 Agent 主循环，返回最终答案。"""
        session = self._session_mgr.active
        if session is None:
            raise RuntimeError("No active session")

        if self._logger is None:
            self._logger = get_logger(session.id)

        session.add_user_message(user_input)
        self._logger.info(f"[Turn {session.turn_count}] User: {sanitize(user_input)}")

        tools_schema = self._registry.list_schemas()
        parse_failures = 0

        for _ in range(self._context_mgr.max_turns):
            # --- 构建上下文并调用 LLM ---
            messages = self._context_mgr.build_messages(session, tools_schema)
            raw_text = self._llm_call_with_retry(messages)
            self._logger.debug(
                f"LLM raw [{len(raw_text)} chars]: {sanitize(raw_text[:300])}"
            )

            # --- 解析（含重试）---
            parsed, parse_failures = self._try_parse(
                raw_text, parse_failures, session
            )
            if parsed is None:
                if parse_failures == -1:  # 超限退出
                    return self._wrap_up(session)
                continue  # 重试中

            # --- 逐项处理 ---
            result = self._dispatch_items(parsed, session)
            if result is not None:
                self._session_mgr.save_current()
                return result

        # 超限收尾
        return self._wrap_up(session)

    # ══════════════════════════════════════════════════════════
    # 子步骤
    # ══════════════════════════════════════════════════════════

    def _try_parse(
        self,
        raw_text: str,
        parse_failures: int,
        session,
    ) -> Tuple[Optional[list], int]:
        """
        尝试解析 LLM 输出。
        成功 → (parsed_list, 0)
        失败未超限 → (None, parse_failures+1)  （调用方应 continue）
        失败超限 → (None, -1)  （调用方应 return）
        """
        try:
            parsed = parse_response(raw_text)
            return parsed, 0
        except MalformedOutputError as e:
            parse_failures += 1
            self._logger.warning(
                f"Parse failed ({parse_failures}/{_RETRY_PARSE_MAX}): {e}"
            )
            if parse_failures >= _RETRY_PARSE_MAX:
                msg = (
                    f"Failed to parse LLM output after "
                    f"{_RETRY_PARSE_MAX} attempts."
                )
                session.add_assistant_message(f"<final>{msg}</final>")
                self._logger.error(msg)
                return None, -1
            return None, parse_failures

    def _dispatch_items(self, parsed: list, session) -> Optional[str]:
        """
        处理一轮解析结果：FinalAnswer → 返回文本；ToolCall → 执行并记录。
        返回 None 表示继续下一轮。
        """
        found_tool = False
        for item in parsed:
            if isinstance(item, FinalAnswer):
                session.add_assistant_message(f"<final>{item.content}</final>")
                self._logger.info(f"Final answer: {item.content[:200]}")
                return item.content

            elif isinstance(item, ToolCall):
                found_tool = True
                result = self._execute_tool(item)
                session.add_tool_result(item.name, result)
                self._logger.info(f"Tool [{item.name}]: {result[:150]}")

            elif isinstance(item, Thought):
                self._logger.debug(f"Thought: {item.content[:200]}")

        if not found_tool:
            self._logger.warning(
                "No FinalAnswer or ToolCall in LLM output, retrying..."
            )
        return None

    def _wrap_up(self, session) -> str:
        """超限或解析失败后的收尾。"""
        msg = (
            f"I apologize, but I was unable to complete your request "
            f"within the maximum allowed turns "
            f"({self._context_mgr.max_turns})."
        )
        session.add_assistant_message(f"<final>{msg}</final>")
        self._logger.warning(f"Max turns exceeded: {msg}")
        self._session_mgr.save_current()
        return msg

    # ══════════════════════════════════════════════════════════
    # 网络 & 工具调用
    # ══════════════════════════════════════════════════════════

    def _llm_call_with_retry(self, messages: List[dict]) -> str:
        """调用 LLM，失败时退避重试。"""
        system = messages[0]["content"]
        history = messages[1:]
        tools_schema = self._registry.list_schemas()

        last_exc: Optional[Exception] = None
        for attempt in range(1, _RETRY_LLM_MAX + 1):
            try:
                return self._provider.complete(
                    system=system,
                    messages=history,
                    tools_schema=tools_schema,
                )
            except (RuntimeError, ConnectionError, TimeoutError) as e:
                last_exc = e
                if attempt < _RETRY_LLM_MAX:
                    wait = _RETRY_BACKOFF * attempt
                    self._logger.warning(
                        f"LLM call failed ({attempt}/{_RETRY_LLM_MAX}): {e}. "
                        f"Retrying in {wait:.0f}s..."
                    )
                    time.sleep(wait)
        raise RuntimeError(
            f"LLM call failed after {_RETRY_LLM_MAX} attempts: {last_exc}"
        )

    def _execute_tool(self, call: ToolCall) -> str:
        """执行工具调用，异常时返回错误信息。"""
        try:
            tool = self._registry.get(call.name)
            return tool.execute(**call.args)
        except KeyError:
            return f"Error: Tool '{call.name}' not found"
        except Exception as e:
            self._logger.exception(f"Tool [{call.name}] execution error")
            return f"Error executing {call.name}: {e}"
