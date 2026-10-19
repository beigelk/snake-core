"""snake-core: code shared by every pipeline in the snake suite.

Modules:
    logging   coloured, timestamped log lines (matches R/logging.R and shell/log.sh)
    paths     output/{name}_{version} layout helpers
    targets   collect each module's targets for rule all
    software  pick a module's conda env or container image from config
    docs      build README rule tables from rule docstrings
"""

__version__ = "0.1.0"
