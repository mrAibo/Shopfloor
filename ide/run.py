"""Команда IDE: `python ide/run.py --project ПУТЬ [--return NN | --restore NN]` (docs/ide/engine.md)."""
import argparse
import contextlib
import os
import sys
from pathlib import Path

IDE = Path(__file__).resolve().parent


def main(argv=None):
    if sys.version_info < (3, 11):
        print("нужен Python 3.11 или новее")
        return 1
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="ide/run.py", description="Консоль Shopfloor Studio: ведёт сборку по плану из чата.")
    parser.add_argument("--project", required=True, help="папка проекта — корень репозитория git")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--return", dest="return_ticket", metavar="NN", help="вернуть проваленный таск в очередь")
    action.add_argument("--restore", metavar="NN", help="вернуть отложенные правки таска")
    args = parser.parse_args(argv)
    project = os.path.abspath(args.project)
    os.chdir(IDE)                       # программы и модули из папки проекта не подхватываются
    sys.path.insert(0, str(IDE))
    import console
    import engine
    return engine.Engine(project, console.Console()).run(return_ticket=args.return_ticket, restore=args.restore)


if __name__ == "__main__":
    sys.exit(main())
