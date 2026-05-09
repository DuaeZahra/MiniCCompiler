# codegen.py

import re

_NUMBER = r'-?\d+(?:\.\d+)?'
_VALUE = r'[A-Za-z_]\w*(?:\[[A-Za-z_]\w*|\d+\])?|t\d+|-?\d+(?:\.\d+)?'


def _load(asm, value):
    if re.fullmatch(_NUMBER, value):
        asm.append(f"LOADI {value}")
    elif '[' in value and value.endswith(']'):
        asm.append(f"LOADARR {value}")
    else:
        asm.append(f"LOAD {value}")


def _operand(value):
    return f"#{value}" if re.fullmatch(_NUMBER, value) else value


def generate_machine_code(tac):
    """Generate pseudo assembly for a simple accumulator-based machine.

    This is intentionally a virtual target machine. It now supports arrays and
    basic function call instructions while preserving the old output style.
    """
    asm = []
    relop_map = {
        '==': 'SETE',
        '!=': 'SETNE',
        '<': 'SETL',
        '<=': 'SETLE',
        '>': 'SETG',
        '>=': 'SETGE',
    }

    for line in tac:
        line = line.strip()
        if not line:
            continue

        match = re.fullmatch(r'func (\w+):', line)
        if match:
            asm.append(f"FUNC {match.group(1)}:")
            continue

        match = re.fullmatch(r'endfunc (\w+)', line)
        if match:
            asm.append(f"ENDFUNC {match.group(1)}")
            continue

        match = re.fullmatch(r'popparam (\w+)', line)
        if match:
            asm.append(f"POP_PARAM {match.group(1)}")
            continue

        match = re.fullmatch(rf'param ({_VALUE})', line)
        if match:
            _load(asm, match.group(1))
            asm.append("PUSH_PARAM ACC")
            continue

        match = re.fullmatch(r'(\w+) = call (\w+), (\d+)', line)
        if match:
            target, fn_name, arg_count = match.groups()
            asm.append(f"CALL {fn_name}, {arg_count}")
            asm.append(f"STORE {target}")
            continue

        match = re.fullmatch(r'(L\d+):', line)
        if match:
            asm.append(f"{match.group(1)}:")
            continue

        match = re.fullmatch(rf'ifFalse ({_VALUE}) goto (L\d+)', line)
        if match:
            cond, label = match.groups()
            _load(asm, cond)
            asm.append("CMP #0")
            asm.append(f"JZ {label}")
            continue

        match = re.fullmatch(r'goto (L\d+)', line)
        if match:
            asm.append(f"JMP {match.group(1)}")
            continue

        match = re.fullmatch(rf'print ({_VALUE})', line)
        if match:
            _load(asm, match.group(1))
            asm.append("PRINT ACC")
            continue

        match = re.fullmatch(rf'return ({_VALUE})', line)
        if match:
            _load(asm, match.group(1))
            asm.append("RETURN")
            continue

        # Array read: t0 = arr[i]
        match = re.fullmatch(rf'(\w+) = (\w+)\[({_VALUE})\]', line)
        if match:
            target, arr_name, index = match.groups()
            _load(asm, index)
            asm.append(f"LOADARR {arr_name}[ACC]")
            asm.append(f"STORE {target}")
            continue

        # Array write: arr[i] = x
        match = re.fullmatch(rf'(\w+)\[({_VALUE})\] = ({_VALUE})', line)
        if match:
            arr_name, index, value = match.groups()
            _load(asm, value)
            asm.append("PUSH ACC")
            _load(asm, index)
            asm.append("POP R1")
            asm.append(f"STOREARR {arr_name}[ACC], R1")
            continue

        match = re.fullmatch(rf'(\w+) = ({_VALUE}) ([+\-*/]|==|!=|<=|>=|<|>) ({_VALUE})', line)
        if match:
            target, left, op, right = match.groups()
            _load(asm, left)
            if op in {'+', '-', '*', '/'}:
                op_map = {'+': 'ADD', '-': 'SUB', '*': 'MUL', '/': 'DIV'}
                asm.append(f"{op_map[op]} {_operand(right)}")
            else:
                asm.append(f"CMP {_operand(right)}")
                asm.append(relop_map[op])
            asm.append(f"STORE {target}")
            continue

        match = re.fullmatch(rf'(\w+) = ({_VALUE})', line)
        if match:
            dest, src = match.groups()
            _load(asm, src)
            asm.append(f"STORE {dest}")
            continue

        asm.append(f"; Unrecognized: {line}")

    return asm
