# semantic.py
"""Semantic analyzer helpers for the Mini-C compiler.

This version keeps the public interface lightweight, but adds:
- nested scope handling
- arrays
- multiple functions and parameters
- function-call checking
- basic struct declarations and struct variable declarations
"""

from errors import add_error, add_warning

NUMERIC_TYPES = {"int", "float"}
VALID_TYPES = {"int", "float", "bool"}

# Global compiler semantic state.
scopes = [{}]                 # list[dict[str, symbol_info]]; scopes[-1] is current scope
functions = {}                # name -> {return_type, params}
structs = {}                  # name -> {field_name: field_type}
current_function_return_type = "int"
symbol_table = scopes[0]      # compatibility for older imports


def reset_semantics():
    global scopes, functions, structs, current_function_return_type, symbol_table
    scopes = [{}]
    functions = {}
    structs = {}
    current_function_return_type = "int"
    symbol_table = scopes[0]


def enter_scope():
    scopes.append({})


def exit_scope():
    if len(scopes) > 1:
        scopes.pop()
    else:
        add_warning("Attempted to exit global scope; ignored.")


def _current_scope():
    return scopes[-1]


def _normalize_type(type_name):
    if isinstance(type_name, tuple) and type_name[0] == "struct_type":
        return f"struct {type_name[1]}"
    return type_name


def is_valid_type(type_name):
    type_name = _normalize_type(type_name)
    if type_name in VALID_TYPES:
        return True
    if type_name.startswith("struct "):
        struct_name = type_name.split(" ", 1)[1]
        return struct_name in structs
    return False


def declare_struct(name, fields):
    if name in structs:
        add_error(f"Struct '{name}' already declared.")
        return False
    seen = set()
    field_map = {}
    for field_type, field_name in fields:
        field_type = _normalize_type(field_type)
        if field_name in seen:
            add_error(f"Field '{field_name}' already declared in struct '{name}'.")
            return False
        if not is_valid_type(field_type):
            add_error(f"Invalid type '{field_type}' for field '{field_name}' in struct '{name}'.")
            return False
        seen.add(field_name)
        field_map[field_name] = field_type
    structs[name] = field_map
    return True


def define_function(name, return_type, params):
    """Register a function. params is a list of (type, name)."""
    return_type = _normalize_type(return_type)
    if name in functions:
        add_error(f"Function '{name}' already defined.")
        return False
    if not is_valid_type(return_type):
        add_error(f"Invalid return type '{return_type}' for function '{name}'.")
        return False

    normalized_params = []
    seen = set()
    for param_type, param_name in params:
        param_type = _normalize_type(param_type)
        if param_name in seen:
            add_error(f"Duplicate parameter '{param_name}' in function '{name}'.")
            return False
        if not is_valid_type(param_type):
            add_error(f"Invalid parameter type '{param_type}' for parameter '{param_name}'.")
            return False
        seen.add(param_name)
        normalized_params.append((param_type, param_name))

    functions[name] = {"return_type": return_type, "params": normalized_params}
    return True


def set_current_function(return_type):
    global current_function_return_type
    current_function_return_type = _normalize_type(return_type)


def declare_variable(name, var_type, size=None):
    """Declare a scalar or array variable in the current scope."""
    var_type = _normalize_type(var_type)
    if name in _current_scope():
        add_error(f"Variable '{name}' already declared in this scope.")
        return False
    if not is_valid_type(var_type):
        add_error(f"Invalid type '{var_type}' for variable '{name}'.")
        return False
    if size is not None:
        if not isinstance(size, int) or size <= 0:
            add_error(f"Array '{name}' must have a positive integer size.")
            return False
        _current_scope()[name] = {"kind": "array", "type": var_type, "size": size}
    else:
        _current_scope()[name] = {"kind": "var", "type": var_type}
    return True


def lookup(name):
    for scope in reversed(scopes):
        if name in scope:
            return scope[name]
    return None


def require_declared(name, context="used"):
    if lookup(name) is None:
        add_error(f"Variable '{name}' {context} before declaration.")
        return False
    return True


def _type_compatible(target_type, source_type):
    target_type = _normalize_type(target_type)
    source_type = _normalize_type(source_type)
    if source_type == "unknown":
        return True
    if target_type == source_type:
        return True
    if target_type == "float" and source_type == "int":
        return True
    if target_type == "int" and source_type == "bool":
        add_warning("Assigning boolean value to int variable.")
        return True
    return False


def expression_type(expr):
    """Infer expression type: int, float, bool, struct X, or unknown."""
    if isinstance(expr, int):
        return "int"
    if isinstance(expr, float):
        return "float"

    if isinstance(expr, str):
        info = lookup(expr)
        if info is None:
            # Temporaries are generated after semantic checks; treat safely.
            if expr.startswith("t") and expr[1:].isdigit():
                return "unknown"
            add_error(f"Variable '{expr}' used before declaration.")
            return "unknown"
        if info["kind"] == "array":
            add_error(f"Array '{expr}' used without index.")
            return "unknown"
        return info["type"]

    if isinstance(expr, tuple):
        tag = expr[0]

        if tag == "array_access":
            name, index_expr = expr[1], expr[2]
            info = lookup(name)
            if info is None:
                add_error(f"Array '{name}' used before declaration.")
                return "unknown"
            if info["kind"] != "array":
                add_error(f"Variable '{name}' is not an array.")
                return "unknown"
            index_type = expression_type(index_expr)
            if index_type != "int" and index_type != "unknown":
                add_error(f"Array index for '{name}' must be int, got {index_type}.")
            return info["type"]

        if tag == "call":
            return check_function_call(expr[1], expr[2])

        if tag == "binop":
            op = expr[1]
            left_type = expression_type(expr[2])
            right_type = expression_type(expr[3])

            if op in {">", "<", ">=", "<=", "==", "!="}:
                if left_type not in NUMERIC_TYPES | {"unknown"} or right_type not in NUMERIC_TYPES | {"unknown"}:
                    add_error(f"Invalid comparison operands for '{op}': {left_type} and {right_type}.")
                return "bool"

            if left_type in NUMERIC_TYPES and right_type in NUMERIC_TYPES:
                return "float" if "float" in (left_type, right_type) else "int"

            if left_type != "unknown" and right_type != "unknown":
                add_error(f"Invalid operands for operator '{op}': {left_type} and {right_type}.")
            return "unknown"

    return "unknown"


def check_assignment(name, expr):
    if not require_declared(name, "assigned"):
        return False
    info = lookup(name)
    if info["kind"] == "array":
        add_error(f"Cannot assign to array '{name}' without an index.")
        return False
    target_type = info["type"]
    source_type = expression_type(expr)
    if not _type_compatible(target_type, source_type):
        add_error(f"Cannot assign {source_type} expression to {target_type} variable '{name}'.")
        return False
    return True


def check_array_assignment(name, index_expr, value_expr):
    if not require_declared(name, "assigned"):
        return False
    info = lookup(name)
    if info["kind"] != "array":
        add_error(f"Variable '{name}' is not an array.")
        return False
    index_type = expression_type(index_expr)
    if index_type != "int" and index_type != "unknown":
        add_error(f"Array index for '{name}' must be int, got {index_type}.")
        return False
    value_type = expression_type(value_expr)
    if not _type_compatible(info["type"], value_type):
        add_error(f"Cannot assign {value_type} expression to {info['type']} array '{name}'.")
        return False
    return True


def check_function_call(name, args):
    if name not in functions:
        add_error(f"Function '{name}' called before definition.")
        return "unknown"
    fn = functions[name]
    params = fn["params"]
    if len(args) != len(params):
        add_error(f"Function '{name}' expects {len(params)} argument(s), got {len(args)}.")
        return fn["return_type"]
    for index, (arg, (param_type, param_name)) in enumerate(zip(args, params), start=1):
        arg_type = expression_type(arg)
        if not _type_compatible(param_type, arg_type):
            add_error(
                f"Argument {index} of function '{name}' should be {param_type} "
                f"for parameter '{param_name}', got {arg_type}."
            )
    return fn["return_type"]


def check_return(expr):
    source_type = expression_type(expr)
    if not _type_compatible(current_function_return_type, source_type):
        add_error(f"Cannot return {source_type} expression from {current_function_return_type} function.")
        return False
    return True
