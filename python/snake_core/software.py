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

import os
from dataclasses import dataclass


@dataclass
class ModuleEnv:
    """The values for a rule's ``conda:`` and ``container:`` directives."""

    conda: object
    container: object


def module_env(module, config, modules_dir, variant=""):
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
