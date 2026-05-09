# interface.py
"""
Command-line driver for the IEMAP_EDO Mini-C compiler.

Usage:
    python interface.py <source.c> [options]

Options:
    --no-tokens         Hide the token listing.
    --no-tac            Hide the unoptimized TAC listing.
    --no-optimize       Skip the optimizer pass (Optimized TAC tab is identical to TAC).
    --no-machine        Skip pseudo machine-code generation.
    --no-color          Disable ANSI colors.
    --quiet             Print only the final phase that succeeded (plus diagnostics).
    --save-tac PATH     Write optimized TAC to PATH.
    --save-asm PATH     Write generated pseudo-assembly to PATH.
    -h, --help          Show this help text.

Exit codes:
    0 — compilation succeeded
    1 — semantic/syntax errors stopped compilation
    2 — bad arguments / I/O error
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import time

from colorama import Fore, Style, init as colorama_init


def _can_encode(text: str) -> bool:
    enc = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        text.encode(enc)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


# Try to upgrade Windows consoles to UTF-8 so we can use box drawing.
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
except Exception:
    pass

USE_UNICODE = _can_encode("─┌└·✓✗")

# Glyph sets ----------------------------------------------------------------
if USE_UNICODE:
    GLYPHS = {
        "h": "═", "v": "║", "tl": "╔", "tr": "╗", "bl": "╚", "br": "╝",
        "sec_h": "─", "sec_tl": "┌─", "sec_bl": "└",
        "ok": "✓", "err": "✗", "warn": "!", "bullet": "•",
        "arrow": "›",
    }
else:
    GLYPHS = {
        "h": "=", "v": "|", "tl": "+", "tr": "+", "bl": "+", "br": "+",
        "sec_h": "-", "sec_tl": "+-", "sec_bl": "+",
        "ok": "OK", "err": "X", "warn": "!", "bullet": "*",
        "arrow": ">",
    }

from codegen import generate_machine_code
from errors import errors, has_errors, reset_errors, warnings
from icg import reset_icg
from lexer import lexer
from optimizer import optimize
from parser import parser, tac_code
from semantic import functions, reset_semantics, scopes, structs


# --------------------------------------------------------------------------- #
# Pretty printing helpers
# --------------------------------------------------------------------------- #

class Pretty:
    def __init__(self, color: bool = True):
        self.color = color

    def _wrap(self, text: str, *codes: str) -> str:
        if not self.color:
            return text
        return "".join(codes) + text + Style.RESET_ALL

    def banner(self) -> None:
        line = GLYPHS["h"] * 60
        sep = GLYPHS["arrow"]
        title = "  IEMAP_EDO  ·  Mini-C Compiler" if USE_UNICODE else "  IEMAP_EDO - Mini-C Compiler"
        sub = f"  lexer {sep} parser {sep} semantic {sep} ICG {sep} optimizer {sep} codegen"
        print(self._wrap(line, Fore.BLUE, Style.BRIGHT))
        print(self._wrap(title, Fore.CYAN, Style.BRIGHT))
        print(self._wrap(sub,   Fore.BLUE))
        print(self._wrap(line, Fore.BLUE, Style.BRIGHT))

    def section(self, title: str) -> None:
        bar = GLYPHS["sec_h"] * max(4, 56 - len(title))
        print()
        print(self._wrap(f"{GLYPHS['sec_tl']} {title} {bar}", Fore.CYAN, Style.BRIGHT))

    def section_end(self) -> None:
        print(self._wrap(GLYPHS["sec_bl"] + GLYPHS["sec_h"] * 60, Fore.CYAN))

    def info(self, msg: str) -> None:
        print(self._wrap(f"  {msg}", Fore.WHITE))

    def ok(self, msg: str) -> None:
        print(self._wrap(f"  {GLYPHS['ok']} {msg}", Fore.GREEN, Style.BRIGHT))

    def err(self, msg: str) -> None:
        print(self._wrap(f"  {GLYPHS['err']} {msg}", Fore.RED, Style.BRIGHT))

    def warn(self, msg: str) -> None:
        print(self._wrap(f"  {GLYPHS['warn']} {msg}", Fore.YELLOW))

    def line(self, text: str, color=Fore.WHITE) -> None:
        print(self._wrap(f"  {text}", color))

    def kv(self, key: str, value) -> None:
        k = self._wrap(f"{key:>14}", Fore.BLUE, Style.BRIGHT)
        v = self._wrap(str(value), Fore.WHITE)
        print(f"  {k}  {v}")


# --------------------------------------------------------------------------- #
# Pipeline stages
# --------------------------------------------------------------------------- #

def run_lexer(source: str, p: Pretty, quiet: bool, show: bool) -> int:
    if show:
        p.section("Lexical Analysis")
    lexer.lineno = 1
    lexer.input(source)
    count = 0
    for tok in lexer:
        count += 1
        if show and not quiet:
            p.line(f"{tok.type:<10} {repr(tok.value):<20} line {tok.lineno}", Fore.GREEN)
    if show:
        p.info(f"{count} token(s).")
        p.section_end()
    return count


def run_parser(source: str, p: Pretty, quiet: bool) -> None:
    p.section("Parsing & Semantic Analysis")
    lexer.lineno = 1
    # silence "Declared variable", "Function defined" prints unless verbose
    if quiet:
        sink = io.StringIO()
        old = sys.stdout
        sys.stdout = sink
        try:
            parser.parse(source, lexer=lexer)
        finally:
            sys.stdout = old
    else:
        parser.parse(source, lexer=lexer)

    if errors:
        p.err(f"{len(errors)} error(s).")
    else:
        p.ok("Program is well-formed.")
    if warnings:
        p.warn(f"{len(warnings)} warning(s).")
    p.section_end()


def render_diagnostics(p: Pretty) -> None:
    if warnings:
        p.section("Warnings")
        for w in warnings:
            p.warn(w)
        p.section_end()
    if errors:
        p.section("Errors")
        for e in errors:
            p.err(e)
        p.section_end()


def render_symbols(p: Pretty) -> None:
    if not (structs or functions or (scopes and scopes[0])):
        return
    p.section("Symbol Table")
    if structs:
        p.line("structs:", Fore.MAGENTA)
        for name, fields in structs.items():
            field_str = ", ".join(f"{t} {n}" for n, t in fields.items())
            p.line(f"  {name} {{ {field_str} }}", Fore.WHITE)
    if functions:
        p.line("functions:", Fore.MAGENTA)
        for name, info in functions.items():
            params = ", ".join(f"{t} {n}" for t, n in info["params"])
            p.line(f"  {info['return_type']} {name}({params})", Fore.WHITE)
    if scopes and scopes[0]:
        p.line("globals:", Fore.MAGENTA)
        for name, info in scopes[0].items():
            if info["kind"] == "array":
                p.line(f"  {info['type']} {name}[{info['size']}]", Fore.WHITE)
            else:
                p.line(f"  {info['type']} {name}", Fore.WHITE)
    p.section_end()


def render_tac(p: Pretty, tac: list[str], title: str, color) -> None:
    p.section(title)
    if not tac:
        p.info("(empty)")
    for line in tac:
        p.line(line, color)
    p.section_end()


def render_asm(p: Pretty, asm: list[str]) -> None:
    p.section("Pseudo Machine Code")
    if not asm:
        p.info("(empty)")
    for line in asm:
        stripped = line.strip()
        if stripped.endswith(":") or stripped.startswith("FUNC") or stripped.startswith("ENDFUNC"):
            p.line(line, Fore.CYAN)
        else:
            p.line(line, Fore.YELLOW)
    p.section_end()


def render_summary(p: Pretty, *, source_file: str, lines: int, tokens: int,
                   tac_lines: int, asm_lines: int, elapsed: float, ok: bool) -> None:
    p.section("Summary")
    p.kv("source",        source_file)
    p.kv("lines",         lines)
    p.kv("tokens",        tokens)
    p.kv("tac lines",     tac_lines)
    p.kv("asm lines",     asm_lines)
    p.kv("errors",        len(errors))
    p.kv("warnings",      len(warnings))
    p.kv("elapsed (ms)",  f"{elapsed * 1000:.1f}")
    p.kv("status",        "OK" if ok else "FAILED")
    p.section_end()


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #

def parse_args(argv: list[str]) -> argparse.Namespace:
    parser_cli = argparse.ArgumentParser(
        prog="interface.py",
        description="IEMAP_EDO — Mini-C compiler driver.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser_cli.add_argument("source", help="Path to a .c / .mc source file.")
    parser_cli.add_argument("--no-tokens",   action="store_true", help="Hide the token listing.")
    parser_cli.add_argument("--no-tac",      action="store_true", help="Hide the unoptimized TAC listing.")
    parser_cli.add_argument("--no-optimize", action="store_true", help="Skip the optimizer pass.")
    parser_cli.add_argument("--no-machine",  action="store_true", help="Skip pseudo machine-code generation.")
    parser_cli.add_argument("--no-color",    action="store_true", help="Disable ANSI colors.")
    parser_cli.add_argument("--quiet",       action="store_true", help="Suppress per-statement parser/semantic prints.")
    parser_cli.add_argument("--save-tac", metavar="PATH", help="Write optimized TAC to PATH.")
    parser_cli.add_argument("--save-asm", metavar="PATH", help="Write pseudo-assembly to PATH.")
    return parser_cli.parse_args(argv)


def write_artifact(path: str, lines: list[str], p: Pretty) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        p.ok(f"wrote {len(lines)} line(s) → {path}")
    except OSError as e:
        p.err(f"failed to write {path}: {e}")


def run_compiler(source: str, source_path: str, args: argparse.Namespace, p: Pretty) -> int:
    reset_icg()
    reset_errors()
    reset_semantics()

    p.banner()

    started = time.perf_counter()
    line_count = source.count("\n") + 1

    token_count = run_lexer(source, p, quiet=args.quiet, show=not args.no_tokens)
    run_parser(source, p, quiet=args.quiet)

    render_diagnostics(p)

    if has_errors():
        elapsed = time.perf_counter() - started
        render_summary(
            p,
            source_file=source_path,
            lines=line_count, tokens=token_count,
            tac_lines=0, asm_lines=0,
            elapsed=elapsed, ok=False,
        )
        p.err("Compilation stopped — fix errors and try again.")
        return 1

    render_symbols(p)

    tac = list(tac_code)
    if not args.no_tac:
        render_tac(p, tac, "Three-Address Code", Fore.BLUE)

    if args.no_optimize:
        optimized = list(tac)
    else:
        optimized = optimize(tac[:])
        render_tac(p, optimized, "Optimized TAC", Fore.MAGENTA)

    asm: list[str] = []
    if not args.no_machine:
        asm = generate_machine_code(optimized)
        render_asm(p, asm)

    if args.save_tac:
        p.section("Artifacts")
        write_artifact(args.save_tac, optimized, p)
    if args.save_asm:
        if not args.save_tac:
            p.section("Artifacts")
        write_artifact(args.save_asm, asm, p)
    if args.save_tac or args.save_asm:
        p.section_end()

    elapsed = time.perf_counter() - started
    render_summary(
        p,
        source_file=source_path,
        lines=line_count, tokens=token_count,
        tac_lines=len(optimized), asm_lines=len(asm),
        elapsed=elapsed, ok=True,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    colorama_init(autoreset=False, strip=args.no_color)
    p = Pretty(color=not args.no_color)

    if not os.path.isfile(args.source):
        p.err(f"file not found: {args.source}")
        return 2

    try:
        with open(args.source, "r", encoding="utf-8") as f:
            source = f.read()
    except OSError as e:
        p.err(f"could not read {args.source}: {e}")
        return 2

    return run_compiler(source, args.source, args, p)


if __name__ == "__main__":
    sys.exit(main())
