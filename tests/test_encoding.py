"""Outputs must not depend on the computer's default text encoding.

Windows often defaults to cp1252, which cannot write characters such as "≥" used in map
labels. Every text file is read and written as UTF-8 explicitly.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_IO = {"write_text", "read_text", "open", "to_csv", "read_csv"}


def test_every_text_read_and_write_names_an_encoding():
    missing = []
    for path in ROOT.rglob("*.py"):
        if ".git" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", None))
            if name not in TEXT_IO:
                continue
            if name == "open" and isinstance(node.func, ast.Attribute):
                continue  # e.g. urllib/zip handles, not text files
            if not any(k.arg == "encoding" for k in node.keywords):
                missing.append(f"{path.relative_to(ROOT)}:{node.lineno} {name}()")
    assert not missing, "text I/O without encoding=: " + ", ".join(missing)


def test_outputs_write_under_a_non_utf8_locale(tmp_path):
    """Run write_outputs in a Python whose default file encoding is ASCII.

    The script is passed as pure ASCII (\\u2265 escapes), since the command line itself is
    decoded with that encoding.
    """
    script = f"""
import sys
sys.path.insert(0, {str(ROOT)!r})
import locale
assert locale.getpreferredencoding(False).lower() not in ("utf-8", "utf8"), locale.getpreferredencoding(False)
from forestagree import stats
from forestagree.report import write_outputs
from tests.synthetic import KEYS, synthetic_pixels, to_groups
labels = {{k: k + " \\u226530%" for k in KEYS}}
meta = {{"run_date": "x", "grid": "\\u2265 50%",
        "maps": [{{"key": k, "label": labels[k], "native": "30m", "definition": "\\u2265"}} for k in KEYS]}}
g = to_groups(synthetic_pixels(300))
out = write_outputs({str(tmp_path / 'run')!r}, g, stats.all_tables(g, KEYS), labels, meta)
assert "\\u2265" in (out / "summary.md").read_text(encoding="utf-8")
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LC_", "LANG", "PYTHONUTF8"))}
    env.update(LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0",
               PYTHONIOENCODING="utf-8")
    result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True,
                            encoding="utf-8")
    assert result.returncode == 0, result.stderr
