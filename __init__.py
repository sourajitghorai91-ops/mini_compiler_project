"""Tiny-C Compiler Package — Full-Stack 6-Stage Mini Compiler."""
from .lexer import Lexer, Token, TokenType, LexerError
from .parser import Parser, ParseError
from .semantic import SemanticAnalyzer, SemanticError
from .ir import IRGenerator, IROptimizer, Quadruple
from .codegen import CodeGenerator
from .vm import VirtualMachine

def compile_and_run(source_code: str, stdin_text: str = "", optimize: bool = True, max_steps: int = 25000) -> dict:
    """Run the full 6-stage Tiny-C compilation and execution pipeline with optional stdin."""
    result = {
        "success": False,
        "tokens": [],
        "ast": None,
        "symbols": [],
        "diagnostics": [],
        "ir_unoptimized": [],
        "ir_optimized": [],
        "quadruples": [],
        "assembly_x86": "",
        "bytecode": [],
        "execution": None,
    }
    try:
        lexer = Lexer(source_code)
        tokens, lex_errors = lexer.tokenize()
        result["tokens"] = [t.to_dict() for t in tokens]
        result["diagnostics"].extend(lex_errors)
        if any(d["severity"] == "error" for d in lex_errors):
            return result

        parser = Parser(tokens)
        ast, parse_errors = parser.parse()
        result["ast"] = ast
        result["diagnostics"].extend(parse_errors)
        if any(d["severity"] == "error" for d in parse_errors) or not ast:
            return result

        sem = SemanticAnalyzer()
        symbols, sem_diagnostics = sem.analyze(ast)
        result["symbols"] = symbols
        result["diagnostics"].extend(sem_diagnostics)
        if any(d["severity"] == "error" for d in sem_diagnostics):
            return result

        ir_gen = IRGenerator()
        quads = ir_gen.generate(ast)
        result["ir_unoptimized"] = [q.to_tac() for q in quads]

        if optimize:
            opt_quads, opt_stats = IROptimizer().optimize(quads)
        else:
            opt_quads, opt_stats = quads, {"removed": 0, "folded": 0}

        result["ir_optimized"] = [q.to_tac() for q in opt_quads]
        result["quadruples"] = [q.to_dict() for q in opt_quads]
        result["optimization_stats"] = opt_stats

        codegen = CodeGenerator(symbols)
        result["assembly_x86"] = codegen.generate_x86(opt_quads)
        bytecode = codegen.generate_bytecode(opt_quads)
        result["bytecode"] = bytecode

        vm = VirtualMachine(ast, stdin_text=stdin_text, max_steps=max_steps)
        exec_res = vm.run()
        result["execution"] = exec_res
        result["success"] = exec_res.get("error") is None
        return result
    except Exception as exc:
        result["diagnostics"].append({
            "phase": "Internal",
            "severity": "error",
            "line": 1,
            "column": 1,
            "message": str(exc),
        })
        return result
