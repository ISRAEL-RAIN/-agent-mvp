"""
tests/test_parser.py

覆盖场景：
  1. 纯最终答案
  2. 单工具调用
  3. 多工具调用（同一轮返回多个 <call>）
  4. 含 thinking + 最终答案
  5. thinking + 工具 + 最终答案（顺序保持）
  6. 畸形输出抛 MalformedOutputError
  7. 空输入抛异常
  8. args 非 JSON 抛异常
"""

import pytest
from agent.parser import parse
from agent.models import FinalAnswer, ToolCall, Thought, MalformedOutputError


class TestParser:

    def test_final_answer_only(self):
        """纯文本最终答案"""
        result = parse("<final>Hello, world!</final>")
        assert len(result) == 1
        assert isinstance(result[0], FinalAnswer)
        assert result[0].content == "Hello, world!"

    def test_single_tool_call(self):
        """单个工具调用"""
        result = parse('<call><name>calculator</name><args>{"expression": "2+3"}</args></call>')
        assert len(result) == 1
        assert isinstance(result[0], ToolCall)
        assert result[0].name == "calculator"
        assert result[0].args == {"expression": "2+3"}

    def test_multiple_tool_calls(self):
        """同一轮多个工具调用"""
        text = (
            '<call><name>calculator</name><args>{"expression": "2+3"}</args></call>'
            '<call><name>search</name><args>{"query": "weather", "top_k": 1}</args></call>'
        )
        result = parse(text)
        assert len(result) == 2
        assert all(isinstance(r, ToolCall) for r in result)
        assert result[0].name == "calculator"
        assert result[0].args == {"expression": "2+3"}
        assert result[1].name == "search"
        assert result[1].args == {"query": "weather", "top_k": 1}

    def test_thinking_then_final(self):
        """思考过程 + 最终答案"""
        text = (
            "<thinking>The user is asking a simple arithmetic question.</thinking>"
            "<final>The answer is 5.</final>"
        )
        result = parse(text)
        assert len(result) == 2
        assert isinstance(result[0], Thought)
        assert isinstance(result[1], FinalAnswer)
        assert "arithmetic" in result[0].content
        assert result[1].content == "The answer is 5."

    def test_thinking_tool_thinking_final(self):
        """thinking → 工具 → thinking → 最终答案（顺序保持）"""
        text = (
            "<thinking>I need to calculate first.</thinking>"
            '<call><name>calculator</name><args>{"expression": "3*4"}</args></call>'
            "<thinking>Got 12, now I can answer.</thinking>"
            "<final>The result is 12.</final>"
        )
        result = parse(text)
        assert len(result) == 4
        assert isinstance(result[0], Thought)
        assert isinstance(result[1], ToolCall)
        assert isinstance(result[2], Thought)
        assert isinstance(result[3], FinalAnswer)
        assert result[0].content == "I need to calculate first."
        assert result[1].name == "calculator"
        assert result[2].content == "Got 12, now I can answer."
        assert result[3].content == "The result is 12."

    def test_malformed_output_raises(self):
        """不可识别文本抛异常"""
        with pytest.raises(MalformedOutputError):
            parse("This is just plain text with no tags.")

    def test_empty_input_raises(self):
        """空字符串抛异常"""
        with pytest.raises(MalformedOutputError):
            parse("")

    def test_whitespace_only_raises(self):
        """纯空白字符抛异常"""
        with pytest.raises(MalformedOutputError):
            parse("   \n  \t  ")

    def test_invalid_json_args_raises(self):
        """不可修复的畸形 JSON 抛异常"""
        with pytest.raises(MalformedOutputError):
            parse('<call><name>calc</name><args>{!!!bad!!!}</args></call>')

    def test_args_not_dict_raises(self):
        """工具参数不是 JSON object 抛异常"""
        with pytest.raises(MalformedOutputError):
            parse('<call><name>calc</name><args>"string_value"</args></call>')

    def test_single_quoted_json_args(self):
        """单引号 JSON 应被修复"""
        result = parse("<call><name>search</name><args>{'query': 'Python'}</args></call>")
        assert len(result) == 1
        assert isinstance(result[0], ToolCall)
        assert result[0].args == {"query": "Python"}

    def test_trailing_comma_json_args(self):
        """尾部逗号应被修复"""
        result = parse('<call><name>calc</name><args>{"a": 1, "b": 2,}</args></call>')
        assert isinstance(result[0], ToolCall)
        assert result[0].args == {"a": 1, "b": 2}

    def test_python_literal_json_args(self):
        """Python 字面量 True/False/None 应被转换"""
        result = parse('<call><name>search</name><args>{"flag": True, "val": None}</args></call>')
        assert isinstance(result[0], ToolCall)
        assert result[0].args == {"flag": True, "val": None}

    def test_unquoted_keys_json_args(self):
        """未加引号的键名应被修复"""
        result = parse('<call><name>calc</name><args>{x: 1, y: 2}</args></call>')
        assert isinstance(result[0], ToolCall)
        assert result[0].args == {"x": 1, "y": 2}

    def test_tool_call_with_extra_whitespace(self):
        """标签内的空白容忍"""
        result = parse(
            '  <call>  <name>  calculator  </name>  <args>  {"x": 1}  </args>  </call>  '
        )
        assert len(result) == 1
        assert isinstance(result[0], ToolCall)
        assert result[0].name == "calculator"
        assert result[0].args == {"x": 1}
