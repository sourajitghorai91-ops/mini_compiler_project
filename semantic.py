"""Stage 3: Semantic Analyzer & Multi-Scope Symbol Table for Tiny-C."""
from typing import List, Dict, Any, Optional, Tuple

TYPE_SIZES = {"int": 4, "float": 4, "char": 1, "void": 0}

class SemanticError(Exception):
    pass

class SemanticAnalyzer:
    """Performs scope resolution, symbol table construction, and static type checking."""

    def __init__(self):
        self.symbols: List[Dict[str, Any]] = []
        self.scopes: List[Tuple[str, Dict[str, Dict[str, Any]]]] = []
        self.functions: Dict[str, Dict[str, Any]] = {}
        self.diagnostics: List[Dict[str, Any]] = []
        self.current_function: Optional[Dict[str, Any]] = None
        self.loop_depth = 0
        self.offset_counter = 0

    def _push_scope(self, scope_name: str):
        self.scopes.append((scope_name, {}))

    def _pop_scope(self):
        self.scopes.pop()

    def _declare(self, name: str, category: str, data_type: str, line: int, size: int = 1, params: Optional[List[str]] = None) -> Dict[str, Any]:
        scope_name, scope_map = self.scopes[-1]
        if name in scope_map:
            prev = scope_map[name]
            self.diagnostics.append({
                "phase": "Semantic",
                "severity": "error",
                "line": line,
                "column": 1,
                "message": f"Redeclaration of '{name}' in scope '{scope_name}' (first declared on line {prev['line']})",
            })
            return prev

        byte_size = TYPE_SIZES.get(data_type.replace("[]", ""), 4) * max(size, 1)
        entry = {
            "name": name,
            "category": category,
            "dataType": data_type,
            "scope": scope_name,
            "size": byte_size,
            "offset": self.offset_counter if category != "function" else 0,
            "line": line,
            "used": 0,
            "params": params or [],
        }
        if category != "function":
            self.offset_counter += byte_size
        scope_map[name] = entry
        self.symbols.append(entry)
        return entry

    def _lookup(self, name: str, line: int) -> Optional[Dict[str, Any]]:
        for _, scope_map in reversed(self.scopes):
            if name in scope_map:
                scope_map[name]["used"] += 1
                return scope_map[name]
        self.diagnostics.append({
            "phase": "Semantic",
            "severity": "error",
            "line": line,
            "column": 1,
            "message": f"Undeclared identifier '{name}'",
        })
        return None

    def analyze(self, ast: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        self._push_scope("global")
        for node in ast.get("body", []):
            if node["kind"] == "FunctionDecl":
                param_types = [p["dataType"] for p in node["params"]]
                fn_entry = self._declare(
                    node["name"],
                    "function",
                    node["returnType"],
                    node["line"],
                    size=0,
                    params=param_types,
                )
                self.functions[node["name"]] = fn_entry

        for node in ast.get("body", []):
            self._visit(node)

        if "main" not in self.functions:
            self.diagnostics.append({
                "phase": "Semantic",
                "severity": "warning",
                "line": 1,
                "column": 1,
                "message": "No 'main()' entry function found; execution will evaluate top-level declarations only.",
            })

        for sym in self.symbols:
            if sym["category"] in ("variable", "parameter") and sym["used"] == 0 and sym["name"] != "main":
                self.diagnostics.append({
                    "phase": "Semantic",
                    "severity": "warning",
                    "line": sym["line"],
                    "column": 1,
                    "message": f"Variable '{sym['name']}' declared in '{sym['scope']}' is never read",
                })

        self._pop_scope()
        return self.symbols, self.diagnostics

    def _visit(self, node: Optional[Dict[str, Any]]) -> str:
        if not node:
            return "void"
        kind = node["kind"]

        if kind == "DeclList":
            for d in node["declarations"]:
                self._visit(d)
            return "void"

        if kind == "VarDecl":
            sym = self._declare(node["name"], "variable", node["dataType"], node["line"])
            if node.get("init"):
                init_type = self._visit(node["init"])
                sym["used"] += 1
                if node["dataType"] == "int" and init_type == "float":
                    self.diagnostics.append({
                        "phase": "Semantic",
                        "severity": "warning",
                        "line": node["line"],
                        "column": 1,
                        "message": f"Implicit narrowing conversion from 'float' to 'int' in '{node['name']}'",
                    })
            return node["dataType"]

        if kind == "ArrayDecl":
            sym = self._declare(node["name"], "array", node["dataType"] + "[]", node["line"], size=node["size"])
            for item in node.get("init", []):
                self._visit(item)
                sym["used"] += 1
            if len(node.get("init", [])) > node["size"]:
                self.diagnostics.append({
                    "phase": "Semantic",
                    "severity": "error",
                    "line": node["line"],
                    "column": 1,
                    "message": f"Array '{node['name']}' initialized with {len(node['init'])} elements, but size is {node['size']}",
                })
            return node["dataType"] + "[]"

        if kind == "FunctionDecl":
            prev_fn = self.current_function
            self.current_function = node
            self._push_scope(f"fn:{node['name']}")
            for param in node["params"]:
                self._declare(param["name"], "parameter", param["dataType"], param["line"])
            for stmt in node["body"]["statements"]:
                self._visit(stmt)
            self._pop_scope()
            self.current_function = prev_fn
            return node["returnType"]

        if kind == "Block":
            scope_label = f"block@{node['line']}"
            self._push_scope(scope_label)
            for stmt in node["statements"]:
                self._visit(stmt)
            self._pop_scope()
            return "void"

        if kind == "IfStmt":
            self._visit(node["condition"])
            self._visit(node["thenBranch"])
            if node.get("elseBranch"):
                self._visit(node["elseBranch"])
            return "void"

        if kind in ("WhileStmt", "DoWhileStmt"):
            self.loop_depth += 1
            self._visit(node["condition"])
            self._visit(node["body"])
            self.loop_depth -= 1
            return "void"

        if kind == "ForStmt":
            self._push_scope(f"for@{node['line']}")
            self.loop_depth += 1
            if node.get("init"):
                self._visit(node["init"])
            if node.get("condition"):
                self._visit(node["condition"])
            if node.get("update"):
                self._visit(node["update"])
            self._visit(node["body"])
            self.loop_depth -= 1
            self._pop_scope()
            return "void"

        if kind in ("BreakStmt", "ContinueStmt"):
            if self.loop_depth == 0:
                self.diagnostics.append({
                    "phase": "Semantic",
                    "severity": "error",
                    "line": node["line"],
                    "column": 1,
                    "message": f"'{kind.replace('Stmt', '').lower()}' statement not within a loop",
                })
            return "void"

        if kind == "ReturnStmt":
            ret_type = self._visit(node["argument"]) if node.get("argument") else "void"
            if self.current_function:
                expected = self.current_function["returnType"]
                if expected == "void" and ret_type != "void":
                    self.diagnostics.append({
                        "phase": "Semantic",
                        "severity": "error",
                        "line": node["line"],
                        "column": 1,
                        "message": f"Void function '{self.current_function['name']}' should not return a value",
                    })
            return ret_type

        if kind == "PrintStmt":
            for arg in node["args"]:
                self._visit(arg)
            return "void"

        if kind == "ExprStmt":
            return self._visit(node["expression"])

        if kind == "AssignExpr":
            target = node["target"]
            if target["kind"] not in ("Identifier", "ArrayAccess"):
                self.diagnostics.append({
                    "phase": "Semantic",
                    "severity": "error",
                    "line": node["line"],
                    "column": 1,
                    "message": "Invalid lvalue in assignment target",
                })
            lhs_type = self._visit(target)
            rhs_type = self._visit(node["value"])
            if lhs_type == "int" and rhs_type == "float":
                self.diagnostics.append({
                    "phase": "Semantic",
                    "severity": "warning",
                    "line": node["line"],
                    "column": 1,
                    "message": "Implicit float-to-int conversion in assignment",
                })
            return lhs_type

        if kind == "BinaryExpr":
            lt = self._visit(node["left"])
            rt = self._visit(node["right"])
            if node["operator"] in ("/", "%") and node["right"].get("kind") == "Literal" and node["right"].get("value") == 0:
                self.diagnostics.append({
                    "phase": "Semantic",
                    "severity": "error",
                    "line": node["line"],
                    "column": 1,
                    "message": "Division or modulo by constant zero detected at compile time",
                })
            if "float" in (lt, rt):
                return "float"
            return "int"

        if kind == "UnaryExpr":
            return self._visit(node["operand"])

        if kind == "CallExpr":
            callee = node["callee"]
            if callee not in self.functions:
                self.diagnostics.append({
                    "phase": "Semantic",
                    "severity": "error",
                    "line": node["line"],
                    "column": 1,
                    "message": f"Call to undeclared function '{callee}()'",
                })
                for a in node["args"]:
                    self._visit(a)
                return "int"
            fn_sym = self.functions[callee]
            fn_sym["used"] += 1
            expected_arity = len(fn_sym["params"])
            actual_arity = len(node["args"])
            if expected_arity != actual_arity:
                self.diagnostics.append({
                    "phase": "Semantic",
                    "severity": "error",
                    "line": node["line"],
                    "column": 1,
                    "message": f"Function '{callee}' expects {expected_arity} argument(s), but {actual_arity} provided",
                })
            for a in node["args"]:
                self._visit(a)
            return fn_sym["dataType"]

        if kind == "ArrayAccess":
            arr_type = self._visit(node["array"])
            idx_type = self._visit(node["index"])
            if idx_type == "float":
                self.diagnostics.append({
                    "phase": "Semantic",
                    "severity": "error",
                    "line": node["line"],
                    "column": 1,
                    "message": "Array subscript must be an integer expression, not 'float'",
                })
            return arr_type.replace("[]", "")

        if kind == "Identifier":
            sym = self._lookup(node["name"], node["line"])
            return sym["dataType"] if sym else "int"

        if kind == "Literal":
            return node["dataType"]

        return "int"
