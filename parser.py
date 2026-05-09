# parser.py

import ply.yacc as yacc
from lexer import tokens
from icg import (
    gen_expr,
    gen_assignment,
    gen_array_assignment,
    gen_if,
    gen_while,
    gen_function,
    tac_code,
    reset_icg,
)
from semantic import (
    reset_semantics,
    enter_scope,
    exit_scope,
    declare_variable,
    declare_struct,
    define_function,
    set_current_function,
    check_assignment,
    check_array_assignment,
    check_return,
    expression_type,
    require_declared,
    check_function_call,
    symbol_table,
)
from errors import add_error

precedence = (
    ('left', 'EQ', 'NE'),
    ('left', 'LT', 'LE', 'GT', 'GE'),
    ('left', 'PLUS', 'MINUS'),
    ('left', 'TIMES', 'DIVIDE'),
)

# -------------------- Program structure --------------------


def p_program(p):
    '''program : external_list'''
    tac_code.clear()
    for block in p[1]:
        tac_code.extend(block)
    print("Parsing complete: program recognized.")


def p_external_list(p):
    '''external_list : external_list external
                     | external'''
    if len(p) == 3:
        p[0] = p[1] + [p[2]]
    else:
        p[0] = [p[1]]


def p_external(p):
    '''external : struct_definition
                | function'''
    p[0] = p[1] if p[1] else []

# -------------------- Types, structs, and functions --------------------


def p_type_spec(p):
    '''type_spec : INT
                 | FLOAT
                 | STRUCT ID'''
    if len(p) == 2:
        p[0] = p[1]
    else:
        p[0] = ("struct_type", p[2])


def p_struct_definition(p):
    '''struct_definition : STRUCT ID LBRACE field_decl_list RBRACE SEMI'''
    declare_struct(p[2], p[4])
    print(f"Struct '{p[2]}' defined.")
    p[0] = []


def p_field_decl_list(p):
    '''field_decl_list : field_decl_list field_decl
                       | field_decl'''
    if len(p) == 3:
        p[0] = p[1] + [p[2]]
    else:
        p[0] = [p[1]]


def p_field_decl(p):
    '''field_decl : type_spec ID SEMI'''
    p[0] = (p[1], p[2])


def p_function(p):
    '''function : function_header compound_stmt'''
    return_type, name, params = p[1]
    p[0] = gen_function(name, params, p[2])
    exit_scope()  # function scope
    print(f"Function '{name}' defined.")


def p_function_header(p):
    '''function_header : type_spec ID LPAREN param_list_opt RPAREN'''
    return_type, name, params = p[1], p[2], p[4]
    define_function(name, return_type, params)
    set_current_function(return_type)
    enter_scope()  # function scope for parameters
    for param_type, param_name in params:
        declare_variable(param_name, param_type)
    p[0] = (return_type, name, params)


def p_param_list_opt(p):
    '''param_list_opt : param_list
                      | empty'''
    p[0] = p[1] if p[1] is not None else []


def p_param_list(p):
    '''param_list : param_list COMMA param
                  | param'''
    if len(p) == 4:
        p[0] = p[1] + [p[3]]
    else:
        p[0] = [p[1]]


def p_param(p):
    '''param : type_spec ID'''
    p[0] = (p[1], p[2])

# -------------------- Statements and scopes --------------------


def p_compound_stmt(p):
    '''compound_stmt : LBRACE scope_start stmt_list_opt RBRACE'''
    p[0] = p[3]
    exit_scope()


def p_scope_start(p):
    '''scope_start : empty'''
    enter_scope()


def p_stmt_list_opt(p):
    '''stmt_list_opt : stmt_list
                     | empty'''
    p[0] = p[1] if p[1] is not None else []


def p_stmt_list(p):
    '''stmt_list : stmt_list stmt
                 | stmt'''
    if len(p) == 3:
        p[0] = p[1] + (p[2] if p[2] else [])
    else:
        p[0] = p[1] if p[1] else []


def p_stmt(p):
    '''stmt : declaration
            | assignment
            | array_assignment
            | if_stmt
            | while_stmt
            | return_stmt
            | print_stmt
            | expression_stmt'''
    p[0] = p[1] if p[1] else []


def p_declaration(p):
    '''declaration : type_spec ID SEMI
                   | type_spec ID ASSIGN expression SEMI
                   | type_spec ID LBRACKET NUMBER RBRACKET SEMI'''
    var_type = p[1]
    var_name = p[2]

    if len(p) == 4:
        declare_variable(var_name, var_type)
        print(f"Declared variable '{var_name}'.")
        p[0] = []
    elif len(p) == 6:
        if declare_variable(var_name, var_type) and check_assignment(var_name, p[4]):
            code = []
            gen_assignment(var_name, p[4], code)
            p[0] = code
        else:
            p[0] = []
    else:
        size = p[4]
        declare_variable(var_name, var_type, size=size)
        print(f"Declared array '{var_name}' of size {size}.")
        p[0] = []


def p_assignment(p):
    '''assignment : ID ASSIGN expression SEMI'''
    var_name = p[1]
    if check_assignment(var_name, p[3]):
        code = []
        gen_assignment(var_name, p[3], code)
        p[0] = code
    else:
        p[0] = []


def p_array_assignment(p):
    '''array_assignment : ID LBRACKET expression RBRACKET ASSIGN expression SEMI'''
    name, index_expr, value_expr = p[1], p[3], p[6]
    if check_array_assignment(name, index_expr, value_expr):
        code = []
        gen_array_assignment(name, index_expr, value_expr, code)
        p[0] = code
    else:
        p[0] = []


def p_if_stmt(p):
    '''if_stmt : IF LPAREN expression RPAREN compound_stmt
               | IF LPAREN expression RPAREN compound_stmt ELSE compound_stmt'''
    expression_type(p[3])
    if len(p) == 6:
        p[0] = gen_if(p[3], p[5])
    else:
        p[0] = gen_if(p[3], p[5], p[7])


def p_while_stmt(p):
    '''while_stmt : WHILE LPAREN expression RPAREN compound_stmt'''
    expression_type(p[3])
    p[0] = gen_while(p[3], p[5])


def p_return_stmt(p):
    '''return_stmt : RETURN expression SEMI'''
    check_return(p[2])
    code = []
    temp = gen_expr(p[2], code)
    code.append(f"return {temp}")
    p[0] = code


def p_print_stmt(p):
    '''print_stmt : PRINT LPAREN expression RPAREN SEMI'''
    expression_type(p[3])
    code = []
    value = gen_expr(p[3], code)
    code.append(f"print {value}")
    p[0] = code


def p_expression_stmt(p):
    '''expression_stmt : expression SEMI'''
    # Useful for standalone function calls such as foo(1, 2);
    code = []
    gen_expr(p[1], code)
    p[0] = code

# -------------------- Expressions --------------------


def p_expression_binop(p):
    '''expression : expression PLUS expression
                  | expression MINUS expression
                  | expression TIMES expression
                  | expression DIVIDE expression
                  | expression GT expression
                  | expression LT expression
                  | expression EQ expression
                  | expression NE expression
                  | expression LE expression
                  | expression GE expression'''
    p[0] = ("binop", p[2], p[1], p[3])


def p_expression_group(p):
    '''expression : LPAREN expression RPAREN'''
    p[0] = p[2]


def p_expression_array_access(p):
    '''expression : ID LBRACKET expression RBRACKET'''
    p[0] = ("array_access", p[1], p[3])


def p_expression_function_call(p):
    '''expression : ID LPAREN arg_list_opt RPAREN'''
    check_function_call(p[1], p[3])
    p[0] = ("call", p[1], p[3])


def p_arg_list_opt(p):
    '''arg_list_opt : arg_list
                    | empty'''
    p[0] = p[1] if p[1] is not None else []


def p_arg_list(p):
    '''arg_list : arg_list COMMA expression
                | expression'''
    if len(p) == 4:
        p[0] = p[1] + [p[3]]
    else:
        p[0] = [p[1]]


def p_expression_id(p):
    '''expression : ID'''
    require_declared(p[1])
    p[0] = p[1]


def p_expression_number(p):
    '''expression : NUMBER'''
    p[0] = p[1]


def p_empty(p):
    'empty :'
    p[0] = None


def p_error(p):
    if p:
        add_error(f"Syntax error at token '{p.value}' on line {p.lineno}.")
    else:
        add_error("Syntax error at EOF.")


parser = yacc.yacc()

if __name__ == "__main__":
    reset_icg()
    reset_semantics()
    with open("test/example1.c", "r") as f:
        data = f.read()
        parser.parse(data)
        for line in tac_code:
            print(line)
