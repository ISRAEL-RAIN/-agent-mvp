"""
cli.py

REPL 入口 —— 交互式命令行界面。

命令：
  :new [title]    创建新 session
  :list           列出所有 session
  :switch <id>    切换到指定 session
  :exit           退出

普通文本 → 调 runtime.run()
"""

import sys

from agent.llm.factory import create_provider
from agent.tools.registry import ToolRegistry
from agent.tools.calculator import CalculatorTool
from agent.tools.search import SearchTool
from agent.tools.read_docs import ReadDocsTool
from agent.context import ContextManager
from agent.session.manager import SessionManager
from agent.runtime import AgentRuntime


def _build_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(CalculatorTool())
    registry.register(SearchTool())
    registry.register(ReadDocsTool())
    return registry


def _print_banner() -> None:
    print("=" * 50)
    print("  Agent MVP - Minimal Viable Agent")
    print("=" * 50)
    print("Commands:")
    print("  :new [title]      Create new session")
    print("  :list             List all sessions")
    print("  :switch <id>      Switch to a session")
    print("  :exit             Exit")
    print("=" * 50)


def _print_prompt(session_mgr: SessionManager) -> None:
    active = session_mgr.active
    if active:
        print(f"\n[{active.id[:8]}] {active.title}")
    print("> ", end="", flush=True)


def main() -> None:
    # --- 初始化组件 ---
    try:
        provider = create_provider()
    except RuntimeError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        print("Run with a valid .env file or set DEEPSEEK_API_KEY.", file=sys.stderr)
        sys.exit(1)

    registry = _build_registry()
    context_mgr = ContextManager()
    session_mgr = SessionManager()

    runtime = AgentRuntime(
        provider=provider,
        registry=registry,
        context_mgr=context_mgr,
        session_mgr=session_mgr,
    )

    # --- 默认 session ---
    session_mgr.create("Default")

    # --- REPL ---
    _print_banner()

    while True:
        _print_prompt(session_mgr)
        try:
            line = input().strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not line:
            continue

        # 命令处理
        if line.startswith(":"):
            _handle_command(line, session_mgr)
            continue

        # 普通文本 → 调 runtime
        _handle_user_input(line, runtime)


def _handle_command(cmd: str, session_mgr: SessionManager) -> None:
    parts = cmd.split(maxsplit=1)
    command = parts[0].lower()
    arg = parts[1] if len(parts) > 1 else ""

    if command == ":new":
        title = arg if arg else "New Session"
        session = session_mgr.create(title)
        print(f"  Created session [{session.id[:8]}] {session.title}")

    elif command == ":list":
        sessions = session_mgr.list_sessions()
        if not sessions:
            print("  No sessions.")
            return
        print(f"  {'ID':<12} {'Title':<20} {'Turns':<6} Created")
        print("  " + "-" * 50)
        for s in sessions:
            print(f"  {s.id[:8]:<12} {s.title:<20} {s.turn_count:<6} {s.created_at[:19]}")

    elif command == ":switch":
        if not arg:
            print("  Usage: :switch <session_id>")
            return
        try:
            session = session_mgr.switch(arg)
            print(f"  Switched to [{session.id[:8]}] {session.title}")
        except KeyError:
            print(f"  Session '{arg}' not found. Use :list to see available sessions.")

    elif command == ":exit":
        print("  Bye!")
        sys.exit(0)

    else:
        print(f"  Unknown command: {command}. Available: :new, :list, :switch, :exit")


def _handle_user_input(text: str, runtime: AgentRuntime) -> None:
    try:
        answer = runtime.run(text)
        print(f"\n  {answer}")
    except Exception as e:
        print(f"\n  [ERROR] {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
