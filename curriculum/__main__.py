"""Run with python -m curriculum, optionally --json or --table."""

import json
import sys

from . import validate
from .report import inventory, markdown_table


def main():
    args = sys.argv[1:]
    if args not in ([], ["--json"], ["--table"]):
        raise SystemExit("python -m curriculum [--json | --table]")
    if errors := validate():
        raise SystemExit("\n".join(errors))
    report = inventory()
    if args == ["--table"]:
        print(markdown_table(report))
    else:
        if not args:
            del report["rows"]
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
