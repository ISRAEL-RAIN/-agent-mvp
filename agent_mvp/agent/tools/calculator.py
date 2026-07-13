"""
agent/tools/calculator.py

CalculatorTool：基于 ast.parse 白名单的安全数学求值器。

设计要点：
  - 拒绝 eval()：用 ast.parse + 白名单节点遍历，杜绝任意代码执行
  - 只允许：数字字面量（int/float）、四则运算、幂、取模、正负号
  - 返回值统一为字符串，方便拼入对话消息
"""

import ast
import operator
from typing import Any

from .base import Tool


# 白名单：ast 节点类型 → Python 运算符实现
_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}

_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_ALLOWED_CONST_TYPES = (int, float)


class CalculatorTool(Tool):
    """安全数学求值工具"""

    @property
    def name(self) -> str:
        return "calculator"

    @property
    def description(self) -> str:
        return "Evaluate a mathematical expression and return the numeric result. Supports +, -, *, /, **, //, %, and parentheses."

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Mathematical expression to evaluate, e.g. '(2 + 3) * 4'",
                }
            },
            "required": ["expression"],
        }

    def execute(self, **kwargs: Any) -> str:
        expression = self._require_str(kwargs, "expression", "expression")
        if expression is None:
            return "Error: expression must be a non-empty string"
        expression: str = expression

        try:
            tree = ast.parse(expression.strip(), mode="eval")
            result = self._eval_node(tree.body)
            return str(result)
        except (SyntaxError, ValueError, ArithmeticError) as e:
            return f"Error: {e}"

    def _eval_node(self, node: ast.AST):
        """递归求值，只放行白名单节点"""
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, _ALLOWED_CONST_TYPES):
                raise ValueError(f"Unsupported constant type: {type(node.value).__name__}")
            return node.value

        if isinstance(node, ast.BinOp):
            op_type = type(node.op)
            if op_type not in _BIN_OPS:
                raise ValueError(f"Unsupported binary operator: {op_type.__name__}")
            left = self._eval_node(node.left)
            right = self._eval_node(node.right)
            return _BIN_OPS[op_type](left, right)

        if isinstance(node, ast.UnaryOp):
            op_type = type(node.op)
            if op_type not in _UNARY_OPS:
                raise ValueError(f"Unsupported unary operator: {op_type.__name__}")
            operand = self._eval_node(node.operand)
            return _UNARY_OPS[op_type](operand)

        raise ValueError(f"Unsupported syntax node: {type(node).__name__}")
