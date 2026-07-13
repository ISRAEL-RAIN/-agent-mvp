"""
tests/test_context.py

覆盖：
  1. 基础：system prompt + 历史正确拼装
  2. Thinking 剥离：assistant 消息中的 <thinking> 被移除
  3. 纯 thinking 消息被跳过
  4. 最大轮次触顶注入强制收尾提示 + 仍携带历史
  5. 滑窗压缩：超过阈值时截断 + 摘要占位
  6. 有/无工具 Schema 时 system prompt 差异
"""

import pytest

from agent.session.session import Session
from agent.context import ContextManager, MAX_TURNS, WINDOW_SIZE


class TestContextManager:
    ctx = ContextManager()

    def _make_session(self, user_msgs: int = 1) -> Session:
        """创建包含指定轮数的简单 session"""
        s = Session(title="Test")
        for _ in range(user_msgs):
            s.add_user_message("Hello")
            s.add_assistant_message("<final>Hi</final>")
        return s

    # =========================================================
    # 基础拼装
    # =========================================================

    def test_basic_assembly(self):
        """system prompt + 用户消息 + assistant 回复"""
        s = Session(title="Test")
        s.add_user_message("What is 2+3?")
        s.add_assistant_message("<thinking>Easy</thinking><final>5</final>")

        msgs = self.ctx.build_messages(s)
        assert len(msgs) >= 2  # system + 至少一条历史
        assert msgs[0]["role"] == "system"
        # 历史消息出现
        roles = [m["role"] for m in msgs]
        assert "user" in roles
        assert "assistant" in roles

    def test_system_prompt_contains_tool_rules(self):
        """system prompt 包含工具调用规则说明"""
        s = Session()
        s.add_user_message("test")
        msgs = self.ctx.build_messages(s)
        content = msgs[0]["content"]
        assert "<call>" in content
        assert "<final>" in content
        assert "<thinking>" in content

    def test_tool_schemas_in_system_prompt(self):
        """传入 tools_schema 时追加到 system prompt"""
        s = Session()
        s.add_user_message("test")
        schemas = [
            {
                "name": "calculator",
                "description": "Do math",
                "parameters": {"type": "object"},
            }
        ]
        msgs = self.ctx.build_messages(s, tools_schema=schemas)
        content = msgs[0]["content"]
        assert "calculator" in content
        assert "Do math" in content

    # =========================================================
    # Thinking 剥离
    # =========================================================

    def test_thinking_stripped_from_assistant(self):
        """assistant 消息中的 <thinking> 被移除"""
        s = Session(title="Test")
        s.add_user_message("What is 2+3?")
        s.add_assistant_message("<thinking>Let me calculate</thinking><final>5</final>")

        msgs = self.ctx.build_messages(s)
        # 找到 assistant 消息
        assistant_msgs = [m for m in msgs if m["role"] == "assistant"]
        assert len(assistant_msgs) > 0
        content = assistant_msgs[0]["content"]
        assert "thinking" not in content.lower() or "<thinking>" not in content
        assert "Let me calculate" not in content
        assert "<final>5</final>" in content

    def test_pure_thinking_message_skipped(self):
        """纯 thinking（无 final/call）的 assistant 消息被完全跳过"""
        s = Session(title="Test")
        s.add_user_message("hello")
        s.add_assistant_message("<thinking>Just thinking, nothing else</thinking>")
        s.add_user_message("still there?")
        s.add_assistant_message("<final>Yes</final>")

        msgs = self.ctx.build_messages(s)
        assistant_msgs = [m for m in msgs if m["role"] == "assistant"]
        # 只有第二条 assistant 消息保留（跳过纯 thinking）
        assert len(assistant_msgs) == 1
        assert "<final>Yes</final>" in assistant_msgs[0]["content"]

    # =========================================================
    # 最大轮次
    # =========================================================

    def test_max_turns_triggers_wrap_prompt(self):
        """turn_count >= MAX_TURNS 时注入强制收尾提示"""
        s = Session(title="Test")
        for _ in range(MAX_TURNS):
            s.add_user_message("hello")
            s.add_assistant_message("<final>ok</final>")

        msgs = self.ctx.build_messages(s)
        sys_msgs = [m for m in msgs if m["role"] == "system"]
        # 应有强制收尾提示
        wrap_sys = sys_msgs[-1] if len(sys_msgs) > 1 else sys_msgs[0]
        assert "maximum number of turns" in wrap_sys["content"].lower()
        assert "final answer" in wrap_sys["content"].lower()

    def test_max_turns_still_includes_history(self):
        """触顶时仍附上最近历史"""
        s = Session(title="Test")
        for _ in range(MAX_TURNS):
            s.add_user_message("hello")
            s.add_assistant_message("<final>ok</final>")

        msgs = self.ctx.build_messages(s)
        assert any(m["role"] == "user" for m in msgs)
        assert any(m["role"] == "assistant" for m in msgs)

    def test_below_max_turns_normal_flow(self):
        """未触顶时正常工作"""
        s = Session(title="Test")
        s.add_user_message("hi")
        s.add_assistant_message("<final>hello</final>")

        msgs = self.ctx.build_messages(s)
        sys_msgs = [m for m in msgs if m["role"] == "system"]
        # 只有一个 system（无强制收尾）
        assert len(sys_msgs) == 1

    # =========================================================
    # 滑窗压缩
    # =========================================================

    def test_sliding_window_compression(self):
        """消息超过 WINDOW_SIZE 条时触发压缩"""
        ctx = ContextManager(max_turns=999)  # 关闭 max_turns 干扰
        s = Session(title="Test")
        # 产生大量轮次（每个轮次产生 2 条消息）
        turns_needed = WINDOW_SIZE + 5  # 远超阈值
        for i in range(turns_needed):
            s.add_user_message(f"msg {i}")
            s.add_assistant_message(f"<final>reply {i}</final>")

        msgs = ctx.build_messages(s)
        # 历史消息（非 system）应 <= WINDOW_SIZE + 1（占位符）
        non_system = [m for m in msgs if m["role"] != "system"]
        assert len(non_system) <= WINDOW_SIZE + 1

    def test_compression_has_summary_placeholder(self):
        """压缩后在开头插入摘要占位符"""
        ctx = ContextManager(max_turns=999)
        s = Session(title="Test")
        for i in range(WINDOW_SIZE + 3):
            s.add_user_message(f"msg {i}")
            s.add_assistant_message(f"<final>reply {i}</final>")

        msgs = ctx.build_messages(s)
        # 摘要占位符是 role="system" 的第二条
        sys_msgs = [m for m in msgs if m["role"] == "system"]
        assert len(sys_msgs) >= 2, "应有至少 2 条 system 消息（原始 + 摘要占位）"
        placeholder = sys_msgs[1]["content"]
        assert "compressed" in placeholder.lower() or "continue" in placeholder.lower()

    def test_below_window_no_compression(self):
        """消息未超阈值时不做压缩"""
        s = Session(title="Test")
        for i in range(3):
            s.add_user_message(f"msg {i}")
            s.add_assistant_message(f"<final>reply {i}</final>")

        msgs = self.ctx.build_messages(s)
        sys_msgs = [m for m in msgs if m["role"] == "system"]
        # 没有额外的摘要占位 system 消息
        assert len(sys_msgs) == 1
