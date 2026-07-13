"""
agent/tools/registry.py

ToolRegistry：工具注册中心 —— 注册、查找、批量导出 Schema。
"""

from typing import List

from .base import Tool


class ToolRegistry:
    """工具注册中心"""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """注册一个工具实例"""
        if tool.name in self._tools:
            raise ValueError(f'Tool "{tool.name}" is already registered')
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        """按名称获取工具，不存在则抛 KeyError"""
        if name not in self._tools:
            raise KeyError(f'Tool "{name}" not found in registry')
        return self._tools[name]

    def list_schemas(self) -> List[dict]:
        """导出所有工具的 {name, description, parameters} 列表，供拼入 system prompt"""
        return [
            {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
            }
            for t in self._tools.values()
        ]

    @property
    def tool_names(self) -> List[str]:
        return list(self._tools.keys())
