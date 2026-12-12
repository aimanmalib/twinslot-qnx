# SPDX-License-Identifier: Apache-2.0
"""Shared helpers for the host test suite: repo paths and a one-time `make host`.

TWINSLOT_CRYPTO=monocypher runs the same suite against the second crypto path
(it downloads pinned Monocypher sources, so it needs the network once).
"""
import os
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
CRYPTO = os.environ.get("TWINSLOT_CRYPTO", "openssl")
BUILD = ROOT / "build" / ("host" if CRYPTO == "openssl" else "host-" + CRYPTO)
_built = None


def make_host():
    """Run `make host` once per test process; return the CompletedProcess."""
    global _built
    if _built is None:
        _built = subprocess.run(["make", "-C", str(ROOT), "host", "CRYPTO=" + CRYPTO],
                                capture_output=True, text=True, check=False)
    return _built


def run_driver(name, *args):
    """Run a C test driver from the host build folder."""
    make_host()
    return subprocess.run([str(BUILD / "tests" / name), *args],
                          capture_output=True, text=True, check=False)
