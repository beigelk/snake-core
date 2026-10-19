# Image for one pipeline module, built from that module's env.yaml.
# Built by GitHub Actions (no Docker needed on your servers) and run with
# Singularity/Apptainer:  singularity pull docker://ghcr.io/<owner>/<prefix>-<module>:latest
#
#   docker build -f core/docker/conda.Dockerfile workflow/modules/ingest
FROM mambaorg/micromamba:1.5.10

COPY --chown=$MAMBA_USER:$MAMBA_USER env.yaml /tmp/env.yaml
RUN micromamba install -y -n base -f /tmp/env.yaml && \
    micromamba clean --all --yes

# Singularity's `exec` skips the micromamba entrypoint, so put the env on PATH
ENV PATH=/opt/conda/bin:$PATH
