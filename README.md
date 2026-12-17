# Tiny-C Studio — Full-Stack 6-Stage Mini Compiler

A complete, self-contained **Full-Stack Mini Compiler & Virtual Machine IDE** for the **Tiny-C** language, featuring both an interactive single-page browser studio (`static/index.html`) and a modular Python compiler backend + REST API (`compiler/` and `server.py`).

## Compiler Architecture (6 Stages)

1. **Stage 1: Lexical Analyzer (`compiler/lexer.py`)**
   - Finite-automaton scanner supporting keywords (`int`, `float`, `char`, `void`, `if`, `else`, `while`, `for`, `do`, `return`, `break`, `continue`, `printf`, `print`, `println`), identifiers, integer/float/char/string literals, multi-character operators (`==`, `!=`, `<=`, `>=`, `&&`, `||`, `++`, `--`, `+=`, `-=`, `*=`, `/=`, `<<`, `>>`), preprocessor `#include` stripping, and single/multi-line comments.
2. **Stage 2: Recursive Descent Parser & AST (`compiler/parser.py`)**
   - Predictive recursive descent parser with full operator precedence hierarchy (11 precedence levels) and panic-mode error recovery (`_synchronize`). Produces a clean, JSON-serializable Abstract Syntax Tree.
3. **Stage 3: Semantic Analyzer & Multi-Scope Symbol Table (`compiler/semantic.py`)**
   - Tracks hierarchical scopes (`global`, `fn:<name>`, `for@<line>`, `block@<line>`), byte sizes, and stack offsets.
   - Detects undeclared variables/functions, duplicate declarations, function arity mismatches, invalid lvalues, `break`/`continue` outside loops, compile-time division by zero, narrowing conversions, and unused variables.
4. **Stage 4: Three-Address Code (TAC) IR & Optimizer (`compiler/ir.py`)**
   - Emits canonical Quadruples (`op`, `arg1`, `arg2`, `result`) and linear Three-Address Code with temporaries (`t0`, `t1`, ...) and control-flow labels (`L_while_0`, `L_else_1`, ...).
   - Includes a toggleable **IR Optimizer** performing Constant Folding, Algebraic Identity Simplification (`x + 0 -> x`, `x * 1 -> x`, `x * 0 -> 0`), and Dead Temporary Elimination.
5. **Stage 5: Target Code Generator (`compiler/codegen.py`)**
   - Generates **x86-64 Intel NASM/GNU Assembly** (stack frames, `rbp`-relative local addressing, System V ABI `printf` calls, conditional jumps) and **Stack Virtual Machine Bytecode**.
6. **Stage 6: Virtual Machine & Interactive Step Debugger (`compiler/vm.py`)**
   - Executes compiled programs with recursion, scoped activation frames, 1D arrays, and `printf` formatting, recording step-by-step execution snapshots for time-travel debugging.

## Quick Start

```bash
# Run the automated unit test suite
python3 -m unittest discover -s tests

# Compile and run a Tiny-C file from the CLI
python3 server.py --compile examples/fib.c

# Start the Full-Stack HTTP REST API & Web Studio on port 8080
python3 server.py --serve --port 8080
```
