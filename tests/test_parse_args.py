"""ap.py options: text after `--key` is never lost, flags take no value, unknown options are refused."""
import contextlib
import io
import re
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"
sys.path.insert(0, str(TOOLS))
import ap  # noqa: E402


class ParseArgs(unittest.TestCase):
    def test_values_flags_and_missing_values(self):
        for argv, want in (
                (["ticket", "03", "retry", "--note", "--force не помог"],
                 (["ticket", "03", "retry"], {"note": "--force не помог"}, {"note": ["--force не помог"]})),
                (["ticket", "--no-serve", "03", "start"], (["ticket", "03", "start"], {"no-serve": True}, {})),
                (["ticket", "03", "reset", "--by-user", "--no-serve"],          # no value: the command itself refuses True
                 (["ticket", "03", "reset"], {"by-user": True, "no-serve": True}, {})),
                (["x", "--item", "a", "--item", "b"], (["x"], {"item": "b"}, {"item": ["a", "b"]}))):
            with self.subTest(argv=argv):
                self.assertEqual(ap.parse_args(argv), want)

    def test_unknown_option_is_refused(self):
        for argv in (["ticket", "03", "done", "--nota", "x"], ["init", "--slug=x"], ["x", "--"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    ap.parse_args(argv)
                self.assertEqual(caught.exception.code, 1)

    def test_every_option_the_code_reads_is_known(self):
        life = (TOOLS / "run_life.py").read_text(encoding="utf-8")
        source = (TOOLS / "ap.py").read_text(encoding="utf-8") + life
        init = source[source.index("def fresh_state("):]
        init = init[:init.index("\ndef ", 1)]
        read = set(re.findall(r'\b(?:opt|multi)(?:\.get\(|\[)\s*"([a-z-]+)"', source)) | set(re.findall(r'\ba\.get\("([a-z-]+)"', init))
        self.assertGreater(len(read), 40)            # поиск ещё что-то находит
        self.assertEqual(read - ap.FLAGS - ap.VALUED, set())
        self.assertFalse(ap.FLAGS & ap.VALUED)


if __name__ == "__main__":
    unittest.main()
