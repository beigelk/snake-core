# snake-core

Code shared by every pipeline in the snake suite (racer-snake, sunbeam-snake,
rat-snake, ...). Each pipeline includes it as a git submodule at `core/`, so a fix here
reaches every pipeline by updating the submodule.

| Path | What it is |
|---|---|
| `shell/controller.sh` | The racer-snake.sh controller (`-c`, `-r`, `-e`), generalised. A pipeline's own script sets `PIPELINE_NAME`, `SNAKEFILE` and `PROFILES_DIR` and calls `snake_main "$@"`. |
| `shell/log.sh` | `log LEVEL MESSAGE` and `die MESSAGE` |
| `shell/conda_setup.sh` | Creates once, then activates, the env that runs Snakemake. The pipeline sets `RUN_ENV` and `REQ_PKGS`. |
| `python/snake_core/logging.py` | `log_message()` and `redirect_to_log()`, same format as the R and shell helpers |
| `python/snake_core/paths.py` | `ProjectPaths`: the `output/{name}_{version}/{logs,benchmarks,results,reports}` layout |
| `python/snake_core/targets.py` | `collect_targets()`: builds `rule all` from each module's `targets.py` |
| `python/snake_core/software.py` | `module_env()`: a module's conda env or container image from `config.software`; `tool_envmodules()`: environment modules for software conda cannot provide (e.g. Cell Ranger), from `software.envmodules` |
| `python/snake_core/report.py` | `Report`: builds a report as Markdown and renders HTML, DOCX and a Notion-safe DOCX with pandoc (`pypandoc_binary`) |
| `python/snake_core/docs.py`, `bin/update_rule_docs.py` | Builds each module README's rule table from rule docstrings and flags undocumented rules |
| `R/logging.R` | `log_message()`, `redirect_to_log()`, `run_logged()` |
| `R/io.R` | `plot_pdf_and_png()` (with `png_only`), `write_table()`, `replace_ext()` from racer-snake |
| `R/snake_init.R` | `snake_init(snakemake)`: the start of every R script (log, seed, memory option, optional extra library, saves the Snakemake object to `debug/` when `debug: true`) |
| `docker/conda.Dockerfile` | Builds a module image from its `env.yaml`, or `--build-arg ENV_FILE=env_r.yaml` for a second env (used by GitHub Actions); runs `<env>.post.R` after it when present, for CRAN-only R packages |

## Changes from racer-snake

- Arguments after `--` now reach Snakemake (racer-snake.sh rejected them as unknown options).
- `-e` defaults to `local` instead of failing under `set -u`.
- Each run writes its own timestamped log, with `latest.log` pointing at the newest.
- PASS is printed only when Snakemake succeeds, and the script exits with Snakemake's status.
- `conda_setup.sh` passes channels on the command line instead of editing `~/.condarc`, and matches env names exactly.
- `run_logged()` in R now logs messages and warnings before muffling them. Before, `invokeRestart()` ran first and nothing was logged.
- The R `MSG` colour was `\033[77m`, which is not a valid ANSI code.

## Module conventions

Every module folder in a pipeline has the same layout:

```
workflow/modules/<module>/
    README.md        what the module does; the rule table between the RULES markers is generated
    <module>.smk     the rules, each starting with a docstring
    targets.py       targets(config, paths) -> files this module adds to rule all
    scripts/         one script per rule
    lib/             helpers used by this module's scripts
    env.yaml         the module's software (conda env and image)
    env_r.yaml       optional second env (e.g. the module's R scripts); module_env(..., variant="r")
```

## Tests

```
python -m pytest tests
```
