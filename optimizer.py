# optimizer.py

import re

_NUMBER = r'-?\d+(?:\.\d+)?'
_VALUE = r'[A-Za-z_]\w*|t\d+|-?\d+(?:\.\d+)?'


def _is_number(value):
    return re.fullmatch(_NUMBER, value) is not None


def _to_number(value):
    return float(value) if '.' in value else int(value)


def _format_number(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def constant_folding(tac):
    """Evaluate constant arithmetic and relational TAC expressions."""
    optimized = []
    pattern = re.compile(rf'^(\w+) = ({_NUMBER}) ([+\-*/]|==|!=|<=|>=|<|>) ({_NUMBER})$')

    for line in tac:
        match = pattern.match(line.strip())
        if not match:
            optimized.append(line)
            continue

        target, left, op, right = match.groups()
        left_val = _to_number(left)
        right_val = _to_number(right)

        try:
            if op == '+':
                result = left_val + right_val
            elif op == '-':
                result = left_val - right_val
            elif op == '*':
                result = left_val * right_val
            elif op == '/':
                if right_val == 0:
                    optimized.append(line)
                    continue
                result = left_val / right_val
            elif op == '==':
                result = int(left_val == right_val)
            elif op == '!=':
                result = int(left_val != right_val)
            elif op == '<':
                result = int(left_val < right_val)
            elif op == '<=':
                result = int(left_val <= right_val)
            elif op == '>':
                result = int(left_val > right_val)
            elif op == '>=':
                result = int(left_val >= right_val)
            else:
                optimized.append(line)
                continue
        except ZeroDivisionError:
            optimized.append(line)
            continue

        optimized.append(f"{target} = {_format_number(result)}")

    return optimized


def algebraic_simplification(tac):
    """Simplify identities such as x + 0, x * 1, and x * 0."""
    optimized = []
    pattern = re.compile(rf'^(\w+) = ({_VALUE}) ([+\-*/]) ({_VALUE})$')

    for line in tac:
        stripped = line.strip()
        match = pattern.match(stripped)
        if not match:
            optimized.append(line)
            continue

        target, left, op, right = match.groups()
        replacement = None

        if op == '+':
            if right == '0':
                replacement = left
            elif left == '0':
                replacement = right
        elif op == '-':
            if right == '0':
                replacement = left
        elif op == '*':
            if right == '1':
                replacement = left
            elif left == '1':
                replacement = right
            elif right == '0' or left == '0':
                replacement = '0'
        elif op == '/':
            if right == '1':
                replacement = left

        optimized.append(f"{target} = {replacement}" if replacement is not None else line)

    return optimized


def copy_propagation(tac):
    """Replace later uses of simple temp copies where safe."""
    copies = {}
    optimized = []

    def resolve(value):
        seen = set()
        while value in copies and value not in seen:
            seen.add(value)
            value = copies[value]
        return value

    for line in tac:
        stripped = line.strip()

        # Keep labels and jumps unchanged, but clear copies conservatively at control flow.
        if stripped.endswith(':') or stripped.startswith('goto ') or stripped.startswith('ifFalse '):
            optimized.append(line)
            if stripped.endswith(':'):
                copies.clear()
            continue

        simple = re.match(rf'^(\w+) = ({_VALUE})$', stripped)
        if simple:
            dest, src = simple.groups()
            src = resolve(src)
            optimized.append(f"{dest} = {src}")
            if dest.startswith('t'):
                copies[dest] = src
            else:
                # If a real variable is overwritten, old copies using it may be stale.
                copies = {k: v for k, v in copies.items() if v != dest and k != dest}
            continue

        binary = re.match(rf'^(\w+) = ({_VALUE}) ([+\-*/]|==|!=|<=|>=|<|>) ({_VALUE})$', stripped)
        if binary:
            dest, left, op, right = binary.groups()
            left = resolve(left)
            right = resolve(right)
            optimized.append(f"{dest} = {left} {op} {right}")
            copies.pop(dest, None)
            continue

        unary_use = re.match(rf'^(print|return) ({_VALUE})$', stripped)
        if unary_use:
            instr, value = unary_use.groups()
            optimized.append(f"{instr} {resolve(value)}")
            continue

        optimized.append(line)

    return optimized


def dead_code_elimination(tac):
    """Remove unreachable code after return until the next label."""
    optimized = []
    unreachable = False

    for line in tac:
        stripped = line.strip()
        if stripped.endswith(':'):
            unreachable = False
            optimized.append(line)
            continue
        if unreachable:
            continue
        optimized.append(line)
        if stripped.startswith('return '):
            unreachable = True

    return optimized


def remove_duplicate_adjacent_lines(tac):
    """Remove only adjacent duplicates, avoiding unsafe global duplicate removal."""
    optimized = []
    previous = None
    for line in tac:
        if line != previous:
            optimized.append(line)
        previous = line
    return optimized


def optimize(tac):
    # Run lightweight passes more than once because one pass can enable another.
    for _ in range(2):
        tac = constant_folding(tac)
        tac = algebraic_simplification(tac)
        tac = copy_propagation(tac)
        tac = dead_code_elimination(tac)
        tac = remove_duplicate_adjacent_lines(tac)
    return tac
