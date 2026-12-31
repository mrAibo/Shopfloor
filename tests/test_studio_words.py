"""Слова: в текстах окна и консоли — «Studio», а не «IDE» (spec, решение 10; пути `ide/…` остаются)."""
import ast
import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IDE_DIR = ROOT / "ide"
sys.path.insert(0, str(IDE_DIR))

import run  # noqa: E402
import serve  # noqa: E402
import strings_ru  # noqa: E402

OLD = re.compile(r"\bIDE\b")
CALLS = {"print", "say", "Stop", "ask", "die"}


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(key)
            yield from _strings(item)
    elif isinstance(value, (tuple, list, set, frozenset)):
        for item in value:
            yield from _strings(item)


def _help(module):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), self_exit():
        module.main(["--help"])
    return out.getvalue()


@contextlib.contextmanager
def self_exit():
    try:
        yield
    except SystemExit:
        pass


class StudioWords(unittest.TestCase):
    def test_strings_ru_has_no_ide(self):
        bad = [text for name in dir(strings_ru) if not name.startswith("__")
               for text in _strings(getattr(strings_ru, name)) if OLD.search(text)]
        self.assertEqual(bad, [])

    def test_page_strings_have_no_ide(self):
        text = (IDE_DIR / "page" / "strings.ru.js").read_text(encoding="utf-8")
        self.assertEqual(OLD.findall(text), [])

    def test_help_and_missing_folder(self):
        for module in (serve, run):
            text = _help(module)
            self.assertIsNone(OLD.search(text), text)
            self.assertIn("Studio", text)
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(out):
            code = serve.main(["--project", str(Path(tmp) / "net-takoj")])
        self.assertEqual(code, 1)
        self.assertIsNone(OLD.search(out.getvalue()))
        self.assertIn("Studio", out.getvalue())

    def test_no_ide_in_printed_literals(self):
        found = []
        for path in sorted(IDE_DIR.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
                if name not in CALLS:
                    continue
                for arg in node.args:
                    for sub in ast.walk(arg):
                        if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and OLD.search(sub.value):
                            found.append("%s:%d" % (path.name, node.lineno))
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
