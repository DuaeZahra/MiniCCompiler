# IEMAP_EDO Mini-C Compiler

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run terminal compiler

Run from the project root folder:

```bash
python3 interface.py test/example1.c
```

## Run GUI compiler

```bash
python3 gui_interface.py
```

## Improvements included

- Separate semantic helper module for declarations, use-before-declaration, assignment type checking, and return type checking.
- Safer TAC generation for if/while/return expressions.
- Optimizer passes for constant folding, algebraic simplification, copy propagation, dead-code elimination, and adjacent duplicate removal.
- Improved pseudo-machine-code generator with constants, arithmetic, relational operators, jumps, print, and return.
- Compilation now stops before optimization and machine-code generation if semantic/syntax errors are found.
