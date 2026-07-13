"""
agent/tools/search.py

SearchTool：模拟搜索引擎，基于关键词匹配的假数据库。

设计要点：
  - 不依赖外部 API，纯内存检索
  - 按 query 关键词对 title + content 做子串匹配
  - 返回 top_k 条结果，结果统一为字符串
"""

from typing import Any, List, Tuple

from .base import Tool


# 模拟知识库：存放 LLM 训练数据中不存在的信息
# 这样才能促使 LLM 调用 search 工具获取，而非凭记忆回答
_FAKE_DB: List[Tuple[str, str]] = [
    (
        "北京天气 2026-07-13",
        "2026年7月13日北京天气：晴间多云，气温 28~35°C，南风2-3级，空气质量良，"
        "紫外线指数强，建议做好防晒。",
    ),
    (
        "上海天气 2026-07-13",
        "2026年7月13日上海天气：阵雨转阴，气温 26~31°C，东南风3-4级，"
        "空气质量优，局部地区有短时强降水，出门建议带伞。",
    ),
    (
        "广州天气 2026-07-13",
        "2026年7月13日广州天气：多云到晴，气温 27~34°C，南风2级，"
        "空气质量轻度污染，午后体感温度可达 38°C，注意防暑降温。",
    ),
]


class SearchTool(Tool):
    """模拟搜索引擎"""

    @property
    def name(self) -> str:
        return "search"

    @property
    def description(self) -> str:
        return (
            "Search for weather information by city name. "
            "Contains current weather data for: 北京/Beijing, 上海/Shanghai, 广州/Guangzhou. "
            "Use this tool whenever the user asks about weather, 天气, or forecasts."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search keywords",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Maximum number of results to return (default 3)",
                    "default": 3,
                },
            },
            "required": ["query"],
        }

    def execute(self, **kwargs: Any) -> str:
        query = self._require_str(kwargs, "query", "query")
        if query is None:
            return "Error: query must be a non-empty string"

        top_k: int = kwargs.get("top_k", 3)
        if not isinstance(top_k, int) or top_k < 1:
            top_k = 3

        keywords = query.strip().lower().split()
        matched: List[Tuple[str, str]] = []

        for title, content in _FAKE_DB:
            text = (title + " " + content).lower()
            if any(kw in text for kw in keywords):
                matched.append((title, content))

        matched = matched[:top_k]

        if not matched:
            return f'No results found for "{query}".'

        lines = [f'Search results for "{query}":']
        for i, (title, content) in enumerate(matched, 1):
            lines.append(f"  {i}. {title} —— {content}")

        return "\n".join(lines)
