# errors.py
"""Shared error collection for the Mini-C compiler."""

errors = []
warnings = []


def reset_errors():
    errors.clear()
    warnings.clear()


def add_error(message):
    errors.append(message)
    print(f"Semantic Error: {message}")


def add_warning(message):
    warnings.append(message)
    print(f"Warning: {message}")


def has_errors():
    return len(errors) > 0
