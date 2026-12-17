"""Stage 1: Lexical Analyzer (Scanner) for Tiny-C."""
from dataclasses import dataclass
from enum import Enum
from typing import List, Tuple, Dict, Any

class TokenType(str, Enum):
    KEYWORD = "KEYWORD"
    IDENTIFIER = "IDENTIFIER"
    INT_LITERAL = "INT_LITERAL"
    FLOAT_LITERAL = "FLOAT_LITERAL"
    CHAR_LITERAL = "CHAR_LITERAL"
    STRING_LITERAL = "STRING_LITERAL"
    OPERATOR = "OPERATOR"
    PUNCTUATION = "PUNCTUATION"
    EOF = "EOF"

KEYWORDS = {
    "int", "float", "char", "void",
    "if", "else", "while", "for", "do",
    "return", "break", "continue",
    "printf", "print", "println"
}

MULTI_CHAR_OPS = [
    "==", "!=", "<=", ">=", "&&", "||",
    "++", "--", "+=", "-=", "*=", "/=", "<<", ">>"
]
SINGLE_CHAR_OPS = set("+-*/%<>=!&|^~")
PUNCTUATION_CHARS = set("(){}[];,:")

@dataclass
class Token:
    type: TokenType
    value: str
    line: int
    column: int
    index: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type.value,
            "value": self.value,
            "line": self.line,
            "column": self.column,
            "index": self.index,
        }

class LexerError(Exception):
    pass

class Lexer:
    """Finite-automaton scanner for the Tiny-C language."""

    def __init__(self, source: str):
        self.source = source
        self.pos = 0
        self.line = 1
        self.col = 1
        self.tokens: List[Token] = []
        self.diagnostics: List[Dict[str, Any]] = []

    def _peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        return self.source[idx] if idx < len(self.source) else "\0"

    def _advance(self) -> str:
        ch = self._peek()
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def tokenize(self) -> Tuple[List[Token], List[Dict[str, Any]]]:
        token_idx = 0
        while self.pos < len(self.source):
            ch = self._peek()

            # Whitespace
            if ch in " \t\r\n":
                self._advance()
                continue

            # Preprocessor directives (#include, #define)
            if ch == "#":
                while self._peek() not in ("\n", "\0"):
                    self._advance()
                continue

            # Single-line comment //
            if ch == "/" and self._peek(1) == "/":
                while self._peek() not in ("\n", "\0"):
                    self._advance()
                continue

            # Multi-line comment /* ... */
            if ch == "/" and self._peek(1) == "*":
                start_line, start_col = self.line, self.col
                self._advance()
                self._advance()
                closed = False
                while self.pos < len(self.source):
                    if self._peek() == "*" and self._peek(1) == "/":
                        self._advance()
                        self._advance()
                        closed = True
                        break
                    self._advance()
                if not closed:
                    self.diagnostics.append({
                        "phase": "Lexer",
                        "severity": "error",
                        "line": start_line,
                        "column": start_col,
                        "message": "Unterminated multi-line comment /* ... */",
                    })
                continue

            start_line, start_col = self.line, self.col

            # String literal
            if ch == '"':
                self._advance()
                buf = []
                closed = False
                while self.pos < len(self.source):
                    c = self._peek()
                    if c == '"':
                        self._advance()
                        closed = True
                        break
                    if c == "\n":
                        break
                    if c == "\\":
                        self._advance()
                        esc = self._advance()
                        esc_map = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "0": "\0"}
                        buf.append(esc_map.get(esc, esc))
                    else:
                        buf.append(self._advance())
                if not closed:
                    self.diagnostics.append({
                        "phase": "Lexer",
                        "severity": "error",
                        "line": start_line,
                        "column": start_col,
                        "message": "Unterminated string literal",
                    })
                self.tokens.append(Token(TokenType.STRING_LITERAL, "".join(buf), start_line, start_col, token_idx))
                token_idx += 1
                continue

            # Char literal
            if ch == "'":
                self._advance()
                val = ""
                if self._peek() == "\\":
                    self._advance()
                    esc = self._advance()
                    esc_map = {"n": "\n", "t": "\t", "'": "'", "\\": "\\", "0": "\0"}
                    val = esc_map.get(esc, esc)
                elif self._peek() not in ("'", "\0", "\n"):
                    val = self._advance()
                if self._peek() == "'":
                    self._advance()
                else:
                    self.diagnostics.append({
                        "phase": "Lexer",
                        "severity": "error",
                        "line": start_line,
                        "column": start_col,
                        "message": "Malformed or unterminated character literal",
                    })
                self.tokens.append(Token(TokenType.CHAR_LITERAL, val, start_line, start_col, token_idx))
                token_idx += 1
                continue

            # Numbers (int or float)
            if ch.isdigit():
                num_buf = []
                is_float = False
                while self._peek().isdigit() or (self._peek() == "." and not is_float):
                    if self._peek() == ".":
                        is_float = True
                    num_buf.append(self._advance())
                tok_type = TokenType.FLOAT_LITERAL if is_float else TokenType.INT_LITERAL
                self.tokens.append(Token(tok_type, "".join(num_buf), start_line, start_col, token_idx))
                token_idx += 1
                continue

            # Identifiers and Keywords
            if ch.isalpha() or ch == "_":
                id_buf = []
                while self._peek().isalnum() or self._peek() == "_":
                    id_buf.append(self._advance())
                word = "".join(id_buf)
                tok_type = TokenType.KEYWORD if word in KEYWORDS else TokenType.IDENTIFIER
                self.tokens.append(Token(tok_type, word, start_line, start_col, token_idx))
                token_idx += 1
                continue

            # Multi-char operators
            two_char = ch + self._peek(1)
            if two_char in MULTI_CHAR_OPS:
                self._advance()
                self._advance()
                self.tokens.append(Token(TokenType.OPERATOR, two_char, start_line, start_col, token_idx))
                token_idx += 1
                continue

            # Single-char operators
            if ch in SINGLE_CHAR_OPS:
                self.tokens.append(Token(TokenType.OPERATOR, self._advance(), start_line, start_col, token_idx))
                token_idx += 1
                continue

            # Punctuation
            if ch in PUNCTUATION_CHARS:
                self.tokens.append(Token(TokenType.PUNCTUATION, self._advance(), start_line, start_col, token_idx))
                token_idx += 1
                continue

            # Unknown character
            bad_ch = self._advance()
            self.diagnostics.append({
                "phase": "Lexer",
                "severity": "error",
                "line": start_line,
                "column": start_col,
                "message": f"Unexpected character '{bad_ch}'",
            })

        self.tokens.append(Token(TokenType.EOF, "EOF", self.line, self.col, token_idx))
        return self.tokens, self.diagnostics
