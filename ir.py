"""Stage 4: Three-Address Code (TAC) IR Generator & Peephole/Constant-Folding Optimizer."""
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Tuple

@dataclass
class Quadruple:
    op: str
    arg1: Optional[str] = None
    arg2: Optional[str] = None
    result: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "op": self.op,
            "arg1": self.arg1 if self.arg1 is not None else "",
            "arg2": self.arg2 if self.arg2 is not None else "",
            "result": self.result if self.result is not None else "",
            "tac": self.to_tac(),
        }

    def to_tac(self) -> str:
        if self.op == "LABEL":
            return f"{self.result}:"
        if self.op == "FUNC_BEGIN":
            return f"func begin {self.result}"
        if self.op == "FUNC_END":
            return f"func end {self.result}"
        if self.op == "ASSIGN":
            return f"    {self.result} = {self.arg1}"
        if self.op == "UNARY":
            return f"    {self.result} = {self.arg1}{self.arg2}"
        if self.op == "ARR_LOAD":
            return f"    {self.result} = {self.arg1}[{self.arg2}]"
        if self.op == "ARR_STORE":
            return f"    {self.result}[{self.arg1}] = {self.arg2}"
        if self.op == "JMP":
            return f"    goto {self.result}"
        if self.op == "JZ":
            return f"    ifFalse {self.arg1} goto {self.result}"
        if self.op == "JNZ":
            return f"    ifTrue {self.arg1} goto {self.result}"
        if self.op == "PARAM":
            return f"    param {self.arg1}"
        if self.op == "CALL":
            return f"    {self.result} = call {self.arg1}, {self.arg2}"
        if self.op == "PRINT":
            return f"    print {self.arg1}"
        if self.op == "RET":
            return f"    return {self.arg1 or ''}".rstrip()
        return f"    {self.result} = {self.arg1} {self.op} {self.arg2}"


class IRGenerator:
    """Translates the AST into linear Three-Address Code (Quadruples)."""

    def __init__(self):
        self.quads: List[Quadruple] = []
        self.temp_count = 0
        self.label_count = 0
        self.loop_stack: List[Tuple[str, str]] = []

    def _new_temp(self) -> str:
        name = f"t{self.temp_count}"
        self.temp_count += 1
        return name

    def _new_label(self, prefix: str = "L") -> str:
        name = f"{prefix}{self.label_count}"
        self.label_count += 1
        return name

    def _emit(self, op: str, arg1: Optional[str] = None, arg2: Optional[str] = None, result: Optional[str] = None):
        self.quads.append(Quadruple(op, arg1, arg2, result))

    def generate(self, ast: Dict[str, Any]) -> List[Quadruple]:
        for node in ast.get("body", []):
            self._gen_stmt(node)
        return self.quads

    def _gen_stmt(self, node: Optional[Dict[str, Any]]):
        if not node:
            return
        kind = node["kind"]

        if kind == "DeclList":
            for d in node["declarations"]:
                self._gen_stmt(d)
        elif kind == "VarDecl":
            if node.get("init"):
                rhs = self._gen_expr(node["init"])
                self._emit("ASSIGN", rhs, None, node["name"])
            else:
                self._emit("ASSIGN", "0", None, node["name"])
        elif kind == "ArrayDecl":
            for idx, item in enumerate(node.get("init", [])):
                val = self._gen_expr(item)
                self._emit("ARR_STORE", str(idx), val, node["name"])
        elif kind == "FunctionDecl":
            self._emit("FUNC_BEGIN", None, None, node["name"])
            for stmt in node["body"]["statements"]:
                self._gen_stmt(stmt)
            self._emit("FUNC_END", None, None, node["name"])
        elif kind == "Block":
            for stmt in node["statements"]:
                self._gen_stmt(stmt)
        elif kind == "IfStmt":
            cond = self._gen_expr(node["condition"])
            else_lbl = self._new_label("L_else_")
            end_lbl = self._new_label("L_endif_")
            if node.get("elseBranch"):
                self._emit("JZ", cond, None, else_lbl)
                self._gen_stmt(node["thenBranch"])
                self._emit("JMP", None, None, end_lbl)
                self._emit("LABEL", None, None, else_lbl)
                self._gen_stmt(node["elseBranch"])
                self._emit("LABEL", None, None, end_lbl)
            else:
                self._emit("JZ", cond, None, end_lbl)
                self._gen_stmt(node["thenBranch"])
                self._emit("LABEL", None, None, end_lbl)
        elif kind == "WhileStmt":
            start_lbl = self._new_label("L_while_")
            end_lbl = self._new_label("L_endwhile_")
            self.loop_stack.append((start_lbl, end_lbl))
            self._emit("LABEL", None, None, start_lbl)
            cond = self._gen_expr(node["condition"])
            self._emit("JZ", cond, None, end_lbl)
            self._gen_stmt(node["body"])
            self._emit("JMP", None, None, start_lbl)
            self._emit("LABEL", None, None, end_lbl)
            self.loop_stack.pop()
        elif kind == "DoWhileStmt":
            start_lbl = self._new_label("L_dowhile_")
            end_lbl = self._new_label("L_enddo_")
            self.loop_stack.append((start_lbl, end_lbl))
            self._emit("LABEL", None, None, start_lbl)
            self._gen_stmt(node["body"])
            cond = self._gen_expr(node["condition"])
            self._emit("JNZ", cond, None, start_lbl)
            self._emit("LABEL", None, None, end_lbl)
            self.loop_stack.pop()
        elif kind == "ForStmt":
            start_lbl = self._new_label("L_for_")
            step_lbl = self._new_label("L_forstep_")
            end_lbl = self._new_label("L_endfor_")
            if node.get("init"):
                if node["init"]["kind"] in ("VarDecl", "DeclList"):
                    self._gen_stmt(node["init"])
                else:
                    self._gen_expr(node["init"])
            self.loop_stack.append((step_lbl, end_lbl))
            self._emit("LABEL", None, None, start_lbl)
            if node.get("condition"):
                cond = self._gen_expr(node["condition"])
                self._emit("JZ", cond, None, end_lbl)
            self._gen_stmt(node["body"])
            self._emit("LABEL", None, None, step_lbl)
            if node.get("update"):
                self._gen_expr(node["update"])
            self._emit("JMP", None, None, start_lbl)
            self._emit("LABEL", None, None, end_lbl)
            self.loop_stack.pop()
        elif kind == "BreakStmt":
            if self.loop_stack:
                self._emit("JMP", None, None, self.loop_stack[-1][1])
        elif kind == "ContinueStmt":
            if self.loop_stack:
                self._emit("JMP", None, None, self.loop_stack[-1][0])
        elif kind == "ReturnStmt":
            val = self._gen_expr(node["argument"]) if node.get("argument") else None
            self._emit("RET", val, None, None)
        elif kind == "PrintStmt":
            for arg in node["args"]:
                val = self._gen_expr(arg)
                self._emit("PRINT", val, None, None)
        elif kind == "ExprStmt":
            self._gen_expr(node["expression"])

    def _gen_expr(self, node: Dict[str, Any]) -> str:
        kind = node["kind"]
        if kind == "Literal":
            if node["dataType"] == "string":
                return f'"{node["value"]}"'
            return str(node["value"])
        if kind == "Identifier":
            return node["name"]
        if kind == "ArrayAccess":
            arr_name = node["array"]["name"] if node["array"]["kind"] == "Identifier" else self._gen_expr(node["array"])
            idx = self._gen_expr(node["index"])
            tmp = self._new_temp()
            self._emit("ARR_LOAD", arr_name, idx, tmp)
            return tmp
        if kind == "AssignExpr":
            rhs = self._gen_expr(node["value"])
            target = node["target"]
            if target["kind"] == "Identifier":
                self._emit("ASSIGN", rhs, None, target["name"])
                return target["name"]
            if target["kind"] == "ArrayAccess":
                arr_name = target["array"]["name"]
                idx = self._gen_expr(target["index"])
                self._emit("ARR_STORE", idx, rhs, arr_name)
                return rhs
        if kind == "UnaryExpr":
            operand = self._gen_expr(node["operand"])
            tmp = self._new_temp()
            self._emit("UNARY", node["operator"], operand, tmp)
            return tmp
        if kind == "BinaryExpr":
            left = self._gen_expr(node["left"])
            right = self._gen_expr(node["right"])
            tmp = self._new_temp()
            self._emit(node["operator"], left, right, tmp)
            return tmp
        if kind == "CallExpr":
            arg_vals = [self._gen_expr(a) for a in node["args"]]
            for av in arg_vals:
                self._emit("PARAM", av, None, None)
            tmp = self._new_temp()
            self._emit("CALL", node["callee"], str(len(arg_vals)), tmp)
            return tmp
        return "0"


class IROptimizer:
    """Performs Constant Folding, Algebraic Simplification, and Dead Temporary Elimination."""

    def _is_num(self, val: Optional[str]) -> bool:
        if val is None:
            return False
        try:
            float(val)
            return True
        except ValueError:
            return False

    def optimize(self, quads: List[Quadruple]) -> Tuple[List[Quadruple], Dict[str, int]]:
        folded_count = 0
        constants: Dict[str, str] = {}
        stage1: List[Quadruple] = []

        for q in quads:
            # Reset constant propagation across labels, jumps, or function boundaries
            if q.op in ("LABEL", "JMP", "JZ", "JNZ", "FUNC_BEGIN", "FUNC_END", "CALL"):
                constants.clear()
                stage1.append(q)
                continue

            arg1 = constants.get(q.arg1, q.arg1) if q.arg1 and q.arg1.startswith("t") else q.arg1
            arg2 = constants.get(q.arg2, q.arg2) if q.arg2 and q.arg2.startswith("t") else q.arg2

            # Constant folding on binary ops
            if q.op in ("+", "-", "*", "/", "%", "<", "<=", ">", ">=", "==", "!=") and self._is_num(arg1) and self._is_num(arg2):
                n1 = float(arg1) if "." in str(arg1) else int(arg1)
                n2 = float(arg2) if "." in str(arg2) else int(arg2)
                val = None
                if q.op == "+": val = n1 + n2
                elif q.op == "-": val = n1 - n2
                elif q.op == "*": val = n1 * n2
                elif q.op == "/" and n2 != 0:
                    val = n1 // n2 if isinstance(n1, int) and isinstance(n2, int) else n1 / n2
                elif q.op == "%" and n2 != 0 and isinstance(n1, int) and isinstance(n2, int):
                    val = n1 % n2
                elif q.op == "<": val = int(n1 < n2)
                elif q.op == "<=": val = int(n1 <= n2)
                elif q.op == ">": val = int(n1 > n2)
                elif q.op == ">=": val = int(n1 >= n2)
                elif q.op == "==": val = int(n1 == n2)
                elif q.op == "!=": val = int(n1 != n2)
                if val is not None:
                    folded_count += 1
                    sval = str(val)
                    if q.result and q.result.startswith("t"):
                        constants[q.result] = sval
                    stage1.append(Quadruple("ASSIGN", sval, None, q.result))
                    continue

            # Algebraic identities
            if q.op == "+" and arg2 == "0":
                folded_count += 1
                stage1.append(Quadruple("ASSIGN", arg1, None, q.result))
                continue
            if q.op == "*" and arg2 == "1":
                folded_count += 1
                stage1.append(Quadruple("ASSIGN", arg1, None, q.result))
                continue
            if q.op == "*" and (arg1 == "0" or arg2 == "0"):
                folded_count += 1
                stage1.append(Quadruple("ASSIGN", "0", None, q.result))
                continue

            if q.op == "ASSIGN" and self._is_num(arg1) and q.result and q.result.startswith("t"):
                constants[q.result] = str(arg1)

            stage1.append(Quadruple(q.op, arg1, arg2, q.result))

        # Dead temporary elimination: remove ASSIGN to tX if tX is never referenced
        used_temps = set()
        for q in stage1:
            if q.arg1 and q.arg1.startswith("t"):
                used_temps.add(q.arg1)
            if q.arg2 and q.arg2.startswith("t"):
                used_temps.add(q.arg2)

        final_quads = []
        removed_count = 0
        for q in stage1:
            if q.op == "ASSIGN" and q.result and q.result.startswith("t") and q.result not in used_temps:
                removed_count += 1
                continue
            final_quads.append(q)

        return final_quads, {"folded": folded_count, "removed": removed_count}
