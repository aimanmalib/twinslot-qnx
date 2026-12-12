#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read the code blocks of the codelab in docs/tutorial.md. Python standard library only.

  codelab.py NAME [--page FILE] [--bin DIR]

prints the block marked <!-- codelab:NAME --> (attack, before, patch, after).
--bin DIR replaces build/host/bin in it, so the same attack runs with the
binaries of another build (build/qnx/bin on the QNX target).
Used by tests/test_tutorial.py and scripts/qnx-attacker-on-target.sh.
"""
import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = ROOT / "docs" / "tutorial.md"
HOST_BIN = "build/host/bin"


def block(marker, page=PAGE):
    text = pathlib.Path(page).read_text(encoding="utf-8")
    m = re.search(r"<!-- codelab:%s -->\n```\w+\n(.*?)```" % re.escape(marker), text, re.S)
    if m is None:
        raise LookupError("%s has no codelab:%s block" % (page, marker))
    return m.group(1)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="codelab.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("name")
    ap.add_argument("--page", default=str(PAGE))
    ap.add_argument("--bin")
    args = ap.parse_args(argv)
    try:
        text = block(args.name, args.page)
    except LookupError as e:
        print("codelab.py: %s" % e, file=sys.stderr)
        return 2
    if args.bin:
        text = text.replace(HOST_BIN, args.bin)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
