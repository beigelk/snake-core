"""Coloured, timestamped log messages shared by every pipeline in the suite.

The format matches the R helper in ``R/logging.R`` and the ``log()`` function
in ``shell/log.sh``, so Snakefile, Python, R and shell output all line up in
one log file::

    [2026-10-19 14:02:11] [ INFO] Reading counts for sample S1

Usage::

    from snake_core.logging import log_message, redirect_to_log
    redirect_to_log(snakemake.log[0])
    log_message("Starting", level="START")
"""

import sys
from datetime import datetime

# ANSI colours per level (same table as racer-snake's utils.py)
COLORS = {
    "START": "\033[33m",
    "INFO": "\033[97m",
    "PLOT": "\033[38;5;240m",
    "WARN": "\033[38;5;208m",
    "ERROR": "\033[31m",
    "DEBUG": "\033[34m",
    "MSG": "\033[37m",
    "DONE": "\033[32m",
    "PASS": "\033[32m",
}
RESET = "\033[0m"


def log_message(msg, level="INFO", stream=None):
    """Print a timestamped, coloured log line.

    Args:
        msg: Message text.
        level: One of the keys of ``COLORS`` (case-insensitive). Unknown
            levels are printed in light grey.
        stream: File-like object to write to. Defaults to ``sys.stdout`` at
            call time, so it follows ``redirect_to_log``.

    Returns:
        None. Called for its side effect.
    """
    stream = stream or sys.stdout
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    level = level.upper()
    color = COLORS.get(level, "\033[37m")
    print(f"{RESET}{color}[{timestamp}] [{level:>5}] {msg}{RESET}", file=stream, flush=True)


def redirect_to_log(log_path):
    """Send stdout and stderr of the current script to a log file.

    Snakemake ``script:`` rules do not capture output on their own; call this
    first thing in a script so tracebacks also land in ``snakemake.log[0]``.

    Args:
        log_path: Path of the rule's log file. Opened in append mode so a
            wrapper's earlier lines are kept.

    Returns:
        The open file handle (kept open for the life of the script).
    """
    handle = open(log_path, "a", buffering=1)
    sys.stdout = handle
    sys.stderr = handle
    return handle
