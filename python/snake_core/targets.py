"""Collect the final outputs of each module into one list for ``rule all``.

racer-snake builds ``output_files`` by hand in the Snakefile. Here each module
owns a ``targets.py`` with one function::

    def targets(config, paths):
        '''Return the files this module adds to rule all.'''
        return [...]

and the Snakefile calls ``collect_targets`` for the modules switched on in
``config["modules"]``. Adding a module never means editing the target list.
"""

import importlib.util
import os

from snake_core.logging import log_message


def _load_module_targets(module_dir):
    path = os.path.join(module_dir, "targets.py")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Module has no targets.py: {module_dir}")
    spec = importlib.util.spec_from_file_location(f"targets_{os.path.basename(module_dir)}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "targets"):
        raise AttributeError(f"{path} must define targets(config, paths)")
    return mod.targets


def flatten(items):
    """Flatten nested lists or tuples of paths into one list of strings."""
    out = []
    for item in items:
        if isinstance(item, (list, tuple)):
            out.extend(flatten(item))
        elif item:
            out.append(item)
    return out


def collect_targets(modules_dir, enabled, config, paths, verbose=True):
    """Return the combined targets of every enabled module.

    Args:
        modules_dir: Folder holding one sub-folder per module.
        enabled: Module names in the order they should be collected.
        config: Snakemake config dict, passed through to each module.
        paths: A ``ProjectPaths`` instance, passed through to each module.
        verbose: Log how many targets each module adds.

    Returns:
        A flat list of output paths.
    """
    all_targets = []
    for name in enabled:
        fn = _load_module_targets(os.path.join(modules_dir, name))
        module_targets = flatten(fn(config, paths))
        if verbose:
            log_message(f"Module '{name}' adds {len(module_targets)} target(s) to rule all", level="DEBUG")
        all_targets.extend(module_targets)
    return all_targets
