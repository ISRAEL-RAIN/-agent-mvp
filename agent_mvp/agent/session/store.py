"""
agent/session/store.py

SessionStore：Session 的 JSON 文件持久化。
  - 保存到 sessions/<id>.json
  - 支持 save / load / list_ids
"""

import json
import os
from typing import List, Optional

from .session import Session


_SESSIONS_DIR = os.path.realpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "sessions")
)


class SessionStore:
    """JSON 文件持久化存储"""

    def _path(self, session_id: str) -> str:
        return os.path.join(_SESSIONS_DIR, f"{session_id}.json")

    def save(self, session: Session) -> None:
        os.makedirs(_SESSIONS_DIR, exist_ok=True)
        with open(self._path(session.id), "w", encoding="utf-8") as f:
            f.write(session.model_dump_json(indent=2, ensure_ascii=False))

    def load(self, session_id: str) -> Optional[Session]:
        path = self._path(session_id)
        if not os.path.isfile(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return Session(**data)

    def list_ids(self) -> List[str]:
        """列出所有已持久化的 session ID（按修改时间降序）"""
        if not os.path.isdir(_SESSIONS_DIR):
            return []
        files = [
            f
            for f in os.listdir(_SESSIONS_DIR)
            if f.endswith(".json")
        ]
        # 按 mtime 降序排列
        files.sort(
            key=lambda f: os.path.getmtime(os.path.join(_SESSIONS_DIR, f)),
            reverse=True,
        )
        return [f.removesuffix(".json") for f in files]

    def delete(self, session_id: str) -> bool:
        """删除持久化文件"""
        path = self._path(session_id)
        if os.path.isfile(path):
            os.remove(path)
            return True
        return False
