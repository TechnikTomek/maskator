"""Punkt wejścia sidecara: `maskator-engine --data-dir <katalog>`."""

from __future__ import annotations

import argparse
import os
import sys


def default_data_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "Maskator")
    return os.path.join(os.path.expanduser("~"), ".maskator")


def main() -> None:
    parser = argparse.ArgumentParser(prog="maskator-engine")
    parser.add_argument("--data-dir", default=default_data_dir())
    args = parser.parse_args()
    from .rpc import serve

    serve(args.data_dir)


if __name__ == "__main__":
    main()
