"""Sandbox entrypoint for Meridian Week Alpha.

The grader runs this file offline, twice, and expects byte-identical
output. It does exactly one thing: copy the bind receipt that sits
next to it into /output/PREDICTED.json. The live trading bot lives in
bot.py and runs on the entrant's own machine; nothing here trades,
reads secrets, or touches the network.
"""

import os
import shutil
import sys


def source_path():
    """Locate PREDICTED.json beside this file, wherever we were unpacked."""
    here = os.path.dirname(os.path.abspath(__file__))
    candidate = os.path.join(here, "PREDICTED.json")
    if os.path.exists(candidate):
        return candidate
    return os.path.join(os.getcwd(), "PREDICTED.json")


def main():
    src = source_path()
    if not os.path.exists(src):
        print("PREDICTED.json missing next to main.py", file=sys.stderr)
        return 1
    out_dir = "/output"
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "PREDICTED.json")
    # Copy bytes verbatim: the receipt signature covers the exact order
    # payload, and re-serialising JSON could only introduce drift.
    shutil.copyfile(src, dst)
    print("wrote", dst, os.path.getsize(dst), "bytes")
    # Deterministic on purpose: same input bytes, same output bytes,
    # no timestamps or host data anywhere near the receipt.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
