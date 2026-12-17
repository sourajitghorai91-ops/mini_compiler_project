"""Stage 2: Recursive Descent Parser & AST Builder for Tiny-C."""
from typing import List, Dict, Any, Optional, Tuple
from .lexer import Token, TokenType

TYPE_KEYWORDS = {"int", "float", "char", "void"}

class ParseError(Exception):
    def __init__(self, message: str, line: int, column: int):
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column

class Parser:
    """Predictive Recursive Descent Parser producing a JSON-serializable AST."""

    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0
        self.diagnostics: List[Dict[str, Any]] = []

    def _cur(self) -> Token:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else self.tokens[-1]

    def _peek(self, offset: int = 1) -> Token:
        idx = self.pos + offset
        return self.tokens[idx] if idx < len(self.tokens) else self.tokens[-1]

    def _advance(self) -> Token:
        tok = self._cur()
        if tok.type != TokenType.EOF:
            self.pos += 1
        return tok

    def _match(self, tok_type: Optional[TokenType] = None, value: Optional[str] = None) -> bool:
        tok = self._cur()
        if tok_type and tok.type != tok_type:
            return False
        if value is not None and tok.value != value:
            return False
        self._advance()
        return True

    def _expect(self, tok_type: Optional[TokenType] = None, value: Optional[str] = None, desc: str = "") -> Token:
        tok = self._cur()
        if (tok_type and tok.type != tok_type) or (value is not None and tok.value != value):
            expected = desc or value or (tok_type.value if tok_type else "token")
            raise ParseError(f"Expected '{expected}', but found '{tok.value}'", tok.line, tok.column)
        return self._advance()

    def _synchronize(self):
        while self._cur().type != TokenType.EOF:
            if self._cur().value in (";", "}"):
                self._advance()
                return
            if self._cur().value in TYPE_KEYWORDS or self._cur().value in ("if", "while", "for", "return"):
                return
            self._advance()

    def parse(self) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
        declarations = []
        while self._cur().type != TokenType.EOF:
            try:
                declarations.append(self._parse_top_level())
            except ParseError as err:
                self.diagnostics.append({
                    "phase": "Parser",
                    "severity": "error",
                    "line": err.line,
                    "column": err.column,
                    "message": err.message,
                })
                self._synchronize()
        ast = {
            "kind": "Program",
            "line": 1,
            "body": declarations,
        }
        return ast, self.diagnostics

    def _parse_top_level(self) -> Dict[str, Any]:
        tok = self._cur()
        if tok.type == TokenType.KEYWORD and tok.value in TYPE_KEYWORDS:
            base_type = self._advance().value
            ident = self._expect(TokenType.IDENTIFIER, desc="identifier")
            if self._cur().value == "(":
                return self._parse_function_decl(base_type, ident)
            return self._parse_var_decl_rest(base_type, ident)
        raise ParseError(f"Expected top-level declaration or function, found '{tok.value}'", tok.line, tok.column)

    def _parse_function_decl(self, return_type: str, ident: Token) -> Dict[str, Any]:
        self._expect(TokenType.PUNCTUATION, "(")
        params = []
        if self._cur().value != ")":
            while True:
                if self._cur().value == "void" and self._peek().value == ")":
                    self._advance()
                    break
                p_type_tok = self._cur()
                if p_type_tok.value not in TYPE_KEYWORDS:
                    raise ParseError(f"Expected parameter type, got '{p_type_tok.value}'", p_type_tok.line, p_type_tok.column)
                self._advance()
                p_name = self._expect(TokenType.IDENTIFIER, desc="parameter name")
                is_array = False
                if self._match(TokenType.PUNCTUATION, "["):
                    if self._cur().type == TokenType.INT_LITERAL:
                        self._advance()
                    self._expect(TokenType.PUNCTUATION, "]")
                    is_array = True
                params.append({
                    "kind": "Param",
                    "dataType": p_type_tok.value + ("[]" if is_array else ""),
                    "name": p_name.value,
                    "line": p_name.line,
                })
                if not self._match(TokenType.PUNCTUATION, ","):
                    break
        self._expect(TokenType.PUNCTUATION, ")")
        body = self._parse_block()
        return {
            "kind": "FunctionDecl",
            "name": ident.value,
            "returnType": return_type,
            "params": params,
            "body": body,
            "line": ident.line,
        }

    def _parse_var_decl_rest(self, base_type: str, first_ident: Token, require_semi: bool = True) -> Dict[str, Any]:
        decls = []
        cur_ident = first_ident
        while True:
            if self._match(TokenType.PUNCTUATION, "["):
                size_tok = self._expect(TokenType.INT_LITERAL, desc="array size integer")
                self._expect(TokenType.PUNCTUATION, "]")
                init_vals = []
                if self._match(TokenType.OPERATOR, "="):
                    self._expect(TokenType.PUNCTUATION, "{")
                    if self._cur().value != "}":
                        while True:
                            init_vals.append(self._parse_expression())
                            if not self._match(TokenType.PUNCTUATION, ","):
                                break
                    self._expect(TokenType.PUNCTUATION, "}")
                decls.append({
                    "kind": "ArrayDecl",
                    "dataType": base_type,
                    "name": cur_ident.value,
                    "size": int(size_tok.value),
                    "init": init_vals,
                    "line": cur_ident.line,
                })
            else:
                init_expr = None
                if self._match(TokenType.OPERATOR, "="):
                    init_expr = self._parse_expression()
                decls.append({
                    "kind": "VarDecl",
                    "dataType": base_type,
                    "name": cur_ident.value,
                    "init": init_expr,
                    "line": cur_ident.line,
                })
            if not self._match(TokenType.PUNCTUATION, ","):
                break
            cur_ident = self._expect(TokenType.IDENTIFIER, desc="variable name")

        if require_semi:
            self._expect(TokenType.PUNCTUATION, ";")
        if len(decls) == 1:
            return decls[0]
        return {"kind": "DeclList", "declarations": decls, "line": first_ident.line}

    def _parse_block(self) -> Dict[str, Any]:
        lbrace = self._expect(TokenType.PUNCTUATION, "{")
        stmts = []
        while self._cur().type != TokenType.EOF and self._cur().value != "}":
            try:
                stmts.append(self._parse_statement())
            except ParseError as err:
                self.diagnostics.append({
                    "phase": "Parser",
                    "severity": "error",
                    "line": err.line,
                    "column": err.column,
                    "message": err.message,
                })
                self._synchronize()
        self._expect(TokenType.PUNCTUATION, "}")
        return {"kind": "Block", "statements": stmts, "line": lbrace.line}

    def _parse_statement(self) -> Dict[str, Any]:
        tok = self._cur()
        if tok.value == "{":
            return self._parse_block()
        if tok.type == TokenType.KEYWORD and tok.value in TYPE_KEYWORDS:
            base_type = self._advance().value
            ident = self._expect(TokenType.IDENTIFIER, desc="variable name")
            return self._parse_var_decl_rest(base_type, ident, require_semi=True)
        if tok.value == "if":
            return self._parse_if()
        if tok.value == "while":
            return self._parse_while()
        if tok.value == "do":
            return self._parse_do_while()
        if tok.value == "for":
            return self._parse_for()
        if tok.value == "return":
            self._advance()
            expr = None
            if self._cur().value != ";":
                expr = self._parse_expression()
            self._expect(TokenType.PUNCTUATION, ";")
            return {"kind": "ReturnStmt", "argument": expr, "line": tok.line}
        if tok.value == "break":
            self._advance()
            self._expect(TokenType.PUNCTUATION, ";")
            return {"kind": "BreakStmt", "line": tok.line}
        if tok.value == "continue":
            self._advance()
            self._expect(TokenType.PUNCTUATION, ";")
            return {"kind": "ContinueStmt", "line": tok.line}
        if tok.value in ("printf", "print", "println"):
            fn_tok = self._advance()
            self._expect(TokenType.PUNCTUATION, "(")
            args = []
            if self._cur().value != ")":
                while True:
                    args.append(self._parse_expression())
                    if not self._match(TokenType.PUNCTUATION, ","):
                        break
            self._expect(TokenType.PUNCTUATION, ")")
            self._expect(TokenType.PUNCTUATION, ";")
            return {
                "kind": "PrintStmt",
                "variant": fn_tok.value,
                "args": args,
                "line": fn_tok.line,
            }

        expr = self._parse_expression()
        self._expect(TokenType.PUNCTUATION, ";")
        return {"kind": "ExprStmt", "expression": expr, "line": tok.line}

    def _parse_if(self) -> Dict[str, Any]:
        tok = self._expect(TokenType.KEYWORD, "if")
        self._expect(TokenType.PUNCTUATION, "(")
        cond = self._parse_expression()
        self._expect(TokenType.PUNCTUATION, ")")
        then_branch = self._parse_statement()
        else_branch = None
        if self._match(TokenType.KEYWORD, "else"):
            else_branch = self._parse_statement()
        return {
            "kind": "IfStmt",
            "condition": cond,
            "thenBranch": then_branch,
            "elseBranch": else_branch,
            "line": tok.line,
        }

    def _parse_while(self) -> Dict[str, Any]:
        tok = self._expect(TokenType.KEYWORD, "while")
        self._expect(TokenType.PUNCTUATION, "(")
        cond = self._parse_expression()
        self._expect(TokenType.PUNCTUATION, ")")
        body = self._parse_statement()
        return {"kind": "WhileStmt", "condition": cond, "body": body, "line": tok.line}

    def _parse_do_while(self) -> Dict[str, Any]:
        tok = self._expect(TokenType.KEYWORD, "do")
        body = self._parse_statement()
        self._expect(TokenType.KEYWORD, "while")
        self._expect(TokenType.PUNCTUATION, "(")
        cond = self._parse_expression()
        self._expect(TokenType.PUNCTUATION, ")")
        self._expect(TokenType.PUNCTUATION, ";")
        return {"kind": "DoWhileStmt", "condition": cond, "body": body, "line": tok.line}

    def _parse_for(self) -> Dict[str, Any]:
        tok = self._expect(TokenType.KEYWORD, "for")
        self._expect(TokenType.PUNCTUATION, "(")
        init = None
        if self._cur().value != ";":
            if self._cur().type == TokenType.KEYWORD and self._cur().value in TYPE_KEYWORDS:
                base_type = self._advance().value
                ident = self._expect(TokenType.IDENTIFIER, desc="loop variable")
                init = self._parse_var_decl_rest(base_type, ident, require_semi=False)
            else:
                init = self._parse_expression()
        self._expect(TokenType.PUNCTUATION, ";")
        cond = None
        if self._cur().value != ";":
            cond = self._parse_expression()
        self._expect(TokenType.PUNCTUATION, ";")
        update = None
        if self._cur().value != ")":
            update = self._parse_expression()
        self._expect(TokenType.PUNCTUATION, ")")
        body = self._parse_statement()
        return {
            "kind": "ForStmt",
            "init": init,
            "condition": cond,
            "update": update,
            "body": body,
            "line": tok.line,
        }

    def _parse_expression(self) -> Dict[str, Any]:
        return self._parse_assignment()

    def _parse_assignment(self) -> Dict[str, Any]:
        left = self._parse_logical_or()
        if self._cur().type == TokenType.OPERATOR and self._cur().value in ("=", "+=", "-=", "*=", "/="):
            op_tok = self._advance()
            right = self._parse_assignment()
            if op_tok.value != "=":
                base_op = op_tok.value[0]
                right = {
                    "kind": "BinaryExpr",
                    "operator": base_op,
                    "left": left,
                    "right": right,
                    "line": op_tok.line,
                }
            return {
                "kind": "AssignExpr",
                "target": left,
                "value": right,
                "line": op_tok.line,
            }
        return left

    def _parse_logical_or(self) -> Dict[str, Any]:
        node = self._parse_logical_and()
        while self._cur().type == TokenType.OPERATOR and self._cur().value == "||":
            op = self._advance()
            right = self._parse_logical_and()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_logical_and(self) -> Dict[str, Any]:
        node = self._parse_bitwise_or()
        while self._cur().type == TokenType.OPERATOR and self._cur().value == "&&":
            op = self._advance()
            right = self._parse_bitwise_or()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_bitwise_or(self) -> Dict[str, Any]:
        node = self._parse_bitwise_xor()
        while self._cur().type == TokenType.OPERATOR and self._cur().value == "|":
            op = self._advance()
            right = self._parse_bitwise_xor()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_bitwise_xor(self) -> Dict[str, Any]:
        node = self._parse_bitwise_and()
        while self._cur().type == TokenType.OPERATOR and self._cur().value == "^":
            op = self._advance()
            right = self._parse_bitwise_and()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_bitwise_and(self) -> Dict[str, Any]:
        node = self._parse_equality()
        while self._cur().type == TokenType.OPERATOR and self._cur().value == "&":
            op = self._advance()
            right = self._parse_equality()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_equality(self) -> Dict[str, Any]:
        node = self._parse_relational()
        while self._cur().type == TokenType.OPERATOR and self._cur().value in ("==", "!="):
            op = self._advance()
            right = self._parse_relational()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_relational(self) -> Dict[str, Any]:
        node = self._parse_shift()
        while self._cur().type == TokenType.OPERATOR and self._cur().value in ("<", "<=", ">", ">="):
            op = self._advance()
            right = self._parse_shift()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_shift(self) -> Dict[str, Any]:
        node = self._parse_additive()
        while self._cur().type == TokenType.OPERATOR and self._cur().value in ("<<", ">>"):
            op = self._advance()
            right = self._parse_additive()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_additive(self) -> Dict[str, Any]:
        node = self._parse_multiplicative()
        while self._cur().type == TokenType.OPERATOR and self._cur().value in ("+", "-"):
            op = self._advance()
            right = self._parse_multiplicative()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_multiplicative(self) -> Dict[str, Any]:
        node = self._parse_unary()
        while self._cur().type == TokenType.OPERATOR and self._cur().value in ("*", "/", "%"):
            op = self._advance()
            right = self._parse_unary()
            node = {"kind": "BinaryExpr", "operator": op.value, "left": node, "right": right, "line": op.line}
        return node

    def _parse_unary(self) -> Dict[str, Any]:
        if self._cur().type == TokenType.OPERATOR and self._cur().value in ("-", "+", "!", "~", "++", "--"):
            op = self._advance()
            operand = self._parse_unary()
            if op.value in ("++", "--"):
                delta = 1 if op.value == "++" else -1
                return {
                    "kind": "AssignExpr",
                    "target": operand,
                    "value": {
                        "kind": "BinaryExpr",
                        "operator": "+" if delta > 0 else "-",
                        "left": operand,
                        "right": {"kind": "Literal", "dataType": "int", "value": 1, "line": op.line},
                        "line": op.line,
                    },
                    "line": op.line,
                }
            return {"kind": "UnaryExpr", "operator": op.value, "operand": operand, "line": op.line}
        return self._parse_postfix()

    def _parse_postfix(self) -> Dict[str, Any]:
        node = self._parse_primary()
        while True:
            if self._match(TokenType.PUNCTUATION, "["):
                idx_expr = self._parse_expression()
                self._expect(TokenType.PUNCTUATION, "]")
                node = {
                    "kind": "ArrayAccess",
                    "array": node,
                    "index": idx_expr,
                    "line": node["line"],
                }
            elif self._cur().type == TokenType.OPERATOR and self._cur().value in ("++", "--"):
                op = self._advance()
                node = {
                    "kind": "AssignExpr",
                    "target": node,
                    "value": {
                        "kind": "BinaryExpr",
                        "operator": "+" if op.value == "++" else "-",
                        "left": node,
                        "right": {"kind": "Literal", "dataType": "int", "value": 1, "line": op.line},
                        "line": op.line,
                    },
                    "line": op.line,
                }
            else:
                break
        return node

    def _parse_primary(self) -> Dict[str, Any]:
        tok = self._cur()
        if tok.type == TokenType.INT_LITERAL:
            self._advance()
            return {"kind": "Literal", "dataType": "int", "value": int(tok.value), "line": tok.line}
        if tok.type == TokenType.FLOAT_LITERAL:
            self._advance()
            return {"kind": "Literal", "dataType": "float", "value": float(tok.value), "line": tok.line}
        if tok.type == TokenType.CHAR_LITERAL:
            self._advance()
            return {"kind": "Literal", "dataType": "char", "value": ord(tok.value[0]) if tok.value else 0, "raw": tok.value, "line": tok.line}
        if tok.type == TokenType.STRING_LITERAL:
            self._advance()
            return {"kind": "Literal", "dataType": "string", "value": tok.value, "line": tok.line}
        if tok.type == TokenType.IDENTIFIER:
            self._advance()
            if self._match(TokenType.PUNCTUATION, "("):
                args = []
                if self._cur().value != ")":
                    while True:
                        args.append(self._parse_expression())
                        if not self._match(TokenType.PUNCTUATION, ","):
                            break
                self._expect(TokenType.PUNCTUATION, ")")
                return {"kind": "CallExpr", "callee": tok.value, "args": args, "line": tok.line}
            return {"kind": "Identifier", "name": tok.value, "line": tok.line}
        if self._match(TokenType.PUNCTUATION, "("):
            expr = self._parse_expression()
            self._expect(TokenType.PUNCTUATION, ")")
            return expr
        raise ParseError(f"Unexpected token '{tok.value}' in expression", tok.line, tok.column)
