"""Stage 6: Tiny-C Virtual Machine & Step-Trace Interpreter."""
from typing import Dict, Any, List, Optional

class ReturnSignal(Exception):
    def __init__(self, value: Any):
        self.value = value

class BreakSignal(Exception):
    pass

class ContinueSignal(Exception):
    pass

class VirtualMachine:
    """Executes the Tiny-C AST with full trace snapshots for the interactive debugger."""

    def __init__(self, ast: Dict[str, Any], stdin_text: str = '', max_steps: int = 25000):
        self.stdin_text = stdin_text
        self.ast = ast
        self.max_steps = max_steps
        self.steps = 0
        self.stdout: List[str] = []
        self.trace: List[Dict[str, Any]] = []
        self.functions: Dict[str, Dict[str, Any]] = {}
        self.global_env: Dict[str, Any] = {}
        self.call_stack: List[Dict[str, Any]] = []

    def _record_step(self, line: int, desc: str):
        self.steps += 1
        if self.steps > self.max_steps:
            raise RuntimeError(f"Execution exceeded maximum step limit ({self.max_steps}) — possible infinite loop.")
        if len(self.trace) < 400:
            active_env = self.call_stack[-1]["locals"] if self.call_stack else self.global_env
            snapshot_vars = {k: (list(v) if isinstance(v, list) else v) for k, v in active_env.items()}
            self.trace.append({
                "step": self.steps,
                "line": line,
                "description": desc,
                "frame": self.call_stack[-1]["name"] if self.call_stack else "global",
                "locals": snapshot_vars,
                "stdout": "".join(self.stdout),
            })

    def _current_env(self) -> Dict[str, Any]:
        return self.call_stack[-1]["locals"] if self.call_stack else self.global_env

    def _get_var(self, name: str) -> Any:
        if self.call_stack and name in self.call_stack[-1]["locals"]:
            return self.call_stack[-1]["locals"][name]
        if name in self.global_env:
            return self.global_env[name]
        return 0

    def _set_var(self, name: str, val: Any):
        if self.call_stack and name in self.call_stack[-1]["locals"]:
            self.call_stack[-1]["locals"][name] = val
        elif name in self.global_env and not self.call_stack:
            self.global_env[name] = val
        elif self.call_stack:
            self.call_stack[-1]["locals"][name] = val
        else:
            self.global_env[name] = val

    def run(self) -> Dict[str, Any]:
        exit_code = 0
        error_msg = None
        try:
            for node in self.ast.get("body", []):
                if node["kind"] == "FunctionDecl":
                    self.functions[node["name"]] = node
                else:
                    self._exec_stmt(node)

            if "main" in self.functions:
                res = self._call_function("main", [], self.functions["main"]["line"])
                exit_code = int(res) if isinstance(res, (int, float)) else 0
        except Exception as exc:
            error_msg = str(exc)
            exit_code = 1

        return {
            "output": "".join(self.stdout),
            "exitCode": exit_code,
            "stepsExecuted": self.steps,
            "error": error_msg,
            "trace": self.trace,
        }

    def _call_function(self, name: str, args: List[Any], call_line: int) -> Any:
        if name not in self.functions:
            raise RuntimeError(f"Undefined function '{name}' at line {call_line}")
        fn = self.functions[name]
        local_scope: Dict[str, Any] = {}
        for param, arg_val in zip(fn["params"], args):
            local_scope[param["name"]] = arg_val
        self.call_stack.append({"name": name, "locals": local_scope, "line": call_line})
        self._record_step(fn["line"], f"Enter {name}({', '.join(map(str, args))})")
        ret_val = 0
        try:
            self._exec_stmt(fn["body"])
        except ReturnSignal as ret:
            ret_val = ret.value
        finally:
            self.call_stack.pop()
        return ret_val

    def _exec_stmt(self, node: Optional[Dict[str, Any]]):
        if not node:
            return
        kind = node["kind"]

        if kind == "DeclList":
            for d in node["declarations"]:
                self._exec_stmt(d)
        elif kind == "VarDecl":
            val = self._eval_expr(node["init"]) if node.get("init") else 0
            if node["dataType"] == "int" and isinstance(val, float):
                val = int(val)
            self._current_env()[node["name"]] = val
            self._record_step(node["line"], f"{node['dataType']} {node['name']} = {val}")
        elif kind == "ArrayDecl":
            arr = [0] * node["size"]
            for i, expr in enumerate(node.get("init", [])):
                if i < node["size"]:
                    arr[i] = self._eval_expr(expr)
            self._current_env()[node["name"]] = arr
            self._record_step(node["line"], f"{node['dataType']} {node['name']}[{node['size']}] initialized")
        elif kind == "Block":
            for s in node["statements"]:
                self._exec_stmt(s)
        elif kind == "IfStmt":
            cond = self._eval_expr(node["condition"])
            self._record_step(node["line"], f"if ({cond}) -> {'true' if cond else 'false'}")
            if cond:
                self._exec_stmt(node["thenBranch"])
            elif node.get("elseBranch"):
                self._exec_stmt(node["elseBranch"])
        elif kind == "WhileStmt":
            while True:
                cond = self._eval_expr(node["condition"])
                self._record_step(node["line"], f"while ({cond})")
                if not cond:
                    break
                try:
                    self._exec_stmt(node["body"])
                except ContinueSignal:
                    continue
                except BreakSignal:
                    break
        elif kind == "DoWhileStmt":
            while True:
                try:
                    self._exec_stmt(node["body"])
                except ContinueSignal:
                    pass
                except BreakSignal:
                    break
                cond = self._eval_expr(node["condition"])
                self._record_step(node["line"], f"do-while ({cond})")
                if not cond:
                    break
        elif kind == "ForStmt":
            if node.get("init"):
                if node["init"]["kind"] in ("VarDecl", "DeclList"):
                    self._exec_stmt(node["init"])
                else:
                    self._eval_expr(node["init"])
            while True:
                cond = self._eval_expr(node["condition"]) if node.get("condition") else 1
                self._record_step(node["line"], f"for condition -> {cond}")
                if not cond:
                    break
                try:
                    self._exec_stmt(node["body"])
                except ContinueSignal:
                    pass
                except BreakSignal:
                    break
                if node.get("update"):
                    self._eval_expr(node["update"])
        elif kind == "BreakStmt":
            self._record_step(node["line"], "break")
            raise BreakSignal()
        elif kind == "ContinueStmt":
            self._record_step(node["line"], "continue")
            raise ContinueSignal()
        elif kind == "ReturnStmt":
            val = self._eval_expr(node["argument"]) if node.get("argument") else 0
            self._record_step(node["line"], f"return {val}")
            raise ReturnSignal(val)
        elif kind == "PrintStmt":
            vals = [self._eval_expr(a) for a in node["args"]]
            if node["variant"] == "printf" and vals and isinstance(vals[0], str):
                fmt = vals[0]
                rest = vals[1:]
                out_str = fmt
                for r in rest:
                    for spec in ("%d", "%i", "%f", "%.2f", "%c", "%s", "%ld"):
                        if spec in out_str:
                            rep = f"{r:.2f}" if spec == "%.2f" and isinstance(r, (int, float)) else (chr(r) if spec == "%c" and isinstance(r, int) else str(r))
                            out_str = out_str.replace(spec, rep, 1)
                            break
                self.stdout.append(out_str)
            else:
                sep = " "
                suffix = "\n" if node["variant"] in ("println", "print") else ""
                self.stdout.append(sep.join(str(v) for v in vals) + suffix)
            self._record_step(node["line"], f"output: {self.stdout[-1].strip()}")
        elif kind == "ExprStmt":
            val = self._eval_expr(node["expression"])
            self._record_step(node["line"], f"expr -> {val}")

    def _eval_expr(self, node: Dict[str, Any]) -> Any:
        kind = node["kind"]
        if kind == "Literal":
            return node["value"]
        if kind == "Identifier":
            return self._get_var(node["name"])
        if kind == "ArrayAccess":
            arr = self._get_var(node["array"]["name"])
            idx = int(self._eval_expr(node["index"]))
            if not isinstance(arr, list) or idx < 0 or idx >= len(arr):
                raise RuntimeError(f"Array index {idx} out of bounds at line {node['line']}")
            return arr[idx]
        if kind == "AssignExpr":
            val = self._eval_expr(node["value"])
            target = node["target"]
            if target["kind"] == "Identifier":
                self._set_var(target["name"], val)
                return val
            if target["kind"] == "ArrayAccess":
                arr = self._get_var(target["array"]["name"])
                idx = int(self._eval_expr(target["index"]))
                if not isinstance(arr, list) or idx < 0 or idx >= len(arr):
                    raise RuntimeError(f"Array index {idx} out of bounds at line {node['line']}")
                arr[idx] = val
                return val
        if kind == "UnaryExpr":
            v = self._eval_expr(node["operand"])
            op = node["operator"]
            if op == "-": return -v
            if op == "+": return +v
            if op == "!": return int(not bool(v))
            if op == "~": return ~int(v)
        if kind == "BinaryExpr":
            op = node["operator"]
            l = self._eval_expr(node["left"])
            if op == "&&":
                return int(bool(l) and bool(self._eval_expr(node["right"])))
            if op == "||":
                return int(bool(l) or bool(self._eval_expr(node["right"])))
            r = self._eval_expr(node["right"])
            if op == "+": return l + r
            if op == "-": return l - r
            if op == "*": return l * r
            if op == "/":
                if r == 0:
                    raise RuntimeError(f"Runtime division by zero at line {node['line']}")
                return l // r if isinstance(l, int) and isinstance(r, int) else l / r
            if op == "%":
                if r == 0:
                    raise RuntimeError(f"Runtime modulo by zero at line {node['line']}")
                return int(l) % int(r)
            if op == "<": return int(l < r)
            if op == "<=": return int(l <= r)
            if op == ">": return int(l > r)
            if op == ">=": return int(l >= r)
            if op == "==": return int(l == r)
            if op == "!=": return int(l != r)
            if op == "&": return int(l) & int(r)
            if op == "|": return int(l) | int(r)
            if op == "^": return int(l) ^ int(r)
            if op == "<<": return int(l) << int(r)
            if op == ">>": return int(l) >> int(r)
        if kind == "CallExpr":
            args = [self._eval_expr(a) for a in node["args"]]
            return self._call_function(node["callee"], args, node["line"])
        return 0
