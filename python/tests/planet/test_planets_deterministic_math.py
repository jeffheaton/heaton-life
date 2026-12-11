"""Planets takes every transcendental from spec/detmath.md (spec/planets.md, "Replay and
numerical agreement"). The platform's math library differs in the last bit between
macOS, Linux and Windows, and Planets amplifies one bit into a different history, so a
`math.exp`, a NumPy ufunc or a float `**` anywhere in the package is a parity bug."""

import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2] / "src" / "heaton_life" / "planet"
PLATFORM = {
    "exp", "expm1", "exp2", "log", "log2", "log10", "log1p", "pow", "sin", "cos", "tan",
    "asin", "acos", "atan", "atan2", "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "cbrt", "hypot", "dist", "erf", "erfc", "gamma", "lgamma",
}  # fmt: skip
NUMPY = PLATFORM | {"power", "float_power", "arcsin", "arccos", "arctan", "arctan2"}


def _integer_literal(node: ast.expr) -> bool:
    if isinstance(node, ast.UnaryOp):
        return _integer_literal(node.operand)
    return isinstance(node, ast.Constant) and type(node.value) is int


def _platform_math(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    detmath_names = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "heaton_life.core.detmath"
        for alias in node.names
    }
    found = []
    for node in ast.walk(tree):
        where = f"{path.relative_to(PACKAGE)}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            module, name = node.value.id, node.attr
            if module == "math" and name in PLATFORM or module in ("np", "numpy") and name in NUMPY:
                found.append(f"{where} {module}.{name}")
        elif isinstance(node, ast.ImportFrom) and node.module in ("math", "numpy", "cmath"):
            found += [f"{where} from {node.module} import {a.name}" for a in node.names
                      if a.name in NUMPY]  # fmt: skip
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            if not (_integer_literal(node.left) and _integer_literal(node.right)):
                found.append(f"{where} {ast.unparse(node)}")
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Pow):
            found.append(f"{where} {ast.unparse(node)}")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "pow"
            and "pow" not in detmath_names
        ):
            found.append(f"{where} builtin pow")
    return found


def test_planets_uses_no_platform_transcendentals() -> None:
    files = sorted(PACKAGE.rglob("*.py"))
    assert len(files) > 50
    found = [hit for path in files for hit in _platform_math(path)]
    assert found == []


def test_the_scan_sees_what_it_forbids(tmp_path: Path) -> None:
    global PACKAGE
    sample = tmp_path / "sample.py"
    sample.write_text(
        "import math\nimport numpy as np\nfrom math import exp\n"
        "a = math.exp(1.0)\nb = np.power(2.0, 0.5)\nc = 2.0 ** 0.5\nd = pow(3.0, 0.5)\n"
        "e = 2 ** 63\nf = math.sqrt(2.0)\n",
        encoding="utf-8",
    )
    saved, PACKAGE = PACKAGE, tmp_path
    try:
        hits = _platform_math(sample)
    finally:
        PACKAGE = saved
    assert sorted(hit.split(" ", 1)[1] for hit in hits) == [
        "2.0 ** 0.5", "builtin pow", "from math import exp", "math.exp", "np.power",
    ]  # fmt: skip
