"""
end_to_end_test.py

Step 10: 端到端联调。
用真实 DeepSeek API 验证 4 条路径 + 多窗口 + 持久化。

不会导入任何 CLI 模块，直接组装组件。
"""

import sys
import os

# 确保能找到 agent 模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent.llm.factory import create_provider
from agent.tools.registry import ToolRegistry
from agent.tools.calculator import CalculatorTool
from agent.tools.search import SearchTool
from agent.tools.read_docs import ReadDocsTool
from agent.context import ContextManager
from agent.session.manager import SessionManager
from agent.runtime import AgentRuntime
from agent.session.store import SessionStore


def setup() -> AgentRuntime:
    provider = create_provider()
    registry = ToolRegistry()
    registry.register(CalculatorTool())
    registry.register(SearchTool())
    registry.register(ReadDocsTool())
    ctx = ContextManager()
    sm = SessionManager()
    sm.create("E2E Test")
    return AgentRuntime(
        provider=provider,
        registry=registry,
        context_mgr=ctx,
        session_mgr=sm,
    )


def header(title: str):
    print()
    print("=" * 60)
    print(f"  {title}")
    print("=" * 60)


def main():
    # =====================================================================
    # Test 1: 基础问答
    # =====================================================================
    header("Test 1: 基础问答 — \"What is 25 * 4?\"")
    runtime = setup()
    answer = runtime.run("What is 25 * 4?")
    print(f"  Answer: {answer}")
    assert "100" in answer, f"Expected 100 in answer, got: {answer}"
    print("  ✅ PASS")

    # =====================================================================
    # Test 2: 多轮追问 — 上下文保持
    # =====================================================================
    header("Test 2: 多轮追问 — \"Multiply that by 2\"")
    # 复用上一个 session，追问
    prev_id = runtime._session_mgr.active_id
    answer2 = runtime.run("Multiply that result by 2")
    print(f"  Answer: {answer2}")
    assert "200" in answer2, f"Expected 200 in answer, got: {answer2}"
    assert runtime._session_mgr.active_id == prev_id, "Session should be the same"
    print("  ✅ PASS")

    # =====================================================================
    # Test 3: 工具调用 — 天气搜索（LLM 训练数据中不存在的信息）
    # =====================================================================
    header('Test 3: 工具调用 — "北京今天天气怎么样"')
    runtime2 = setup()
    answer3 = runtime2.run("北京今天天气怎么样")
    print(f"  Answer: {answer3}")
    assert "28~35" in answer3 or "北京" in answer3, f"Expected weather data, got: {answer3}"
    print("  ✅ PASS")

    # =====================================================================
    # Test 4: 多窗口隔离
    # =====================================================================
    header("Test 4: 多窗口隔离")
    sm = runtime._session_mgr
    # 当前在 session A (id=prev_id)
    # 创建 session B 并问一个问题
    session_b = sm.create("Session B")
    runtime_b = AgentRuntime(
        provider=create_provider(),
        registry=setup()._registry,  # 用同样的工具注册表
        context_mgr=ContextManager(),
        session_mgr=sm,
    )
    # runtime_b 自动使用创建的新 session
    answer_b = runtime_b.run("What is 2 + 3?")
    print(f"  Session B answer: {answer_b}")
    assert "5" in answer_b, f"Expected 5, got: {answer_b}"

    # 切回 session A，追问应该基于 A 的历史
    sm.switch(prev_id)
    runtime_a = AgentRuntime(
        provider=create_provider(),
        registry=setup()._registry,
        context_mgr=ContextManager(),
        session_mgr=sm,
    )
    answer_a = runtime_a.run("What was my first question?")
    print(f"  Session A (back): {answer_a}")
    # 应该记得最初的 "What is 25 * 4?"
    assert "25" in answer_a or "4" in answer_a, f"Should remember context, got: {answer_a}"
    print("  ✅ PASS")

    # =====================================================================
    # Test 5: 持久化 — 保存后加载
    # =====================================================================
    header("Test 5: 持久化 — save → load")
    store = SessionStore()
    # 保存所有 session
    sm.save_current()
    for s in sm.list_sessions():
        store.save(s)
    # 从磁盘加载
    loaded = store.load(prev_id)
    assert loaded is not None, f"Session {prev_id} should exist on disk"
    assert loaded.turn_count > 0, "Should have turns"
    print(f"  Loaded session {loaded.id[:8]}: {loaded.turn_count} turns, {len(loaded.messages)} messages")
    print("  ✅ PASS")

    # =====================================================================
    # All passed
    # =====================================================================
    print()
    print("=" * 60)
    print("  🎉 ALL END-TO-END TESTS PASSED!")
    print("=" * 60)
    print()
    print("Trace logs written to logs/trace_*.log")


if __name__ == "__main__":
    main()
