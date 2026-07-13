"""
agent/parser.py

将 LLM 返回的纯文本解析为结构化的 ParsedResponse 列表。
使用自定义标签格式，不依赖厂商 function calling。

标签格式：
  <thinking>...</thinking>     — 思考过程（不进 context）
  <call><name>X</name><args>JSON</args></call>  — 工具调用
  <final>...</final>           — 最终答案

设计要点：
  - 用正则按文本出现顺序提取所有标签（顺序无关）
  - args 必须为合法 JSON object
  - 解析失败抛 MalformedOutputError
"""

import ast
import json
import re
from typing import List

from .models import ParsedResponse, ToolCall, FinalAnswer, Thought, MalformedOutputError


# 按文本出现顺序匹配所有标签，用命名组区分类型
_TAG_PATTERN = re.compile(
    r'<thinking>(?P<thinking>.*?)</thinking>'
    r'|<call>\s*<name>(?P<tool_name>.*?)</name>\s*<args>(?P<tool_args>.*?)</args>\s*</call>'
    r'|<final>(?P<final>.*?)</final>',
    re.DOTALL,
)


def _repair_json(raw: str) -> str:
    """
    尝试修复 LLM 生成的不标准 JSON：
      - 单引号 → 双引号
      - 字面量 True/False/None → true/false/null
      - 移除尾部逗号
      - 未加引号的键名
    """
    s = raw.strip()

    # 如果已是合法 JSON，直接返回
    try:
        json.loads(s)
        return s
    except json.JSONDecodeError:
        pass

    # 1. 将 Python 字面量替换为 JSON 字面量
    s = re.sub(r'\bTrue\b', 'true', s)
    s = re.sub(r'\bFalse\b', 'false', s)
    s = re.sub(r'\bNone\b', 'null', s)

    # 2. 移除注释风格的尾部逗号（,} → }  ,] → ]）
    s = re.sub(r',\s*}', '}', s)
    s = re.sub(r',\s*]', ']', s)

    # 3. 尝试将单引号替换为双引号（不破坏转义内的内容）
    #    策略：将未被反斜杠转义的单引号替换为双引号
    def _replace_single_quotes(text: str) -> str:
        result = []
        prev = ""
        for ch in text:
            if ch == "'" and prev != "\\":
                result.append('"')
            else:
                result.append(ch)
            prev = ch
        return "".join(result)

    s = _replace_single_quotes(s)

    # 4. 给未加引号的键名加引号（简单启发式：字母开头的单词后跟冒号）
    s = re.sub(r'(\s*)(\w+)(\s*:\s*)', r'\1"\2"\3', s)

    return s


def _try_load_json(raw: str) -> dict:
    """尝试解析 JSON，带修复功能。失败抛 MalformedOutputError。"""
    # 第一次尝试
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # 修复后重试
    repaired = _repair_json(raw)
    try:
        return json.loads(repaired)
    except json.JSONDecodeError:
        pass

    # 最后尝试 ast.literal_eval（处理 Python dict 字面量）
    try:
        result = ast.literal_eval(raw)
        if isinstance(result, dict):
            return result
    except (SyntaxError, ValueError):
        pass

    raise MalformedOutputError(
        f"Tool call args not valid JSON (even after repair): {raw[:80]!r}..."
    )


def _build_parsed_response(match: re.Match) -> ParsedResponse:
    """根据匹配结果构建对应的 ParsedResponse 实例"""
    if tag := match.group("thinking"):
        return Thought(content=tag.strip())

    if tag := match.group("tool_name"):
        args_str = match.group("tool_args").strip()
        try:
            args = _try_load_json(args_str)
        except MalformedOutputError:
            # 对空/无效 args 尝试空字典兜底
            if not args_str:
                args = {}
            else:
                raise
        if not isinstance(args, dict):
            raise MalformedOutputError(
                f"Tool call args must be a JSON object, got {type(args).__name__}"
            )
        return ToolCall(name=tag.strip(), args=args)

    if tag := match.group("final"):
        return FinalAnswer(content=tag.strip())

    # 理论上不会走到这里
    raise MalformedOutputError("Unrecognized tag pattern")


def parse(text: str) -> List[ParsedResponse]:
    """
    解析 LLM 输出文本，按出现顺序返回 ParsedResponse 列表。

    Raises:
        MalformedOutputError: 文本不含任何可识别标签、或 args 格式错误。
    """
    if not text or not text.strip():
        raise MalformedOutputError("Empty LLM output")

    result: List[ParsedResponse] = [_build_parsed_response(m) for m in _TAG_PATTERN.finditer(text)]

    if not result:
        raise MalformedOutputError(
            f"No recognized pattern (<thinking>/<call>/<final>) in LLM output: {text[:120]!r}..."
        )

    return result
