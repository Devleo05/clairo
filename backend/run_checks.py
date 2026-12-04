"""Discover and run zero-argument backend test functions."""

from __future__ import annotations

import importlib
import inspect
import sys
import traceback
from pathlib import Path
from unittest import SkipTest


ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = ROOT / "backend" / "tests"
sys.path.insert(0, str(ROOT))


def discover_checks():
    """Yield local test_* functions from every backend/tests/test_*.py module."""
    for path in sorted(TESTS_DIR.glob("test_*.py")):
        module = importlib.import_module("backend.tests." + path.stem)
        for name, function in inspect.getmembers(module, inspect.isfunction):
            if name.startswith("test_") and function.__module__ == module.__name__:
                required = [
                    parameter
                    for parameter in inspect.signature(function).parameters.values()
                    if parameter.default is inspect.Parameter.empty
                    and parameter.kind
                    in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                ]
                if required:
                    raise TypeError(
                        "{} must take no required arguments for the direct-call runner".format(
                            function.__qualname__
                        )
                    )
                yield module.__name__, name, function


def main() -> int:
    checks = list(discover_checks())
    if not checks:
        print("No backend test functions discovered.", file=sys.stderr)
        return 1

    failures = 0
    skipped = 0
    for module_name, name, function in checks:
        try:
            function()
            print("PASS {}.{}".format(module_name, name))
        except SkipTest as exc:
            skipped += 1
            print("SKIP {}.{}: {}".format(module_name, name, exc))
        except Exception:
            failures += 1
            print("FAIL {}.{}".format(module_name, name), file=sys.stderr)
            traceback.print_exc()

    passed = len(checks) - failures - skipped
    print("{} passed, {} skipped, {} failed ({} total)".format(
        passed, skipped, failures, len(checks)
    ))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
