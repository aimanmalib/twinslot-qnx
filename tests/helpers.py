# SPDX-License-Identifier: Apache-2.0
"""Shared helpers for the host test suite: repo paths and a one-time `make host`."""
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD = ROOT / "build" / "host"
_built = None


def make_host():
    """Run `make host` once per test process; return the CompletedProcess."""
    global _built
    if _built is None:
        _built = subprocess.run(["make", "-C", str(ROOT), "host"],
                                capture_output=True, text=True, check=False)
    return _built


def run_driver(name, *args):
    """Run a C test driver from build/host/tests/."""
    make_host()
    return subprocess.run([str(BUILD / "tests" / name), *args],
                          capture_output=True, text=True, check=False)
