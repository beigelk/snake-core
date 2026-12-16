"""Pick a module's software environment from ``config["software"]``.

Every module ships one ``env.yaml`` (plus ``env_r.yaml`` when it also has R
scripts). Each file is used three ways,
chosen by ``software.mode``:

``conda``
    Named conda env built once per module by ``envs/create_module_envs.sh``
    (``{prefix}-{module}``). Rules point at the env by name, so Snakemake
    never rebuilds it, and you can ``conda activate`` it to develop or
    ``pip install`` a fix without touching an image.
``container``
    Image ``{registry}/{prefix}-{module}:{tag}`` built from the same
    ``env.yaml`` by GitHub Actions and pulled with Singularity/Apptainer.
    Run Snakemake with ``--sdm apptainer``.
``none``
    Use whatever is on ``PATH``. Handy for tests and quick checks.

Usage in a module's ``.smk``::

    INGEST_ENV = module_env("ingest")
    rule x:
        conda: INGEST_ENV.conda
        container: INGEST_ENV.container
"""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass

_CONDA_ENVS = None  # names and paths of the conda envs, read once per process
MISSING_ENVS = []  # named envs a module needs that do not exist (software.mode: conda)
_WARNED = set()  # optional envs already warned about


def conda_env_names():
    """Names and paths of the existing conda envs, or None when conda cannot be asked.

    Read once per process with ``conda env list --json``. An env's name is
    the last part of its path.
    """
    global _CONDA_ENVS
    if _CONDA_ENVS is None:
        conda = shutil.which("conda")
        if not conda or os.environ.get("SNAKE_SKIP_ENV_CHECK"):
            _CONDA_ENVS = set()
            return None
        try:
            out = subprocess.run([conda, "env", "list", "--json"], capture_output=True, text=True,
                                 timeout=120, check=True).stdout
            paths = json.loads(out).get("envs", [])
        except (OSError, subprocess.SubprocessError, ValueError):
            _CONDA_ENVS = set()
            return None
        _CONDA_ENVS = {os.path.basename(p.rstrip("/")) for p in paths} | set(paths)
    return _CONDA_ENVS or None


def _check_named_env(named, required):
    """Record (required) or warn about (optional) a named conda env that does not exist.

    A missing env otherwise shows up only when its first job runs, as
    "Rscript: command not found": Snakemake's activation of an unknown env
    fails without stopping the job.
    """
    envs = conda_env_names()
    if envs is None or named in envs or (os.sep in named and os.path.isdir(named)):
        return
    if required:
        if named not in MISSING_ENVS:
            MISSING_ENVS.append(named)
    elif named not in _WARNED:
        from snake_core.logging import log_message

        _WARNED.add(named)
        log_message(f"Conda env '{named}' does not exist; jobs that use it will fail "
                    "(bash envs/create_module_envs.sh --missing builds it)", level="WARN")


def missing_envs_message():
    """The start-up error for MISSING_ENVS, or None when every named env exists."""
    if not MISSING_ENVS:
        return None
    return ("These conda envs do not exist yet: " + ", ".join(MISSING_ENVS) + ". Their jobs would fail with "
            "'Rscript: command not found'. Build them from the pipeline folder with\n"
            "    bash envs/create_module_envs.sh --missing\n"
            "(or set software.conda_envs to envs you have; SNAKE_SKIP_ENV_CHECK=1 skips this check)")


@dataclass
class ModuleEnv:
    """The values for a rule's ``conda:`` and ``container:`` directives."""

    conda: object
    container: object


def module_env(module, config, modules_dir, variant="", required=True):
    """Return the ``ModuleEnv`` for one module.

    Args:
        module: Module name, e.g. ``ingest``.
        config: Snakemake config dict. Reads ``software.mode``,
            ``software.env_prefix``, ``software.registry`` and
            ``software.image_tag``.
        modules_dir: Folder holding the modules (to locate ``env.yaml``).
        variant: Optional second environment of the module, e.g. ``r`` for
            the R scripts of a module whose other scripts are Python. Its
            file is ``env_{variant}.yaml`` and its env or image name gets a
            ``-{variant}`` suffix.
        required: In conda mode, a missing named env is recorded in
            ``MISSING_ENVS`` (the Snakefile stops with
            ``missing_envs_message()``); with False it is only a warning, for
            envs that only optional rules use.

    Returns:
        A ``ModuleEnv``. Fields are ``None`` when that mode does not use them,
        which Snakemake treats as "no directive".
    """
    sw = config.get("software", {})
    mode = sw.get("mode", "conda")
    prefix = sw.get("env_prefix", "snake")
    key = f"{module}-{variant}" if variant else module
    env_file = os.path.join(modules_dir, module, f"env_{variant}.yaml" if variant else "env.yaml")

    if mode == "conda":
        named = sw.get("conda_envs", {}).get(key, f"{prefix}-{key}")
        # A path to an env.yaml lets Snakemake build the env itself instead
        if not str(named).endswith((".yaml", ".yml")):
            _check_named_env(str(named), required)
        return ModuleEnv(conda=named, container=None)
    if mode == "conda_yaml":
        return ModuleEnv(conda=env_file, container=None)
    if mode == "container":
        registry = sw.get("registry", "ghcr.io/OWNER").rstrip("/")
        tag = sw.get("image_tag", "latest")
        image = sw.get("images", {}).get(key, f"docker://{registry}/{prefix}-{key}:{tag}")
        return ModuleEnv(conda=None, container=image)
    if mode == "none":
        return ModuleEnv(conda=None, container=None)
    raise ValueError(f"software.mode must be conda, conda_yaml, container or none (got '{mode}')")


def tool_envmodules(tool, config):
    """Return the environment modules a tool loads, from ``software.envmodules``.

    For software that conda cannot provide (e.g. Cell Ranger). A rule lists
    them with ``envmodules: *tool_envmodules("cellranger", config)``; Snakemake
    only loads them with ``--use-envmodules``, which the controller adds
    whenever ``software.envmodules`` has an entry. Unlike ``module_env`` this
    does not depend on ``software.mode``.

    Args:
        tool: Key under ``software.envmodules``, e.g. ``cellranger``.
        config: Snakemake config dict.

    Returns:
        A list of module names such as ``["CellRanger/9.0.1"]`` (empty when
        none are configured).
    """
    mods = config.get("software", {}).get("envmodules", {}).get(tool) or []
    return [mods] if isinstance(mods, str) else list(mods)
