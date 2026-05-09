# IEMAP_EDO — Mini-C Compiler

A six-phase compiler for a small subset of C ("Mini-C"), implemented in Python with [PLY](https://www.dabeaz.com/ply/). It runs the full pipeline — lexing, parsing, semantic analysis, intermediate code generation, optimization, and pseudo machine-code generation — and ships with both a coloured CLI driver and a Tkinter GUI.

Roll numbers: **2022151 · 2022156 · 2022285**

---

## Pipeline

```
source  ─▶  lexer  ─▶  parser  ─▶  semantic  ─▶  ICG  ─▶  optimizer  ─▶  codegen
                                                                          │
                                                                          ▼
                                                                pseudo machine code
```

| Phase | Module | Responsibility |
|-------|--------|----------------|
| Lexical analysis | [lexer.py](lexer.py) | PLY-based tokenizer; keywords, operators, identifiers, int/float literals, `//` comments. |
| Parsing | [parser.py](parser.py) | PLY yacc grammar with operator precedence; builds the statement/expression tree. |
| Semantic analysis | [semantic.py](semantic.py) | Nested scopes, type checking (`int`, `float`, `bool`, `struct X`), function-call arity/type checks, array bounds, redeclaration/use-before-declaration. |
| Intermediate code | [icg.py](icg.py) | Three-Address Code (TAC) with temporaries `t0, t1, …` and labels `L0, L1, …`. |
| Optimization | [optimizer.py](optimizer.py) | Constant folding, algebraic simplification, copy propagation, dead-code elimination after `return`, adjacent duplicate removal — run for two passes. |
| Code generation | [codegen.py](codegen.py) | Pseudo assembly for an accumulator-based virtual machine. |
| Diagnostics | [errors.py](errors.py) | Shared error/warning collector consumed by every phase. |
| CLI driver | [interface.py](interface.py) | Coloured terminal output with section headers and a final summary. |
| GUI driver | [gui_interface.py](gui_interface.py) | Tkinter editor + per-phase output tabs, dark/light themes. |

---

## Language features

The Mini-C subset accepted by the compiler:

- **Types** — `int`, `float`, `bool`, plus user-defined `struct` types.
- **Declarations** — scalar variables, arrays (`int values[5];`), and structs (`struct Pair { int left; int right; };`).
- **Functions** — multiple functions with typed parameters and return type checking.
- **Statements** — assignment, array assignment, `if` / `if–else`, `while`, `return`, `print(expr);`.
- **Expressions** — arithmetic (`+ - * /`), relational (`== != < <= > >=`), parenthesised groups, array indexing, function calls.
- **Comments** — single-line `// …`.

See [test/example1.c](test/example1.c), [test/example2.c](test/example2.c), and [test/example3.c](test/example3.c) for working samples.

---

## Install

```bash
python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows PowerShell
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

Dependencies: `ply` (lex/yacc) and `colorama` (terminal colours). The GUI uses the standard-library `tkinter`.

---

## Run the CLI compiler

From the project root:

```bash
python interface.py test/example1.c
```

The CLI prints each phase in its own banner: tokens, parser/semantic status, symbol table, TAC, optimized TAC, pseudo machine code, and a final summary with timing and counts.

### Useful flags

| Flag | Effect |
|------|--------|
| `--no-tokens` | Hide the token listing. |
| `--no-tac` | Hide the unoptimized TAC. |
| `--no-optimize` | Skip the optimizer pass. |
| `--no-machine` | Skip pseudo machine-code generation. |
| `--no-color` | Disable ANSI colors. |
| `--quiet` | Suppress per-statement parser/semantic prints. |
| `--save-tac PATH` | Write optimized TAC to `PATH`. |
| `--save-asm PATH` | Write pseudo-assembly to `PATH`. |

### Exit codes

- `0` — compilation succeeded
- `1` — semantic/syntax errors stopped the compilation
- `2` — bad arguments or I/O error

---

## Run the GUI compiler

```bash
python gui_interface.py
```

The window is split into a source editor (line numbers, lightweight syntax tinting) on the left and a tabbed output panel on the right with **Tokens · TAC · Optimized · Machine · Symbols · Errors · Log** tabs. A status bar shows the current file, phase, and live counts.

Shortcuts:

| Key | Action |
|-----|--------|
| `F5` | Compile the current source. |
| `Ctrl+O` | Open a `.c` / `.mc` file. |
| `Ctrl+S` | Save. |
| `Ctrl+L` | Clear all output tabs. |
| Theme button | Toggle dark / light. |

The `Optimize` checkbox toggles the optimizer pass at runtime.

---

## Pseudo target machine

[codegen.py](codegen.py) emits assembly for a small accumulator-based virtual machine. The instruction set is intentionally tiny:

| Group | Instructions |
|-------|--------------|
| Memory | `LOAD`, `LOADI` (immediate), `LOADARR`, `STORE`, `STOREARR` |
| Arithmetic | `ADD`, `SUB`, `MUL`, `DIV` |
| Comparison | `CMP`, `SETE`, `SETNE`, `SETL`, `SETLE`, `SETG`, `SETGE` |
| Control flow | `JZ`, `JMP`, label `Lk:` |
| Functions | `FUNC name:`, `ENDFUNC`, `PUSH_PARAM`, `POP_PARAM`, `CALL n, k`, `RETURN` |
| I/O | `PRINT` |
| Stack helpers | `PUSH`, `POP` |

Operands prefixed with `#` denote immediates; everything else is a register/variable reference.

---

## Optimizer passes

Implemented in [optimizer.py](optimizer.py) and applied twice (one pass can enable another):

1. **Constant folding** — evaluates fully-constant arithmetic and relational TAC instructions.
2. **Algebraic simplification** — `x + 0`, `x - 0`, `x * 1`, `x * 0`, `x / 1`.
3. **Copy propagation** — replaces uses of simple temp copies; conservatively cleared at labels.
4. **Dead-code elimination** — drops instructions after `return` until the next label.
5. **Adjacent duplicate removal** — collapses identical consecutive lines.

Compilation stops before optimisation and code generation if any semantic or syntax error has been recorded.

---

## Project layout

```
.
├── interface.py        # CLI driver
├── gui_interface.py    # Tkinter GUI driver
├── lexer.py            # PLY lexer
├── parser.py           # PLY yacc grammar + parser actions
├── semantic.py         # scopes, type checks, function/struct/array checks
├── icg.py              # Three-Address Code generation
├── optimizer.py        # TAC optimisation passes
├── codegen.py          # Pseudo machine-code emitter
├── errors.py           # Shared error/warning collector
├── requirements.txt    # ply, colorama
└── test/
    ├── example1.c      # basic statements, while, if/else
    ├── example2.c      # redeclaration error
    └── example3.c      # struct + array + function call
```
