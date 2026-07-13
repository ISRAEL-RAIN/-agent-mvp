"""
tests/test_tools.py

覆盖：
  1. Calculator —— 基本运算 / 复合运算 / 顺序优先级 / 拒绝危险语法 / 非法表达式
  2. Search —— 关键词匹配 / top_k 限制 / 无匹配 / 空参数
  3. ReadDocs —— 正常读文件 / 路径穿越拦截 / 文件不存在
  4. Registry —— 注册 / 获取 / 查重 / list_schemas
"""

import pytest

from agent.tools.calculator import CalculatorTool
from agent.tools.search import SearchTool
from agent.tools.read_docs import ReadDocsTool
from agent.tools.registry import ToolRegistry
from agent.tools.base import Tool


# =============================================================================
# Calculator
# =============================================================================

class TestCalculator:
    cal = CalculatorTool()

    def test_add(self):
        assert self.cal.execute(expression="2+3") == "5"

    def test_subtract(self):
        assert self.cal.execute(expression="10-4") == "6"

    def test_multiply(self):
        assert self.cal.execute(expression="3*7") == "21"

    def test_divide(self):
        assert self.cal.execute(expression="15/3") == "5.0"

    def test_float_division(self):
        assert self.cal.execute(expression="7/2") == "3.5"

    def test_power(self):
        assert self.cal.execute(expression="2**10") == "1024"

    def test_floor_div(self):
        assert self.cal.execute(expression="7//2") == "3"

    def test_modulo(self):
        assert self.cal.execute(expression="10%3") == "1"

    def test_negation(self):
        assert self.cal.execute(expression="-5+3") == "-2"

    def test_complex_expression(self):
        assert self.cal.execute(expression="(2+3)*4") == "20"

    def test_precedence(self):
        assert self.cal.execute(expression="2+3*4") == "14"

    def test_nested_parentheses(self):
        assert self.cal.execute(expression="((2+3)*2)") == "10"

    def test_reject_name(self):
        """拒绝变量/函数名（不是数字表达式）"""
        result = self.cal.execute(expression="__import__('os')")
        assert result.startswith("Error:")

    def test_reject_string_literal(self):
        """拒绝字符串字面量"""
        result = self.cal.execute(expression="'hello'")
        assert result.startswith("Error:")

    def test_reject_list(self):
        """拒绝列表语法"""
        result = self.cal.execute(expression="[1,2,3]")
        assert result.startswith("Error:")

    def test_empty_expression(self):
        result = self.cal.execute(expression="")
        assert result.startswith("Error:")

    def test_invalid_syntax(self):
        result = self.cal.execute(expression="2+*3")
        assert result.startswith("Error:")

    def test_division_by_zero(self):
        result = self.cal.execute(expression="1/0")
        assert result == "Error: division by zero"


# =============================================================================
# Search
# =============================================================================

class TestSearch:
    search = SearchTool()

    def test_find_by_city(self):
        result = self.search.execute(query="北京")
        assert "北京" in result
        assert "28~35" in result or "2026-07-13" in result

    def test_top_k_limits(self):
        result = self.search.execute(query="天气", top_k=1)
        lines = result.strip().split("\n")
        # 第一行是标题，后面最多 1 条
        assert len(lines) <= 2

    def test_no_match(self):
        result = self.search.execute(query="xyznonexistent123")
        assert "No results found" in result

    def test_empty_query(self):
        result = self.search.execute(query="")
        assert result.startswith("Error:")

    def test_invalid_top_k(self):
        """无效 top_k 应默认 fallback"""
        result = self.search.execute(query="天气", top_k=-1)
        assert "天气" in result


# =============================================================================
# ReadDocs
# =============================================================================

class TestReadDocs:
    docs = ReadDocsTool()

    def test_read_existing_file(self):
        """正常读取 docs/sample.txt"""
        result = self.docs.execute(path="sample.txt")
        assert "Agent MVP" in result

    def test_path_traversal_denied(self):
        """.. 穿越应被拦截"""
        result = self.docs.execute(path="../requirements.txt")
        assert "denied" in result.lower() or "Error" in result

    def test_path_traversal_abs(self):
        """绝对路径穿越应被拦截"""
        result = self.docs.execute(path="C:\\Windows\\win.ini")
        assert "denied" in result.lower() or "Error" in result

    def test_file_not_found(self):
        result = self.docs.execute(path="nonexistent.txt")
        assert "not found" in result.lower() or "Error" in result

    def test_empty_path(self):
        result = self.docs.execute(path="")
        assert result.startswith("Error:")


# =============================================================================
# Registry
# =============================================================================

class TestRegistry:
    reg = ToolRegistry()
    cal = CalculatorTool()
    search = SearchTool()

    def setup_method(self):
        """每个测试前重置 registry"""
        self.reg = ToolRegistry()

    def test_register_and_get(self):
        self.reg.register(self.cal)
        assert self.reg.get("calculator") is self.cal

    def test_duplicate_register_raises(self):
        self.reg.register(self.cal)
        with pytest.raises(ValueError, match="already registered"):
            self.reg.register(self.cal)

    def test_get_nonexistent_raises(self):
        with pytest.raises(KeyError):
            self.reg.get("nonexistent")

    def test_list_schemas(self):
        self.reg.register(self.cal)
        self.reg.register(self.search)
        schemas = self.reg.list_schemas()
        names = {s["name"] for s in schemas}
        assert names == {"calculator", "search"}
        for s in schemas:
            assert "description" in s
            assert "parameters" in s
            assert "type" in s["parameters"]
