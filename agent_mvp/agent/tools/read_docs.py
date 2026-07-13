"""
agent/tools/read_docs.py

ReadDocsTool：读取 docs/ 目录下的本地文档文件。

设计要点：
  - 用 os.path.realpath() 解析绝对路径 + startswith() 校验，防止路径穿越攻击
  - 只允许读取 docs/ 目录下的文件
  - 返回值统一为字符串
"""

import os
from typing import Any

from .base import Tool


_DOCS_DIR = os.path.realpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "docs")
)


class ReadDocsTool(Tool):
    """读取 docs/ 下的本地文档"""

    @property
    def name(self) -> str:
        return "read_docs"

    @property
    def description(self) -> str:
        return "Read a documentation file from the docs/ directory."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to the file under docs/, e.g. 'sample.txt'",
                }
            },
            "required": ["path"],
        }

    def execute(self, **kwargs: Any) -> str:
        raw_path = self._require_str(kwargs, "path", "path")
        if raw_path is None:
            return "Error: path must be a non-empty string"

        # 路径穿越防御：解析绝对路径后校验是否仍在 docs/ 下
        full_path = os.path.realpath(os.path.join(_DOCS_DIR, raw_path))
        if not full_path.startswith(_DOCS_DIR):
            return f"Error: Path traversal denied ({raw_path})"

        if not os.path.isfile(full_path):
            return f"Error: File not found ({raw_path})"

        try:
            with open(full_path, encoding="utf-8") as f:
                return f.read()
        except OSError as e:
            return f"Error reading file: {e}"
