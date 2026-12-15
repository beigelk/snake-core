#!/usr/bin/env bash
# ──────────────────────────────────────────────────────────────────────────────
# controller.sh: the racer-snake.sh controller, shared by every pipeline.
#
# A pipeline's own controller (e.g. sunbeam-snake.sh) sets a few variables and
# calls snake_main with the user's arguments:
#
#   PIPELINE_NAME="sunbeam-snake"
#   SNAKEFILE="workflow/Snakefile"
#   PROFILES_DIR="profiles"
#   source core/shell/controller.sh
#   snake_main "$@"
#
# Flags (same as racer-snake):
#   -c, --config FILE      config YAML (required)
#   -r, --runtype MODE     run | dry-run (default) | unlock | report | jobs
#   -e, --executor NAME    local (default) | slurm, i.e. a folder in PROFILES_DIR
#   -s, --skip-env         do not source envs/conda_setup.sh (use the active env)
#   --                     everything after this goes to snakemake unchanged
#
# Fixes compared with racer-snake.sh:
#   - Arguments after "--" reach snakemake (they were rejected as unknown).
#   - The executor defaults to "local" instead of failing under set -u.
#   - Messages say YAML, not JSON.
#   - Each run gets its own timestamped log (latest.log points at the newest)
#     instead of overwriting the last one.
#   - The exit status is Snakemake's, so PASS is only printed on success.
#   - software.mode in the config picks --sdm (conda / apptainer / none), and
#     software.envmodules adds --use-envmodules.
#   - TMPDIR (tmp/), XDG_CACHE_HOME (.snakemake/cache/) and the Apptainer
#     cache are in the pipeline folder, not /tmp, ~/.cache and ~/.apptainer,
#     so runs do not fill the home quota; a warning says when conda keeps
#     envs or packages under $HOME.
#   - With -e slurm, --slurm-jobname-prefix is <pipeline>_<project>; a
#     pipeline that calls snake_core.slurm_names.name_slurm_jobs names each
#     job <rule>.<wildcards>.<pipeline>_<project> instead. "-r jobs" lists the
#     project's Slurm jobs.
# ──────────────────────────────────────────────────────────────────────────────

CORE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "${CORE_DIR}/shell/log.sh"

# snake_usage
#   Print the usage text.
snake_usage() {
    cat <<EOF
Usage: $0 -c <config.yaml> [-r run|dry-run|unlock|report|jobs] [-e local|slurm] [-s] [-- <snakemake args>]

Examples:
  bash $0 -c config/config.yaml                      # dry run, local
  bash $0 -c config/config.yaml -r run -e slurm
  bash $0 -c config/config.yaml -r run -- --until merge_samples
  bash $0 -c config/config.yaml -r jobs              # this project's Slurm jobs
EOF
}

# snake_slurm_prefix PIPELINE PROJECT
#   Echo the Slurm job name prefix: "<pipeline>_<project>" with characters
#   other than letters, digits, _ and - replaced by _, cut to 50 characters
#   (the limits of the Slurm executor's --slurm-jobname-prefix).
snake_slurm_prefix() {
    local prefix="${1}_${2}"
    prefix="${prefix//[^A-Za-z0-9_-]/_}"
    echo "${prefix:0:50}"
}

# snake_jobs PREFIX
#   List the user's queued and running Slurm jobs of this project: those named
#   "<rule>.<wildcards>.<PREFIX>" (see python/snake_core/slurm_names.py) or,
#   if a pipeline does not rename its jobs, "<PREFIX>_<run id>".
snake_jobs() {
    local prefix="$1"
    command -v squeue >/dev/null 2>&1 || die "'squeue' is not on PATH (run this on the cluster)"
    squeue -u "${USER:-$(id -un)}" --noheader --format '%i|%T|%M|%l|%C|%m|%R|%j|%k' |
        awk -F'|' -v p="$prefix" '
            BEGIN { printf "%-12s %-9s %-11s %-11s %-4s %-7s %-20s %s\n", "JOBID", "STATE", "TIME", "LIMIT", "CPUS", "MEM", "NODE/REASON", "JOB NAME" }
            {
                name = $8; s = "." p
                if (index(name, p "_") == 1) {
                    name = $9; sub(/^rule_/, "", name); sub(/_wildcards_/, " ", name)
                } else if (length(name) < length(s) || substr(name, length(name) - length(s) + 1) != s) {
                    next
                } else {
                    name = substr(name, 1, length(name) - length(s))
                }
                printf "%-12s %-9s %-11s %-11s %-4s %-7s %-20s %s\n", $1, $2, $3, $4, $5, $6, $7, name
                n++
            }
            END { if (!n) print "(no running or queued jobs for " p ")" }'
}

# snake_profile_dir EXECUTOR
#   Echo the profile folder for an executor, or exit if it does not exist.
snake_profile_dir() {
    local dir="${PROFILES_DIR}/$1"
    [[ -d "$dir" ]] || die "Unknown executor: $1 (no folder ${dir})"
    echo "$dir"
}

# snake_sdm_args CONFIG
#   Echo the --sdm and apptainer flags for software.mode in CONFIG.
snake_sdm_args() {
    local config=$1 mode binds gpu args=""
    mode=$(yq -r '.software.mode // "conda"' "$config")
    case "$mode" in
        conda|conda_yaml)
            args="--sdm conda"
            ;;
        container)
            binds=$(yq -r '(.software.bind // []) | join(",")' "$config")
            gpu=$(yq -r '.software.gpu // false' "$config")
            args="--sdm apptainer"
            local apptainer_args="--cleanenv --env PYTHONPATH=${PYTHONPATH:-} --env SNAKE_CORE=${CORE_DIR}"
            [[ -n "$binds" ]] && apptainer_args+=" --bind ${binds}"
            [[ "$gpu" == "true" ]] && apptainer_args+=" --nv"
            args+=" --apptainer-args '${apptainer_args}'"
            ;;
        none)
            args=""
            ;;
        *)
            die "software.mode must be conda, conda_yaml, container or none (got '$mode')"
            ;;
    esac
    # Tools outside conda (e.g. Cell Ranger) can come from environment modules
    if [[ "$(yq -r '(.software.envmodules // {}) | length' "$config")" != "0" ]]; then
        args+=" --use-envmodules"
    fi
    echo "$args"
}

# snake_warn_home_conda
#   Warn when conda keeps envs or packages under $HOME (often a small, shared
#   quota). Both can be moved with envs_dirs / pkgs_dirs in ~/.condarc.
snake_warn_home_conda() {
    command -v conda >/dev/null 2>&1 || return 0
    local first_env first_pkg
    first_env=$(conda config --show envs_dirs 2>/dev/null | awk '/^ *- /{print $2; exit}')
    first_pkg=$(conda config --show pkgs_dirs 2>/dev/null | awk '/^ *- /{print $2; exit}')
    for d in "$first_env" "$first_pkg"; do
        if [[ -n "$d" && "$d" == "$HOME"* ]]; then
            log "WARN" "conda writes envs/packages under your home folder (${d}). To move them, add to ~/.condarc:"
            log "WARN" "  envs_dirs: [/path/with/space/conda/envs]   pkgs_dirs: [/path/with/space/conda/pkgs]"
            return 0
        fi
    done
}

# snake_main ARGS...
#   Parse flags, set up the environment and run Snakemake.
snake_main() {
    set -euo pipefail
    : "${PIPELINE_NAME:?}" "${SNAKEFILE:?}" "${PROFILES_DIR:?}"

    local config="" runtype="dry-run" executor="local" skip_env=false
    local snakemake_args=()

    while [[ $# -gt 0 ]]; do
        case "$1" in
            -c|--config)   config="$2"; shift 2 ;;
            -r|--runtype)  runtype="$2"; shift 2 ;;
            -e|--executor) executor="$2"; shift 2 ;;
            -s|--skip-env) skip_env=true; shift ;;
            -h|--help)     snake_usage; exit 0 ;;
            --)            shift; snakemake_args=("$@"); break ;;
            *)             snake_usage; die "Unknown option: $1 (put Snakemake arguments after --)" ;;
        esac
    done

    [[ -n "$config" ]] || { snake_usage; die "Missing -c argument"; }
    [[ -f "$config" ]] || die "File not found: $config"
    case "$runtype" in run|dry-run|unlock|report|jobs) ;; *) die "Invalid runtype: $runtype (allowed: run, dry-run, unlock, report, jobs)" ;; esac

    if [[ "$runtype" == jobs ]]; then
        command -v yq >/dev/null 2>&1 || die "'yq' is required but not installed."
        local name version
        name=$(yq -r '.project.name // ""' "$config" | xargs)
        version=$(yq -r '.project.version // "v0.1.0"' "$config" | xargs)
        snake_jobs "$(snake_slurm_prefix "$PIPELINE_NAME" "${name}_${version}")"
        return
    fi

    # Environment that runs Snakemake
    if [[ "$skip_env" == false && -f envs/conda_setup.sh ]]; then
        source envs/conda_setup.sh
        export PATH="$CONDA_PREFIX/bin:$PATH"
    fi
    command -v snakemake >/dev/null 2>&1 || die "'snakemake' is not on PATH"
    command -v yq >/dev/null 2>&1 || die "'yq' is required but not installed."

    export TMPDIR="${TMPDIR_OVERRIDE:-$PWD/tmp}"
    mkdir -p "$TMPDIR"
    # Snakemake (and the tools it runs) keep caches under XDG_CACHE_HOME, which
    # defaults to ~/.cache. Every job adds a source-cache folder there, and jobs
    # that are cancelled never remove theirs, which can fill a small home
    # quota. Keep caches in the pipeline folder instead (CACHE_DIR_OVERRIDE
    # picks another place).
    export XDG_CACHE_HOME="${CACHE_DIR_OVERRIDE:-$PWD/.snakemake/cache}"
    mkdir -p "$XDG_CACHE_HOME"
    # Images pulled for software.mode: container (Apptainer/Singularity cache
    # in ~/.apptainer otherwise); a cache dir you already set is kept
    export APPTAINER_CACHEDIR="${APPTAINER_CACHEDIR:-$XDG_CACHE_HOME/apptainer}"
    export SINGULARITY_CACHEDIR="${SINGULARITY_CACHEDIR:-$APPTAINER_CACHEDIR}"
    snake_warn_home_conda
    # R in the conda envs / images only uses its own packages: R_LIBS and
    # R_LIBS_USER (e.g. from `module load R`, ~/.bashrc, or the default
    # ~/R/<platform>-library/<version>) would put packages built for another
    # R first on .libPaths() and break loading (e.g. "unable to load shared
    # object .../magrittr.so"). software.r_library still adds a library on
    # purpose. Your ~/.Rprofile and ~/.Renviron are skipped too: one that
    # activates renv (or sets a library) swaps in another package library.
    # Set KEEP_R_LIBS=1 to keep all of them.
    if [[ "$(yq -r '.software.mode // "conda"' "$config")" != none && -z "${KEEP_R_LIBS:-}" ]]; then
        [[ -n "${R_LIBS:-}${R_LIBS_USER:-}" ]] && log "INFO" "Ignoring R_LIBS/R_LIBS_USER from your shell so R uses the conda env's packages (KEEP_R_LIBS=1 keeps them)"
        unset R_LIBS
        # a folder that does not exist: R then skips the user library
        export R_LIBS_USER="$PWD/.snakemake/no-r-user-library"
        # empty startup files instead of ~/.Rprofile, ~/.Renviron (and a project .Rprofile)
        export R_PROFILE_USER=/dev/null R_ENVIRON_USER=/dev/null
    fi
    export SNAKE_CORE="$CORE_DIR"
    export PYTHONPATH="${CORE_DIR}/python${PYTHONPATH:+:$PYTHONPATH}"

    # Project name and version
    log "INFO" "Reading project configuration from: $config"
    yq -e '.' "$config" >/dev/null 2>&1 || die "Invalid YAML file: $config"
    local project_name project_version output_root project
    project_name=$(yq -r '.project.name // ""' "$config" | xargs)
    project_version=$(yq -r '.project.version // "v0.1.0"' "$config" | xargs)
    output_root=$(yq -r '.project.output_root // "output"' "$config" | xargs)
    [[ -n "$project_name" ]] || die "'project.name' not found or is empty in $config"
    project="${project_name}_${project_version}"

    local log_dir="${output_root}/${project}/logs"
    mkdir -p "$log_dir"
    local stamp log_file
    stamp=$(date '+%Y-%m-%d_%H.%M.%S')
    log_file="${log_dir}/${PIPELINE_NAME}_${stamp}_${runtype}.log"
    ln -sfn "$(basename "$log_file")" "${log_dir}/latest.log"

    local profile_dir mode_flags
    profile_dir=$(snake_profile_dir "$executor")
    mode_flags=$(snake_sdm_args "$config")

    local run_flags=""
    case "$runtype" in
        run)     run_flags="" ;;
        dry-run) run_flags="--dry-run" ;;
        unlock)  run_flags="--unlock" ;;
        report)  run_flags="--report ${output_root}/${project}/reports/${PIPELINE_NAME}_provenance.html" ;;
    esac

    log "INFO" "Running ${PIPELINE_NAME} Snakemake pipeline"
    log "INFO" "    Project     : $project_name ($project_version)"
    log "INFO" "    Profile     : $profile_dir"
    log "INFO" "    Run type    : $runtype"
    log "INFO" "    Config file : $config"
    log "INFO" "    Software    : $(yq -r '.software.mode // "conda"' "$config")"
    log "INFO" "    Log file    : $log_file"
    log "START" "Starting ${PIPELINE_NAME} in '$runtype' mode"

    local extra=""
    if [[ ${#snakemake_args[@]} -gt 0 ]]; then
        extra=$(printf '%q ' "${snakemake_args[@]}")
    fi
    # Slurm job names: "<pipeline>_<project>_<run id>", unless set already
    if [[ "$executor" == slurm && " ${snakemake_args[*]} " != *" --slurm-jobname-prefix"* ]] \
        && ! grep -q '^slurm-jobname-prefix' "${profile_dir}/config.yaml" 2>/dev/null; then
        extra+="--slurm-jobname-prefix $(snake_slurm_prefix "$PIPELINE_NAME" "$project") "
        log "INFO" "    Slurm jobs  : $(snake_slurm_prefix "$PIPELINE_NAME" "$project")_<run id> (list them with -r jobs)"
    fi
    local cmd="snakemake --snakefile '${SNAKEFILE}' --profile '${profile_dir}' --configfile '${config}' ${run_flags} ${mode_flags} --printshellcmds --keep-incomplete ${extra}"

    # `script` keeps Snakemake's colours in the terminal; fall back to bash -c
    local status=0
    if command -v script >/dev/null 2>&1; then
        script -q -e -c "$cmd" /dev/null | tee "$log_file" || status=$?
    else
        bash -c "$cmd" 2>&1 | tee "$log_file" || status=$?
    fi

    if [[ $status -eq 0 ]]; then
        log "PASS" "${PIPELINE_NAME} finished successfully."
    else
        log "ERROR" "${PIPELINE_NAME} failed (exit ${status}). See ${log_file}"
    fi
    return $status
}
