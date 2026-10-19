#!/usr/bin/env bash
# ──────────────────────────────────────────────────────────────────────────────
# conda_setup.sh: create (once) and activate the env that runs Snakemake.
#
# Generalised from racer-snake's envs/conda_setup.sh. A pipeline's own
# envs/conda_setup.sh sets RUN_ENV and REQ_PKGS, then sources this file:
#
#   RUN_ENV="smk-v9.17.2__sunbeam__v1"
#   REQ_PKGS=("snakemake=9.17.2" "snakemake-executor-plugin-slurm" "yq")
#   source core/shell/conda_setup.sh
#
# Works with conda or mamba, and needs no sudo. The env only holds Snakemake
# and small command-line tools; analysis software lives in per-module envs
# or images (see core/python/snake_core/software.py).
# ──────────────────────────────────────────────────────────────────────────────

: "${RUN_ENV:?RUN_ENV must be set before sourcing conda_setup.sh}"

if ! declare -p REQ_PKGS >/dev/null 2>&1; then
    echo "REQ_PKGS must be set before sourcing conda_setup.sh" >&2
    return 1 2>/dev/null || exit 1
fi

# find_in_conda_env NAME
#   True if a conda env called NAME exists.
#   Source: https://stackoverflow.com/a/70598193 (CC BY-SA 4.0), matched on the
#   whole name so "env" does not match "env2".
find_in_conda_env() {
    conda env list | awk '{print $1}' | grep -qx "$1"
}

# Initialise conda for this shell
source "$(conda info --base)/etc/profile.d/conda.sh"

if find_in_conda_env "${RUN_ENV}"; then
    conda activate "${RUN_ENV}"
else
    # Channels are passed on the command line so your ~/.condarc is not changed
    solver=conda
    command -v mamba >/dev/null 2>&1 && solver=mamba
    "$solver" create -n "${RUN_ENV}" \
        --override-channels -c conda-forge -c bioconda \
        --strict-channel-priority \
        "${REQ_PKGS[@]}" \
        -y
    conda activate "${RUN_ENV}"
fi
