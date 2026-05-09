# icg.py

temp_count = 0
label_count = 0
tac_code = []


def new_temp():
    global temp_count
    t = f"t{temp_count}"
    temp_count += 1
    return t


def new_label():
    global label_count
    l = f"L{label_count}"
    label_count += 1
    return l


def _emit(line, code=None):
    if code is None:
        tac_code.append(line)
    else:
        code.append(line)


def _array_name(name, index):
    return f"{name}[{index}]"


def gen_expr(expr, code=None):
    """Generate TAC for an expression and return the result location."""
    if isinstance(expr, tuple):
        tag = expr[0]
        if tag == 'binop':
            op = expr[1]
            left = gen_expr(expr[2], code)
            right = gen_expr(expr[3], code)
            temp = new_temp()
            _emit(f"{temp} = {left} {op} {right}", code)
            return temp
        if tag == 'array_access':
            name = expr[1]
            index = gen_expr(expr[2], code)
            temp = new_temp()
            _emit(f"{temp} = {name}[{index}]", code)
            return temp
        if tag == 'call':
            fn_name = expr[1]
            args = expr[2]
            arg_values = [gen_expr(arg, code) for arg in args]
            for value in arg_values:
                _emit(f"param {value}", code)
            temp = new_temp()
            _emit(f"{temp} = call {fn_name}, {len(arg_values)}", code)
            return temp
    return str(expr)


def gen_assignment(var, expr, code=None):
    rhs = gen_expr(expr, code)
    _emit(f"{var} = {rhs}", code)


def gen_array_assignment(name, index_expr, value_expr, code=None):
    index = gen_expr(index_expr, code)
    value = gen_expr(value_expr, code)
    _emit(f"{name}[{index}] = {value}", code)


def gen_if(condition, true_block, false_block=None):
    code = []
    cond = gen_expr(condition, code)
    label_else = new_label()
    label_end = new_label()

    code.append(f"ifFalse {cond} goto {label_else}")
    code.extend(true_block)

    if false_block:
        code.append(f"goto {label_end}")
        code.append(f"{label_else}:")
        code.extend(false_block)
        code.append(f"{label_end}:")
    else:
        code.append(f"{label_else}:")

    return code


def gen_while(condition, body):
    code = []
    label_start = new_label()
    label_end = new_label()

    code.append(f"{label_start}:")
    cond = gen_expr(condition, code)
    code.append(f"ifFalse {cond} goto {label_end}")
    code.extend(body)
    code.append(f"goto {label_start}")
    code.append(f"{label_end}:")

    return code


def gen_function(name, params, body):
    code = [f"func {name}:"]
    for _type, param_name in params:
        code.append(f"popparam {param_name}")
    code.extend(body)
    code.append(f"endfunc {name}")
    return code


def reset_icg():
    global temp_count, label_count
    temp_count = 0
    label_count = 0
    tac_code.clear()


def print_code():
    print("\n=== Intermediate Code (3-address) ===")
    for line in tac_code:
        print(line)
