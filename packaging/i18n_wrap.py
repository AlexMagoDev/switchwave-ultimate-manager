"""One-off helper: wraps the on-screen texts of shum/ui in tr() (only arguments of display calls: labels, buttons,
tooltips, notices, dialogs). An f-string becomes tr("... {0} ...").format(value), so the key is fixed.
Texts that the code later compares (job titles, worker messages) are not display calls and stay as they are.
Run: python packaging/i18n_wrap.py shum/ui/file.py ..."""

import ast
import re
import sys
from pathlib import Path

ALL_ARGS = {"addAction", "getItem", "drawText", "setPrefix", "getText", "QLabel", "QPushButton", "QCheckBox", "QRadioButton", "QGroupBox", "QToolButton", "setText", "setToolTip",
            "setPlaceholderText", "setWindowTitle", "setTitle", "show_message", "setAccessibleName", "setStatusTip",
            "warning", "question", "information", "critical", "inform", "set_heading", "setItemText", "ConfirmDialog",
            "BusyVeil", "close_button", "round_button", "setFormat", "QTableWidgetItem", "flash_tag"}
FIRST_ARG = {"addItem", "addButton", "QAction", "addRow"}
SECOND_ARG = {"getOpenFileName", "getExistingDirectory", "getSaveFileName", "addTab", "insertTab"}
KEYWORDS = {"placeholderText", "toolTip", "text", "windowTitle", "title"}
WORDS = re.compile(r"[A-Za-zÀ-ú]{2,}")
SKIP = re.compile(r"^(https?://|[\w./\\-]+\.(png|svg|json|md|txt|wav)$|#|%p%$|[a-z0-9]+(-[a-z0-9]+)+$)")  # icon names too


def _is_text(s: str) -> bool:
    return bool(WORDS.search(s)) and not SKIP.match(s.strip())


def _key(node: ast.JoinedStr, src: str):
    key, args = [], []
    for v in node.values:
        if isinstance(v, ast.Constant):
            key.append(str(v.value).replace("{", "{{").replace("}", "}}"))
            continue
        spec = ""
        if v.format_spec is not None:
            if not all(isinstance(x, ast.Constant) for x in v.format_spec.values):
                return None
            spec = ":" + "".join(x.value for x in v.format_spec.values)
        conv = {-1: "", 115: "!s", 114: "!r", 97: "!a"}[v.conversion]
        expr = ast.get_source_segment(src, v.value)
        if expr is None:
            return None
        key.append("{%d%s%s}" % (len(args), conv, spec))
        args.append(expr)
    text = "".join(key)
    if not _is_text(re.sub(r"\{\d+[^}]*\}", "", text)):
        return None
    return text, args


def wrap(path: Path) -> int:
    src = open(path, encoding="utf-8", newline="").read()
    raw = src.encode("utf-8")
    starts = [0]
    for line in raw.split(b"\n")[:-1]:
        starts.append(starts[-1] + len(line) + 1)
    off = lambda ln, col: starts[ln - 1] + col  # noqa: E731 (AST columns are UTF-8 byte offsets)
    reps = []
    for n in ast.walk(ast.parse(src)):
        if not isinstance(n, ast.Call):
            continue
        name = getattr(n.func, "attr", None) or getattr(n.func, "id", "")
        if name == "tr":
            continue
        cands = (list(n.args) if name in ALL_ARGS else n.args[:1] if name in FIRST_ARG
                 else n.args[1:2] if name in SECOND_ARG else [])
        cands += [k.value for k in n.keywords if k.arg in KEYWORDS]
        for a in cands:
            if isinstance(a, ast.Constant) and isinstance(a.value, str) and _is_text(a.value):
                seg = raw[off(a.lineno, a.col_offset):off(a.end_lineno, a.end_col_offset)].decode("utf-8")
                new = f"tr({seg})"
            elif isinstance(a, ast.IfExp) and all(isinstance(x, ast.Constant) and isinstance(x.value, str)
                                                  for x in (a.body, a.orelse)) and _is_text(a.body.value + a.orelse.value):
                seg = raw[off(a.lineno, a.col_offset):off(a.end_lineno, a.end_col_offset)].decode("utf-8")
                new = f"tr({seg})"  # tr() of either text: both are keys
            elif isinstance(a, ast.JoinedStr):
                k = _key(a, src)
                if k is None:
                    continue
                new = f"tr({k[0]!r}).format({', '.join(k[1])})"
            else:
                continue
            reps.append((off(a.lineno, a.col_offset), off(a.end_lineno, a.end_col_offset), new))
    reps.sort()
    keep, last = [], -1
    for r in reps:  # never two edits on the same text
        if r[0] >= last:
            keep.append(r)
            last = r[1]
    for a, b, new in reversed(keep):
        raw = raw[:a] + new.encode("utf-8") + raw[b:]
    out = raw.decode("utf-8")
    if keep and not re.search(r"^from \.\.i18n import .*\btr\b", out, re.M):
        if re.search(r"^from \.\.i18n import ", out, re.M):
            out = re.sub(r"^(from \.\.i18n import )(.*)$", lambda m: m.group(1) + m.group(2) + ", tr", out, 1, re.M)
        else:
            m = re.search(r"^from __future__ import annotations\r?\n", out, re.M)
            nl = "\r\n" if "\r\n" in out else "\n"
            at = m.end() if m else 0
            out = out[:at] + nl + "from ..i18n import tr" + nl + out[at:] if m else "from ..i18n import tr" + nl + out
    ast.parse(out)
    path.write_text(out, encoding="utf-8", newline="")
    return len(keep)


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(f, wrap(Path(f)))
