# gui_interface.py
"""
Tkinter GUI for the IEMAP_EDO Mini-C compiler.

Layout:
    +-------------------------------------------------------------+
    | Toolbar: [Open] [Save] [Run F5] [Clear]   [Theme] [About]   |
    +-------------------------------+-----------------------------+
    | Source editor (line numbers,  |  Output tabs:               |
    | syntax-tinted, monospace)     |   Tokens | TAC | Optimized  |
    |                               |   Machine | Symbols | Log   |
    |                               |   Errors                    |
    +-------------------------------+-----------------------------+
    | Status bar: file path | tokens | errors | warnings | phase  |
    +-------------------------------------------------------------+

The compile pipeline itself lives in lexer/parser/icg/optimizer/codegen — we
just drive it here and route each phase's output to its own tab.
"""

from __future__ import annotations

import io
import os
import re
import sys
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from codegen import generate_machine_code
from errors import errors, has_errors, reset_errors, warnings
from icg import reset_icg
from lexer import lexer, reserved
from optimizer import optimize
from parser import parser, tac_code
from semantic import functions, reset_semantics, scopes, structs


# --------------------------------------------------------------------------- #
# Theme
# --------------------------------------------------------------------------- #

THEMES = {
    "dark": {
        "bg":          "#1e1f29",
        "panel":       "#252736",
        "panel2":      "#2d2f3f",
        "fg":          "#e6e6e6",
        "muted":       "#8a8d9c",
        "accent":      "#7aa2f7",
        "ok":          "#9ece6a",
        "warn":        "#e0af68",
        "err":         "#f7768e",
        "kw":          "#bb9af7",
        "type":        "#7dcfff",
        "num":         "#ff9e64",
        "str":         "#9ece6a",
        "comment":     "#565f89",
        "gutter_bg":   "#1a1b24",
        "gutter_fg":   "#565f89",
        "select":      "#3d59a1",
        "tab_bg":      "#252736",
        "tab_active":  "#1e1f29",
    },
    "light": {
        "bg":          "#fafafa",
        "panel":       "#ffffff",
        "panel2":      "#f0f0f3",
        "fg":          "#1f2328",
        "muted":       "#6e7781",
        "accent":      "#0969da",
        "ok":          "#1a7f37",
        "warn":        "#9a6700",
        "err":         "#cf222e",
        "kw":          "#cf222e",
        "type":        "#0550ae",
        "num":         "#0550ae",
        "str":         "#0a3069",
        "comment":     "#6e7781",
        "gutter_bg":   "#f0f0f3",
        "gutter_fg":   "#8c959f",
        "select":      "#cfe5ff",
        "tab_bg":      "#e7e9ee",
        "tab_active":  "#ffffff",
    },
}

KEYWORDS = {"if", "else", "while", "return", "print", "struct"}
TYPES = {"int", "float", "void", "bool"}


# --------------------------------------------------------------------------- #
# Editor with line numbers and lightweight syntax tinting
# --------------------------------------------------------------------------- #

class LineNumbers(tk.Canvas):
    def __init__(self, master, text_widget, theme, **kwargs):
        super().__init__(master, **kwargs)
        self.text = text_widget
        self.theme = theme

    def redraw(self):
        self.delete("all")
        self.configure(bg=self.theme["gutter_bg"], highlightthickness=0)
        i = self.text.index("@0,0")
        while True:
            dline = self.text.dlineinfo(i)
            if dline is None:
                break
            y = dline[1]
            line_no = str(i).split(".")[0]
            self.create_text(
                int(self["width"]) - 6,
                y,
                anchor="ne",
                text=line_no,
                fill=self.theme["gutter_fg"],
                font=("Consolas", 11),
            )
            i = self.text.index(f"{i}+1line")


class CodeEditor(tk.Frame):
    def __init__(self, master, theme, **kwargs):
        super().__init__(master, bg=theme["panel"], **kwargs)
        self.theme = theme

        self.text = tk.Text(
            self,
            wrap="none",
            undo=True,
            bg=theme["panel"],
            fg=theme["fg"],
            insertbackground=theme["fg"],
            selectbackground=theme["select"],
            selectforeground=theme["fg"],
            font=("Consolas", 11),
            padx=8,
            pady=6,
            relief="flat",
            borderwidth=0,
            tabs=("4c",),
        )
        self.gutter = LineNumbers(self, self.text, theme, width=44)

        yscroll = ttk.Scrollbar(self, orient="vertical", command=self._on_yscroll)
        xscroll = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=self._on_text_yscroll, xscrollcommand=xscroll.set)

        self.gutter.grid(row=0, column=0, sticky="ns")
        self.text.grid(row=0, column=1, sticky="nsew")
        yscroll.grid(row=0, column=2, sticky="ns")
        xscroll.grid(row=1, column=1, sticky="ew")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._configure_tags()

        self.text.bind("<<Modified>>", self._on_modified)
        self.text.bind("<KeyRelease>", lambda _e: self._refresh())
        self.text.bind("<MouseWheel>", lambda _e: self.after_idle(self.gutter.redraw))
        self.text.bind("<Configure>", lambda _e: self.gutter.redraw())

    def _configure_tags(self):
        t = self.theme
        self.text.tag_configure("kw", foreground=t["kw"])
        self.text.tag_configure("type", foreground=t["type"])
        self.text.tag_configure("num", foreground=t["num"])
        self.text.tag_configure("comment", foreground=t["comment"], font=("Consolas", 11, "italic"))
        self.text.tag_configure("err_line", background=t["err"], foreground="#ffffff")

    def _on_yscroll(self, *args):
        self.text.yview(*args)
        self.gutter.redraw()

    def _on_text_yscroll(self, first, last):
        self.gutter.redraw()
        # propagate to scrollbar too (ttk.Scrollbar is the master)
        for child in self.grid_slaves(row=0, column=2):
            child.set(first, last)

    def _on_modified(self, _event):
        if self.text.edit_modified():
            self._refresh()
            self.text.edit_modified(False)

    def _refresh(self):
        self._highlight()
        self.gutter.redraw()

    def _highlight(self):
        for tag in ("kw", "type", "num", "comment"):
            self.text.tag_remove(tag, "1.0", "end")
        content = self.text.get("1.0", "end-1c")
        # comments
        for m in re.finditer(r"//[^\n]*", content):
            self._tag_range("comment", m.start(), m.end())
        # numbers
        for m in re.finditer(r"\b\d+(?:\.\d+)?\b", content):
            self._tag_range("num", m.start(), m.end())
        # identifiers (keywords / types)
        for m in re.finditer(r"\b[A-Za-z_]\w*\b", content):
            word = m.group(0)
            if word in KEYWORDS:
                self._tag_range("kw", m.start(), m.end())
            elif word in TYPES:
                self._tag_range("type", m.start(), m.end())

    def _tag_range(self, tag, start_char, end_char):
        start = self.text.index(f"1.0+{start_char}c")
        end = self.text.index(f"1.0+{end_char}c")
        self.text.tag_add(tag, start, end)

    # --- public API used by the app ---
    def get_text(self) -> str:
        return self.text.get("1.0", "end-1c")

    def set_text(self, content: str):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self._refresh()

    def goto_line(self, line: int):
        try:
            self.text.see(f"{line}.0")
            self.text.tag_remove("err_line", "1.0", "end")
            self.text.tag_add("err_line", f"{line}.0", f"{line}.end")
        except tk.TclError:
            pass


# --------------------------------------------------------------------------- #
# Output tabs
# --------------------------------------------------------------------------- #

def make_output_text(parent: tk.Widget, theme: dict) -> tk.Text:
    frame = tk.Frame(parent, bg=theme["panel"])
    txt = tk.Text(
        frame,
        wrap="none",
        bg=theme["panel"],
        fg=theme["fg"],
        insertbackground=theme["fg"],
        selectbackground=theme["select"],
        selectforeground=theme["fg"],
        font=("Consolas", 10),
        padx=8,
        pady=6,
        relief="flat",
        borderwidth=0,
    )
    yscroll = ttk.Scrollbar(frame, orient="vertical", command=txt.yview)
    xscroll = ttk.Scrollbar(frame, orient="horizontal", command=txt.xview)
    txt.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)

    txt.tag_configure("ok", foreground=theme["ok"])
    txt.tag_configure("warn", foreground=theme["warn"])
    txt.tag_configure("err", foreground=theme["err"])
    txt.tag_configure("muted", foreground=theme["muted"])
    txt.tag_configure("accent", foreground=theme["accent"])
    txt.tag_configure("kw", foreground=theme["kw"])
    txt.tag_configure("num", foreground=theme["num"])
    txt.tag_configure("type", foreground=theme["type"])
    txt.tag_configure("h1", foreground=theme["accent"], font=("Consolas", 11, "bold"))

    txt.grid(row=0, column=0, sticky="nsew")
    yscroll.grid(row=0, column=1, sticky="ns")
    xscroll.grid(row=1, column=0, sticky="ew")
    frame.grid_rowconfigure(0, weight=1)
    frame.grid_columnconfigure(0, weight=1)
    txt.frame = frame  # type: ignore[attr-defined]
    return txt


def write_lines(widget: tk.Text, lines, tag: str | None = None):
    widget.configure(state="normal")
    for line in lines:
        if tag:
            widget.insert("end", line + "\n", tag)
        else:
            widget.insert("end", line + "\n")
    widget.configure(state="disabled")


def clear(widget: tk.Text):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.configure(state="disabled")


# --------------------------------------------------------------------------- #
# Compilation driver (mirrors interface.py but routes per-phase output)
# --------------------------------------------------------------------------- #

def collect_symbol_dump() -> list[str]:
    out = []
    if structs:
        out.append("Structs:")
        for name, fields in structs.items():
            field_str = ", ".join(f"{t} {n}" for n, t in fields.items())
            out.append(f"  {name} {{ {field_str} }}")
        out.append("")
    if functions:
        out.append("Functions:")
        for name, info in functions.items():
            params = ", ".join(f"{t} {n}" for t, n in info["params"])
            out.append(f"  {info['return_type']} {name}({params})")
        out.append("")
    if scopes and scopes[0]:
        out.append("Globals:")
        for name, info in scopes[0].items():
            if info["kind"] == "array":
                out.append(f"  {info['type']} {name}[{info['size']}]")
            else:
                out.append(f"  {info['type']} {name}")
    if not out:
        out.append("(no symbols)")
    return out


class CompilerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.theme_name = "dark"
        self.theme = THEMES[self.theme_name]
        self.current_path: str | None = None
        self.optimize_enabled = tk.BooleanVar(value=True)

        root.title("IEMAP_EDO — Mini-C Compiler")
        root.geometry("1280x780")
        root.minsize(900, 560)

        self._build_style()
        self._build_toolbar()
        self._build_main()
        self._build_statusbar()
        self._apply_theme()

        # shortcuts
        root.bind("<F5>", lambda _e: self.run())
        root.bind("<Control-o>", lambda _e: self.open_file())
        root.bind("<Control-s>", lambda _e: self.save_file())
        root.bind("<Control-l>", lambda _e: self.clear_output())

        # default sample
        self.editor.set_text(DEFAULT_SAMPLE)
        self._set_status("Ready. Press F5 to compile.", phase="idle")

    # -- UI construction -------------------------------------------------- #

    def _build_style(self):
        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass

    def _build_toolbar(self):
        bar = tk.Frame(self.root, height=44)
        bar.pack(side="top", fill="x")
        self.toolbar = bar

        def btn(text, cmd, accel=""):
            label = f"{text}  {accel}" if accel else text
            b = tk.Button(
                bar, text=label, command=cmd,
                relief="flat", borderwidth=0, padx=12, pady=6,
                cursor="hand2", font=("Segoe UI", 10),
            )
            b.pack(side="left", padx=2, pady=6)
            self._buttons.append(b)
            return b

        self._buttons: list[tk.Button] = []
        btn("Open",  self.open_file,    "Ctrl+O")
        btn("Save",  self.save_file,    "Ctrl+S")
        self.run_btn = btn("Run",   self.run,          "F5")
        btn("Clear", self.clear_output, "Ctrl+L")

        # optimize toggle
        self.opt_check = tk.Checkbutton(
            bar, text="Optimize",
            variable=self.optimize_enabled,
            font=("Segoe UI", 10),
            relief="flat", borderwidth=0,
        )
        self.opt_check.pack(side="left", padx=10)

        # right-aligned items
        self.theme_btn = tk.Button(
            bar, text="Theme", command=self.toggle_theme,
            relief="flat", borderwidth=0, padx=12, pady=6,
            cursor="hand2", font=("Segoe UI", 10),
        )
        self.theme_btn.pack(side="right", padx=2, pady=6)
        self._buttons.append(self.theme_btn)

        about = tk.Button(
            bar, text="About", command=self.show_about,
            relief="flat", borderwidth=0, padx=12, pady=6,
            cursor="hand2", font=("Segoe UI", 10),
        )
        about.pack(side="right", padx=2, pady=6)
        self._buttons.append(about)

    def _build_main(self):
        body = tk.Frame(self.root)
        body.pack(side="top", fill="both", expand=True, padx=8, pady=(0, 6))
        self.body = body

        paned = tk.PanedWindow(body, orient="horizontal", sashwidth=6, bd=0)
        paned.pack(fill="both", expand=True)
        self.paned = paned

        # left: editor with header
        left = tk.Frame(paned)
        self._editor_header = tk.Label(
            left, text="Source", anchor="w",
            font=("Segoe UI", 10, "bold"), padx=10, pady=4,
        )
        self._editor_header.pack(fill="x")
        self.editor = CodeEditor(left, self.theme)
        self.editor.pack(fill="both", expand=True)
        paned.add(left, minsize=380)

        # right: tabbed output
        right = tk.Frame(paned)
        self._output_header = tk.Label(
            right, text="Output", anchor="w",
            font=("Segoe UI", 10, "bold"), padx=10, pady=4,
        )
        self._output_header.pack(fill="x")
        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill="both", expand=True)
        paned.add(right, minsize=420)

        # tabs
        self.tabs: dict[str, tk.Text] = {}
        for name in ("Tokens", "TAC", "Optimized", "Machine", "Symbols", "Errors", "Log"):
            widget = make_output_text(self.notebook, self.theme)
            self.notebook.add(widget.frame, text=name)  # type: ignore[attr-defined]
            self.tabs[name] = widget

        self.notebook.select(self.tabs["Log"].frame)  # type: ignore[attr-defined]

    def _build_statusbar(self):
        bar = tk.Frame(self.root, height=24)
        bar.pack(side="bottom", fill="x")
        self.statusbar = bar

        self.lbl_path  = tk.Label(bar, text="(no file)", anchor="w", padx=10, font=("Segoe UI", 9))
        self.lbl_phase = tk.Label(bar, text="idle",      anchor="w", padx=10, font=("Segoe UI", 9))
        self.lbl_stats = tk.Label(bar, text="",          anchor="e", padx=10, font=("Segoe UI", 9))

        self.lbl_path.pack(side="left")
        self.lbl_phase.pack(side="left")
        self.lbl_stats.pack(side="right")

    # -- theming ---------------------------------------------------------- #

    def _apply_theme(self):
        t = self.theme
        self.root.configure(bg=t["bg"])
        for frame in (self.toolbar, self.body, self.statusbar):
            frame.configure(bg=t["bg"])
        for btn in self._buttons:
            btn.configure(
                bg=t["panel2"], fg=t["fg"],
                activebackground=t["accent"], activeforeground=t["bg"],
            )
        self.opt_check.configure(
            bg=t["bg"], fg=t["fg"],
            activebackground=t["bg"], activeforeground=t["fg"],
            selectcolor=t["panel"],
        )
        self._editor_header.configure(bg=t["bg"], fg=t["accent"])
        self._output_header.configure(bg=t["bg"], fg=t["accent"])
        for lbl in (self.lbl_path, self.lbl_phase, self.lbl_stats):
            lbl.configure(bg=t["bg"], fg=t["muted"])

        # editor
        self.editor.configure(bg=t["panel"])
        self.editor.theme = t
        self.editor.text.configure(
            bg=t["panel"], fg=t["fg"], insertbackground=t["fg"], selectbackground=t["select"],
        )
        self.editor._configure_tags()
        self.editor._refresh()

        # ttk styles
        self.style.configure("TNotebook", background=t["bg"], borderwidth=0)
        self.style.configure(
            "TNotebook.Tab",
            background=t["tab_bg"], foreground=t["fg"],
            padding=(14, 6), font=("Segoe UI", 10),
        )
        self.style.map(
            "TNotebook.Tab",
            background=[("selected", t["tab_active"])],
            foreground=[("selected", t["accent"])],
        )
        self.style.configure(
            "TScrollbar",
            background=t["panel2"], troughcolor=t["bg"],
            bordercolor=t["bg"], arrowcolor=t["muted"],
        )

        # rebuild tab widgets' colors
        for w in self.tabs.values():
            w.configure(bg=t["panel"], fg=t["fg"], insertbackground=t["fg"], selectbackground=t["select"])
            for tag, color_key in (("ok", "ok"), ("warn", "warn"), ("err", "err"),
                                   ("muted", "muted"), ("accent", "accent"),
                                   ("kw", "kw"), ("num", "num"), ("type", "type")):
                w.tag_configure(tag, foreground=t[color_key])
            w.tag_configure("h1", foreground=t["accent"], font=("Consolas", 11, "bold"))

    def toggle_theme(self):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.theme = THEMES[self.theme_name]
        self._apply_theme()

    # -- status ----------------------------------------------------------- #

    def _set_status(self, message: str, phase: str = ""):
        self.lbl_phase.configure(text=phase or message)
        path_text = self.current_path or "(unsaved)"
        self.lbl_path.configure(text=path_text)
        self.root.update_idletasks()

    def _set_stats(self, *, tokens: int = 0, errs: int = 0, warns: int = 0, lines: int = 0):
        parts = [
            f"lines: {lines}",
            f"tokens: {tokens}",
            f"errors: {errs}",
            f"warnings: {warns}",
        ]
        self.lbl_stats.configure(text="   ".join(parts))

    # -- file operations -------------------------------------------------- #

    def open_file(self):
        path = filedialog.askopenfilename(filetypes=[("C / Mini-C", "*.c *.mc"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                self.editor.set_text(f.read())
        except Exception as e:
            messagebox.showerror("Open failed", str(e))
            return
        self.current_path = path
        self._set_status(f"Loaded {os.path.basename(path)}", phase="loaded")

    def save_file(self):
        path = self.current_path
        if not path:
            path = filedialog.asksaveasfilename(
                defaultextension=".c",
                filetypes=[("C / Mini-C", "*.c *.mc"), ("All files", "*.*")],
            )
            if not path:
                return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.editor.get_text())
        except Exception as e:
            messagebox.showerror("Save failed", str(e))
            return
        self.current_path = path
        self._set_status(f"Saved {os.path.basename(path)}", phase="saved")

    def clear_output(self):
        for w in self.tabs.values():
            clear(w)
        self._set_stats()
        self._set_status("Output cleared.", phase="idle")

    def show_about(self):
        messagebox.showinfo(
            "IEMAP_EDO",
            "Mini-C Compiler\n"
            "Lexer + Parser + Semantic + ICG + Optimizer + Codegen\n\n"
            "Press F5 to compile the current source.",
        )

    # -- compilation ------------------------------------------------------ #

    def run(self):
        source = self.editor.get_text()
        if not source.strip():
            messagebox.showwarning("Nothing to compile", "Editor is empty.")
            return

        self.clear_output()
        self._set_status("Compiling…", phase="lex")
        log = self.tabs["Log"]

        # capture parser/semantic prints
        old_stdout = sys.stdout
        captured = io.StringIO()
        sys.stdout = captured

        token_lines: list[str] = []
        try:
            reset_icg()
            reset_errors()
            reset_semantics()

            # 1) lex
            lexer.lineno = 1
            lexer.input(source)
            for tok in lexer:
                token_lines.append(f"{tok.type:<10} {tok.value!r:<20} line {tok.lineno}")
            tokens_count = len(token_lines)

            # 2) parse + semantic (also fills tac_code via parser actions)
            self._set_status("Parsing & semantic analysis…", phase="parse")
            lexer.lineno = 1
            parser.parse(source, lexer=lexer)

            # 3) tac and optionally optimize
            tac = list(tac_code)
            if self.optimize_enabled.get():
                self._set_status("Optimizing…", phase="optimize")
                optimized = optimize(tac[:])
            else:
                optimized = list(tac)

            # 4) machine
            self._set_status("Generating machine code…", phase="codegen")
            asm = generate_machine_code(optimized) if not has_errors() else []
            symbols_dump = collect_symbol_dump()
        finally:
            sys.stdout = old_stdout

        # render results
        write_lines(self.tabs["Tokens"], token_lines or ["(no tokens)"])
        if has_errors():
            self._render_errors()
            self._render_warnings()
            write_lines(log, ["[stopped] Semantic/syntax errors prevented further phases."], tag="err")
            self.notebook.select(self.tabs["Errors"].frame)  # type: ignore[attr-defined]
        else:
            write_lines(self.tabs["TAC"], tac or ["(no TAC)"])
            self._render_machine_like(self.tabs["Optimized"], optimized)
            self._render_machine_like(self.tabs["Machine"], asm)
            write_lines(self.tabs["Symbols"], symbols_dump)
            self._render_warnings()
            self._render_errors()  # will be empty
            self.notebook.select(self.tabs["TAC"].frame)  # type: ignore[attr-defined]

        # log captured stdout from parser actions
        captured_text = captured.getvalue().strip()
        if captured_text:
            write_lines(log, ["── parser trace ──"], tag="muted")
            write_lines(log, captured_text.splitlines())

        # status
        line_count = source.count("\n") + 1
        self._set_stats(
            lines=line_count, tokens=tokens_count,
            errs=len(errors), warns=len(warnings),
        )
        if has_errors():
            self._set_status("Compilation failed.", phase="error")
        else:
            self._set_status("Compilation complete.", phase="done")

    def _render_errors(self):
        target = self.tabs["Errors"]
        clear(target)
        if not errors:
            write_lines(target, ["(no errors)"], tag="muted")
            return
        write_lines(target, [f"{len(errors)} error(s):"], tag="h1")
        for e in errors:
            write_lines(target, [f"  • {e}"], tag="err")

    def _render_warnings(self):
        log = self.tabs["Log"]
        if not warnings:
            return
        write_lines(log, ["── warnings ──"], tag="h1")
        for w in warnings:
            write_lines(log, [f"  ! {w}"], tag="warn")

    def _render_machine_like(self, widget: tk.Text, lines):
        widget.configure(state="normal")
        for line in lines:
            stripped = line.strip()
            if not stripped:
                widget.insert("end", "\n")
                continue
            if stripped.endswith(":") or stripped.startswith("FUNC ") or stripped.startswith("ENDFUNC"):
                widget.insert("end", line + "\n", "accent")
                continue
            head, _, _ = stripped.partition(" ")
            if head in {"LOAD", "LOADI", "LOADARR", "STORE", "STOREARR",
                        "ADD", "SUB", "MUL", "DIV",
                        "CMP", "JZ", "JMP",
                        "SETE", "SETNE", "SETL", "SETLE", "SETG", "SETGE",
                        "PUSH", "POP", "PUSH_PARAM", "POP_PARAM",
                        "CALL", "RETURN", "PRINT"}:
                widget.insert("end", head, "kw")
                widget.insert("end", line[len(head):] + "\n")
            else:
                widget.insert("end", line + "\n")
        widget.configure(state="disabled")


# --------------------------------------------------------------------------- #

DEFAULT_SAMPLE = """// Mini-C sample. Press F5 to compile.
int add(int a, int b) {
    int r;
    r = a + b;
    return r;
}

int main() {
    int total;
    int i;
    int values[5];

    values[0] = 2;
    values[1] = 4;
    values[2] = 6;
    values[3] = 8;
    values[4] = 10;

    i = 0;
    total = 0;
    while (i < 5) {
        total = add(total, values[i]);
        i = i + 1;
    }

    if (total > 20) {
        print(total);
    } else {
        print(i);
    }

    return total;
}
"""


def main():
    root = tk.Tk()
    CompilerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
