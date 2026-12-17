"""Stage 5: Target Code Generator (x86-64 NASM/GNU Assembly & Stack VM Bytecode)."""
from typing import List, Dict, Any
from .ir import Quadruple

class CodeGenerator:
    """Generates both x86-64 Assembly and Stack VM Bytecode from optimized Quadruples."""

    def __init__(self, symbols: List[Dict[str, Any]]):
        self.symbols = symbols

    def generate_x86(self, quads: List[Quadruple]) -> str:
        lines = [
            "; ==========================================================",
            "; Tiny-C Compiler Target Output: x86-64 Intel Syntax Assembly",
            "; ==========================================================",
            "section .data",
            '    fmt_int: db "%ld", 10, 0',
            '    fmt_str: db "%s", 10, 0',
        ]
        for sym in self.symbols:
            if sym["scope"] == "global" and sym["category"] in ("variable", "array"):
                lines.append(f"    {sym['name']}: times {max(sym['size'] // 4, 1)} dq 0")

        lines.extend([
            "",
            "section .text",
            "    global main",
            "    extern printf",
            "",
        ])

        var_offsets: Dict[str, int] = {}
        next_offset = 8

        def get_loc(operand: str) -> str:
            nonlocal next_offset
            if operand is None:
                return "0"
            try:
                float(operand)
                return operand
            except ValueError:
                pass
            if operand.startswith('"'):
                return operand
            if operand not in var_offsets:
                var_offsets[operand] = next_offset
                next_offset += 8
            return f"QWORD [rbp - {var_offsets[operand]}]"

        for q in quads:
            if q.op == "FUNC_BEGIN":
                var_offsets.clear()
                next_offset = 8
                lines.append(f"{q.result}:")
                lines.append("    push rbp")
                lines.append("    mov rbp, rsp")
                lines.append("    sub rsp, 128")
            elif q.op == "FUNC_END":
                lines.append(f".L_exit_{q.result}:")
                lines.append("    mov rsp, rbp")
                lines.append("    pop rbp")
                lines.append("    ret")
                lines.append("")
            elif q.op == "LABEL":
                lines.append(f".{q.result}:")
            elif q.op == "ASSIGN":
                lines.append(f"    mov rax, {get_loc(q.arg1)}")
                lines.append(f"    mov {get_loc(q.result)}, rax")
            elif q.op in ("+", "-", "*"):
                inst = {"+": "add", "-": "sub", "*": "imul"}[q.op]
                lines.append(f"    mov rax, {get_loc(q.arg1)}")
                lines.append(f"    {inst} rax, {get_loc(q.arg2)}")
                lines.append(f"    mov {get_loc(q.result)}, rax")
            elif q.op in ("/", "%"):
                lines.append(f"    mov rax, {get_loc(q.arg1)}")
                lines.append("    cqo")
                lines.append(f"    mov rcx, {get_loc(q.arg2)}")
                lines.append("    idiv rcx")
                reg = "rax" if q.op == "/" else "rdx"
                lines.append(f"    mov {get_loc(q.result)}, {reg}")
            elif q.op in ("<", "<=", ">", ">=", "==", "!="):
                set_inst = {
                    "<": "setl", "<=": "setle",
                    ">": "setg", ">=": "setge",
                    "==": "sete", "!=": "setne",
                }[q.op]
                lines.append(f"    mov rax, {get_loc(q.arg1)}")
                lines.append(f"    cmp rax, {get_loc(q.arg2)}")
                lines.append(f"    {set_inst} al")
                lines.append("    movzx rax, al")
                lines.append(f"    mov {get_loc(q.result)}, rax")
            elif q.op == "JZ":
                lines.append(f"    mov rax, {get_loc(q.arg1)}")
                lines.append("    cmp rax, 0")
                lines.append(f"    je .{q.result}")
            elif q.op == "JNZ":
                lines.append(f"    mov rax, {get_loc(q.arg1)}")
                lines.append("    cmp rax, 0")
                lines.append(f"    jne .{q.result}")
            elif q.op == "JMP":
                lines.append(f"    jmp .{q.result}")
            elif q.op == "PARAM":
                lines.append(f"    mov rdi, {get_loc(q.arg1)}  ; pass arg")
            elif q.op == "CALL":
                lines.append(f"    call {q.arg1}")
                lines.append(f"    mov {get_loc(q.result)}, rax")
            elif q.op == "PRINT":
                lines.append("    lea rdi, [rel fmt_int]")
                lines.append(f"    mov rsi, {get_loc(q.arg1)}")
                lines.append("    xor eax, eax")
                lines.append("    call printf")
            elif q.op == "RET":
                if q.arg1:
                    lines.append(f"    mov rax, {get_loc(q.arg1)}")
                lines.append("    mov rsp, rbp")
                lines.append("    pop rbp")
                lines.append("    ret")

        return "\n".join(lines)

    def generate_bytecode(self, quads: List[Quadruple]) -> List[Dict[str, Any]]:
        bytecode = []
        addr = 0
        for q in quads:
            if q.op == "ASSIGN":
                bytecode.append({"addr": addr, "opcode": "PUSH", "operand": q.arg1})
                addr += 1
                bytecode.append({"addr": addr, "opcode": "STORE", "operand": q.result})
                addr += 1
            elif q.op in ("+", "-", "*", "/", "%", "<", "<=", ">", ">=", "==", "!=", "&&", "||"):
                op_map = {
                    "+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV", "%": "MOD",
                    "<": "CMP_LT", "<=": "CMP_LE", ">": "CMP_GT", ">=": "CMP_GE",
                    "==": "CMP_EQ", "!=": "CMP_NE", "&&": "AND", "||": "OR",
                }
                bytecode.append({"addr": addr, "opcode": "LOAD", "operand": q.arg1})
                addr += 1
                bytecode.append({"addr": addr, "opcode": "LOAD", "operand": q.arg2})
                addr += 1
                bytecode.append({"addr": addr, "opcode": op_map[q.op], "operand": ""})
                addr += 1
                bytecode.append({"addr": addr, "opcode": "STORE", "operand": q.result})
                addr += 1
            elif q.op == "JZ":
                bytecode.append({"addr": addr, "opcode": "LOAD", "operand": q.arg1})
                addr += 1
                bytecode.append({"addr": addr, "opcode": "JZ", "operand": q.result})
                addr += 1
            elif q.op == "JMP":
                bytecode.append({"addr": addr, "opcode": "JMP", "operand": q.result})
                addr += 1
            elif q.op == "PRINT":
                bytecode.append({"addr": addr, "opcode": "LOAD", "operand": q.arg1})
                addr += 1
                bytecode.append({"addr": addr, "opcode": "SYSCALL_PRINT", "operand": ""})
                addr += 1
            elif q.op == "CALL":
                bytecode.append({"addr": addr, "opcode": "CALL", "operand": f"{q.arg1}/{q.arg2}"})
                addr += 1
                bytecode.append({"addr": addr, "opcode": "STORE", "operand": q.result})
                addr += 1
            elif q.op == "RET":
                if q.arg1:
                    bytecode.append({"addr": addr, "opcode": "LOAD", "operand": q.arg1})
                    addr += 1
                bytecode.append({"addr": addr, "opcode": "RET", "operand": ""})
                addr += 1
            elif q.op in ("LABEL", "FUNC_BEGIN"):
                bytecode.append({"addr": addr, "opcode": "LABEL", "operand": q.result})
                addr += 1
        bytecode.append({"addr": addr, "opcode": "HALT", "operand": "0"})
        return bytecode
