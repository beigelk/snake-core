"""Pick a module's software environment from ``config["software"]``.

Every module ships one ``env.yaml``. That single file is used three ways,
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


def module_env(module, config, modules_dir):
    """Return the ``ModuleEnv`` for one module.

    Args:
        module: Module name, e.g. ``ingest``.
        config: Snakemake config dict. Reads ``software.mode``,
            ``software.env_prefix``, ``software.registry`` and
            ``software.image_tag``.
        modules_dir: Folder holding the modules (to locate ``env.yaml``).

    Returns:
        A ``ModuleEnv``. Fields are ``None`` when that mode does not use them,
        which Snakemake treats as "no directive".
    """
    sw = config.get("software", {})
    mode = sw.get("mode", "conda")
    prefix = sw.get("env_prefix", "snake")
    env_file = os.path.join(modules_dir, module, "env.yaml")

    if mode == "conda":
        named = sw.get("conda_envs", {}).get(module, f"{prefix}-{module}")
        # A path to an env.yaml lets Snakemake build the env itself instead
        return ModuleEnv(conda=named, container=None)
    if mode == "conda_yaml":
        return ModuleEnv(conda=env_file, container=None)
    if mode == "container":
        registry = sw.get("registry", "ghcr.io/OWNER").rstrip("/")
        tag = sw.get("image_tag", "latest")
        image = sw.get("images", {}).get(module, f"docker://{registry}/{prefix}-{module}:{tag}")
        return ModuleEnv(conda=None, container=image)
    if mode == "none":
        return ModuleEnv(conda=None, container=None)
    raise ValueError(f"software.mode must be conda, conda_yaml, container or none (got '{mode}')")
