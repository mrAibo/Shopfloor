"""Консоль IDE: ответы человека принимаются только из настоящего терминала (spec §1.6, §4.10)."""
import sys
from pathlib import Path

for _folder in (str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools")):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import run_core  # noqa: E402
from executors.claude import visible  # noqa: E402


class Console:
    def __init__(self, inp=None, out=None):
        self.inp, self.out = inp or sys.stdin, out or sys.stdout

    def say(self, text):
        print(visible(run_core.mask_secrets(str(text))), file=self.out, flush=True)    # вопрос виден до конца

    def _line(self):
        """Строка, набранная человеком; без терминала или на конце ввода — None."""
        if not (self.inp.isatty() and self.out.isatty()):
            return None
        self.out.write("> ")
        self.out.flush()
        try:
            line = self.inp.readline()
        except (EOFError, OSError):
            return None
        return line.rstrip("\r\n") if line else None

    def ask(self, question, options):
        """Один из `options` (номером или словом) или None — отвечать некому."""
        self.say(question)
        for number, option in enumerate(options, 1):
            self.say("  %d. %s" % (number, option))
        for _ in range(5):
            line = self._line()
            if line is None:
                return None
            line = line.strip()
            if line.isdigit() and 1 <= int(line) <= len(options):
                return options[int(line) - 1]
            found = [o for o in options if o.casefold() == line.casefold()]
            if found:
                return found[0]
            self.say("напиши номер или вариант")
        return None

    def text(self, question):
        """Строка человека («» — просто Enter) или None — отвечать некому."""
        self.say(question)
        return self._line()
