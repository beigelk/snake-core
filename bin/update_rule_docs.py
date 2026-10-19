#!/usr/bin/env python3
"""Refresh the rule table in every module README and fail on undocumented rules.

Usage:
    python core/bin/update_rule_docs.py workflow/modules [--check]

``--check`` changes nothing and exits 1 if a README is out of date or a rule
has no docstring (use it in CI).
"""

import argparse
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
from snake_core.docs import check_documented, update_readme  # noqa: E402
from snake_core.logging import log_message  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("modules_dir")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    failed = False
    for name in sorted(os.listdir(args.modules_dir)):
        module_dir = os.path.join(args.modules_dir, name)
        smk = os.path.join(module_dir, f"{name}.smk")
        if not os.path.isfile(smk):
            continue
        missing = check_documented(smk)
        if missing:
            failed = True
            log_message(f"{name}: rules without a docstring: {', '.join(missing)}", level="ERROR")
        if args.check:
            with tempfile.TemporaryDirectory() as tmp:
                copy = os.path.join(tmp, name)
                shutil.copytree(module_dir, copy)
                if update_readme(copy):
                    failed = True
                    log_message(f"{name}: README rule table is out of date", level="ERROR")
        elif update_readme(module_dir):
            log_message(f"{name}: README rule table updated", level="INFO")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
