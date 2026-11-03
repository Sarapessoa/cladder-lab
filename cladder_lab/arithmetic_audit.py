"""Auditoria conservadora de igualdades numéricas literais; não julga causalidade."""

import ast
import re
from fractions import Fraction


NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
EQUALITY = re.compile(rf"\s*([\d.\s+*/()\-]+)\s*=\s*({NUMBER})\s*")


def numeric_value(expression):
    if len(expression) > 500:
        raise ValueError("Expression too long")
    tree = ast.parse(expression.strip(), mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 128:
        raise ValueError("Expression too complex")

    def evaluate(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Fraction(ast.get_source_segment(expression.strip(), node))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
        raise ValueError("Unsupported expression")

    return evaluate(tree.body)


def audit_reasoning(reasoning):
    checked, unsupported, flags = 0, 0, []
    for field, text in (reasoning or {}).items():
        for line in text.splitlines():
            match = EQUALITY.fullmatch(line)
            if not match:
                unsupported += "=" in line
                continue
            try:
                actual, stated = numeric_value(match[1]), Fraction(match[2])
            except (SyntaxError, ValueError, ZeroDivisionError, OverflowError):
                unsupported += 1
                continue
            checked += 1
            decimals = len(match[2].split(".", 1)[1]) if "." in match[2] else 0
            tolerance = Fraction(1, 2 * 10 ** decimals) if decimals else Fraction(0)
            if abs(actual - stated) > tolerance:
                flags.append({"field": field, "line": line, "computed_exact": str(actual),
                              "stated_exact": str(stated), "rounding_tolerance": str(tolerance),
                              "status": "literal_arithmetic_mismatch_candidate"})
    return {"checked_literal_equalities": checked, "unsupported_equalities": unsupported, "flags": flags}
