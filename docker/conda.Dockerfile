# Image for one pipeline module, built from that module's env.yaml.
# Built by GitHub Actions (no Docker needed on your servers) and run with
# Singularity/Apptainer:  singularity pull docker://ghcr.io/<owner>/<prefix>-<module>:latest
#
#   docker build -f core/docker/conda.Dockerfile workflow/modules/ingest
#   docker build -f core/docker/conda.Dockerfile --build-arg ENV_FILE=env_r.yaml workflow/modules/ingest
#
# If the module has an R script next to the env file named <env>.post.R
# (e.g. env_r.post.R), it runs after the env is built, for R packages conda
# does not have (CRAN-only packages).
FROM mambaorg/micromamba:1.5.10

# env.yaml, or a module's second environment such as env_r.yaml
ARG ENV_FILE=env.yaml
# Only the env files (and their post-install scripts), so script edits do not rebuild the image
COPY --chown=$MAMBA_USER:$MAMBA_USER env* /tmp/module/
RUN micromamba install -y -n base -f /tmp/module/${ENV_FILE} && \
    post="/tmp/module/${ENV_FILE%.yaml}.post.R" && \
    if [ -f "$post" ]; then /opt/conda/bin/Rscript "$post"; fi && \
    micromamba clean --all --yes

# Singularity's `exec` skips the micromamba entrypoint, so put the env on PATH
ENV PATH=/opt/conda/bin:$PATH
