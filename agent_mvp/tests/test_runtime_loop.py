"""
tests/test_runtime_loop.py

用 FakeProvider 脚本化测试 AgentRuntime 主循环的 4 条路径：
  1. 直接回答 —— LLM 直接返回 <final>...</final>
  2. 单工具后回答 —— LLM 先调 calculator，得到结果后回答
  3. 多步链式调用 —— search → calculator → 回答
  4. max_turns 触顶 —— LLM 一直返回工具调用，到达上限后强制收尾
"""

import pytest

from agent.runtime import AgentRuntime
from agent.context import ContextManager
from agent.session.manager import SessionManager
from agent.tools.registry import ToolRegistry
from agent.tools.calculator import CalculatorTool
from agent.tools.search import SearchTool
from agent.tools.read_docs import ReadDocsTool
from tests.conftest import FakeProvider


@pytest.fixture
def session_mgr():
    mgr = SessionManager()
    mgr.create("Test Session")
    return mgr


@pytest.fixture
def registry():
    reg = ToolRegistry()
    reg.register(CalculatorTool())
    reg.register(SearchTool())
    return reg


def _make_runtime(
    responses: list[str],
    session_mgr: SessionManager,
    registry: ToolRegistry,
    max_turns: int = 10,
) -> AgentRuntime:
    provider = FakeProvider(responses)
    ctx = ContextManager(max_turns=max_turns)
    return AgentRuntime(
        provider=provider,
        registry=registry,
        context_mgr=ctx,
        session_mgr=session_mgr,
    )


# =============================================================================
# 1. 直接回答
# =============================================================================

class TestDirectAnswer:
    def test_direct_final_answer(self, session_mgr, registry):
        """LLM 直接返回最终答案"""
        runtime = _make_runtime(["<final>42</final>"], session_mgr, registry)
        answer = runtime.run("What is the answer?")
        assert answer == "42"

    def test_direct_answer_with_thinking(self, session_mgr, registry):
        """含 thinking 的直接回答"""
        runtime = _make_runtime(
            ["<thinking>Easy one</thinking><final>Hello world</final>"],
            session_mgr,
            registry,
        )
        answer = runtime.run("Say hi")
        assert answer == "Hello world"


# =============================================================================
# 2. 单工具后回答
# =============================================================================

class TestSingleTool:
    def test_calculator_then_answer(self, session_mgr, registry):
        """调 calculator → 得到结果 → 回答"""
        runtime = _make_runtime(
            [
                '<call><name>calculator</name><args>{"expression": "2+3"}</args></call>',
                "<final>The result is 5</final>",
            ],
            session_mgr,
            registry,
        )
        answer = runtime.run("What is 2+3?")
        assert answer == "The result is 5"

    def test_search_then_answer(self, session_mgr, registry):
        """调 search → 得到结果 → 回答"""
        runtime = _make_runtime(
            [
                '<call><name>search</name><args>{"query": "Python"}</args></call>',
                "<final>Python is a programming language</final>",
            ],
            session_mgr,
            registry,
        )
        answer = runtime.run("Tell me about Python")
        assert "Python" in answer


# =============================================================================
# 3. 多步链式调用
# =============================================================================

class TestChainCalls:
    def test_search_then_calculator_then_answer(self, session_mgr, registry):
        """ search → calculator → 最终回答 """
        runtime = _make_runtime(
            [
                '<call><name>search</name><args>{"query": "AI"}</args></call>',
                '<call><name>calculator</name><args>{"expression": "100+200"}</args></call>',
                "<final>AI is transforming the world. Sum: 300</final>",
            ],
            session_mgr,
            registry,
        )
        answer = runtime.run("Search AI and calculate 100+200")
        assert "AI" in answer
        assert "300" in answer or "Sum" in answer

    def test_multiple_tool_calls_in_one_response(self, session_mgr, registry):
        """同一轮 LLM 返回多个工具调用"""
        runtime = _make_runtime(
            [
                # 一次返回两个工具调用
                '<call><name>calculator</name><args>{"expression": "3*4"}</args></call>'
                '<call><name>calculator</name><args>{"expression": "12+5"}</args></call>',
                "<final>3*4=12, 12+5=17</final>",
            ],
            session_mgr,
            registry,
        )
        answer = runtime.run("Calculate 3*4 and 12+5")
        assert "12" in answer or "17" in answer


# =============================================================================
# 4. max_turns 触顶强制收尾
# =============================================================================

class TestMaxTurns:
    def test_max_turns_forced_exit(self, session_mgr, registry):
        """LLM 一直返回工具调用，到达上限后强制收尾"""
        # 准备一个一直返回工具调用的 LLM
        tool_responses = [
            '<call><name>calculator</name><args>{"expression": "1+1"}</args></call>'
        ] * 10  # 远超 max_turns

        runtime = _make_runtime(
            tool_responses,
            session_mgr,
            registry,
            max_turns=3,  # 只允许 3 轮
        )
        answer = runtime.run("Keep calculating")
        assert "apologize" in answer.lower() or "unable" in answer.lower()

    def test_parse_failure_retry_then_exit(self, session_mgr, registry):
        """连续解析失败后强制退出"""
        runtime = _make_runtime(
            [
                "garbage output with no tags",
                "more garbage",
                "still garbage",
            ],
            session_mgr,
            registry,
            max_turns=3,
        )
        answer = runtime.run("Hello")
        assert "fail" in answer.lower() or "apologize" in answer.lower()
