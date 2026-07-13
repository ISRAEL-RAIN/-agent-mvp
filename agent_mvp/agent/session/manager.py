"""
agent/session/manager.py

SessionManager：会话管理器。
  - 多 Session 创建 / 切换 / 列表 / 保存
  - 内存缓存 + 自动 JSON 持久化
"""

from typing import Dict, List, Optional

from .session import Session
from .store import SessionStore


class SessionManager:
    """会话管理器"""

    def __init__(self) -> None:
        self._active: Optional[Session] = None
        self._cache: Dict[str, Session] = {}
        self._store = SessionStore()

    # -- 属性 --

    @property
    def active(self) -> Optional[Session]:
        return self._active

    @property
    def active_id(self) -> Optional[str]:
        return self._active.id if self._active else None

    # -- 核心操作 --

    def create(self, title: str = "New Session") -> Session:
        """创建新 session 并设为当前活跃"""
        session = Session(title=title)
        self._cache[session.id] = session
        self._store.save(session)
        self._active = session
        return session

    def switch(self, session_id: str) -> Session:
        """切换到指定 session（缓存未命中则从磁盘加载）"""
        if session_id not in self._cache:
            session = self._store.load(session_id)
            if session is None:
                raise KeyError(f'Session "{session_id}" not found')
            self._cache[session_id] = session
        self._active = self._cache[session_id]
        return self._active

    def save_current(self) -> None:
        """持久化当前活跃 session"""
        if self._active is not None:
            self._store.save(self._active)

    def list_sessions(self) -> List[Session]:
        """返回所有已知 session（缓存 + 磁盘合并），按创建时间降序"""
        # 加载磁盘上缓存未命中的
        for sid in self._store.list_ids():
            if sid not in self._cache:
                session = self._store.load(sid)
                if session is not None:
                    self._cache[sid] = session
        return sorted(
            self._cache.values(),
            key=lambda s: s.created_at,
            reverse=True,
        )
