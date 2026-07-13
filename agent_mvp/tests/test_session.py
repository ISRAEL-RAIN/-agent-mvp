"""
tests/test_session.py

覆盖：
  1. Session 创建、消息添加、turn_count 递增
  2. 两 Session 消息隔离（互不污染）
  3. save → load 持久化和恢复
  4. SessionManager 创建 / 切换 / 列表
  5. store.list_ids 排序
"""

import os
import shutil
import tempfile

import pytest

from agent.session.session import Session
from agent.session.store import SessionStore
from agent.session.manager import SessionManager
from agent.models import Message


# =============================================================================
# Session 数据类
# =============================================================================

class TestSession:
    def test_create_session(self):
        s = Session(title="Test")
        assert s.title == "Test"
        assert s.turn_count == 0
        assert s.messages == []
        assert s.id is not None

    def test_add_user_message(self):
        s = Session()
        s.add_user_message("Hello")
        assert len(s.messages) == 1
        assert s.messages[0].role == "user"
        assert s.messages[0].content == "Hello"
        assert s.turn_count == 1

    def test_add_assistant_message(self):
        s = Session()
        s.add_assistant_message("Hi there")
        assert len(s.messages) == 1
        assert s.messages[0].role == "assistant"
        # assistant 消息不计入 turn_count
        assert s.turn_count == 0

    def test_add_tool_result(self):
        s = Session()
        s.add_tool_result("calculator", "5")
        assert len(s.messages) == 1
        assert s.messages[0].role == "user"  # 纯文本协议下 user 角色承载工具结果

    def test_two_sessions_message_isolation(self):
        """两个 Session 的消息互不干扰"""
        s1 = Session()
        s2 = Session()
        s1.add_user_message("Hello from s1")
        s2.add_user_message("Hello from s2")
        assert len(s1.messages) == 1
        assert len(s2.messages) == 1
        assert s1.messages[0].content == "Hello from s1"
        assert s2.messages[0].content == "Hello from s2"

    def test_turn_count_tracks_user_messages_only(self):
        s = Session()
        s.add_user_message("A")  # turn 1
        s.add_assistant_message("response")
        s.add_user_message("B")  # turn 2
        s.add_tool_result("search", "result")
        s.add_user_message("C")  # turn 3
        assert s.turn_count == 3
        assert len(s.messages) == 5


# =============================================================================
# SessionStore 持久化
# =============================================================================

class TestSessionStore:
    store = SessionStore()

    def setup_method(self):
        import agent.session.store as store_mod
        self._store_mod = store_mod
        self._tmpdir = tempfile.mkdtemp()
        self._orig_dir = store_mod._SESSIONS_DIR
        store_mod._SESSIONS_DIR = os.path.join(self._tmpdir, "sessions")

    def teardown_method(self):
        self._store_mod._SESSIONS_DIR = self._orig_dir
        shutil.rmtree(self._tmpdir)

    def test_save_and_load(self):
        s = Session(title="Test Session")
        s.add_user_message("Hello")
        s.add_assistant_message("Hi")

        self.store.save(s)
        loaded = self.store.load(s.id)

        assert loaded is not None
        assert loaded.id == s.id
        assert loaded.title == "Test Session"
        assert loaded.turn_count == 1
        assert len(loaded.messages) == 2
        assert loaded.messages[0].content == "Hello"

    def test_load_nonexistent(self):
        loaded = self.store.load("nonexistent-id")
        assert loaded is None

    def test_save_load_history_continuity(self):
        """save → 继续添加消息 → save → load 应包含全部历史"""
        s = Session(title="Continuous")
        s.add_user_message("First turn")
        s.add_assistant_message("First response")
        self.store.save(s)

        # 加载后继续对话
        loaded = self.store.load(s.id)
        assert loaded is not None
        loaded.add_user_message("Second turn")
        loaded.add_assistant_message("Second response")
        self.store.save(loaded)

        # 重新加载验证连续性
        reloaded = self.store.load(s.id)
        assert reloaded is not None
        assert reloaded.turn_count == 2
        assert len(reloaded.messages) == 4
        assert reloaded.messages[2].content == "Second turn"

    def test_list_ids(self):
        s1 = Session(title="First")
        s2 = Session(title="Second")
        self.store.save(s1)
        self.store.save(s2)
        ids = self.store.list_ids()
        assert s1.id in ids
        assert s2.id in ids

    def test_delete(self):
        s = Session()
        self.store.save(s)
        assert self.store.load(s.id) is not None
        self.store.delete(s.id)
        assert self.store.load(s.id) is None


# =============================================================================
# SessionManager
# =============================================================================

class TestSessionManager:
    mgr = SessionManager()

    def setup_method(self):
        self.mgr = SessionManager()

    def test_create_session_sets_active(self):
        s = self.mgr.create("My Session")
        assert self.mgr.active is not None
        assert self.mgr.active.id == s.id
        assert s.title == "My Session"

    def test_create_and_switch(self):
        s1 = self.mgr.create("First")
        s2 = self.mgr.create("Second")
        # 最新创建的是 active
        assert self.mgr.active.id == s2.id

        # 切回第一个
        switched = self.mgr.switch(s1.id)
        assert switched.id == s1.id
        assert self.mgr.active.id == s1.id

    def test_switch_nonexistent_raises(self):
        with pytest.raises(KeyError):
            self.mgr.switch("nonexistent")

    def test_list_sessions(self):
        self.mgr.create("Alpha")
        self.mgr.create("Beta")
        sessions = self.mgr.list_sessions()
        assert len(sessions) >= 2
        # 按时间降序，Beta 应该在 Alpha 前面
        assert sessions[0].title == "Beta"
        assert sessions[1].title == "Alpha"

    def test_save_current(self):
        s = self.mgr.create("Save Test")
        s.add_user_message("test")
        # save_current 不应抛异常
        self.mgr.save_current()
        # 验证磁盘上存在
        store = SessionStore()
        loaded = store.load(s.id)
        assert loaded is not None
        assert loaded.turn_count == 1
