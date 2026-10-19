"""Output-path helpers so every rule in the suite writes to the same layout.

Layout (from racer-snake, one folder per project and version)::

    output/{name}_{version}/
        config/       copy of the config the run used
        logs/         one log per rule and wildcard set, grouped by module
        benchmarks/   Snakemake benchmark tables, grouped by module
        results/      rule outputs, grouped by module
        reports/      HTML, DOCX and Notion-safe DOCX reports

Usage in a Snakefile::

    from snake_core.paths import ProjectPaths
    P = ProjectPaths(config)
    rule x:
        output: P.result("ingest", "{dataset}", "merged.h5ad")
        log:    P.log("ingest", "x", "{dataset}")
"""

import os


class ProjectPaths:
    """Builds paths under ``output/{name}_{version}``.

    Args:
        config: The Snakemake config dict. Reads ``project.name``,
            ``project.version`` and the optional ``project.output_root``
            (default ``output``).
        root: Directory relative paths are resolved against. Defaults to the
            current working directory, which is where the controller script
            starts Snakemake.
    """

    def __init__(self, config, root=None):
        project = config["project"]
        self.root = root or os.getcwd()
        self.project = f"{project['name']}_{project['version']}"
        self.output_root = project.get("output_root", "output")
        self.output_dir = os.path.join(self.output_root, self.project)

    def _join(self, *parts):
        return os.path.join(self.output_dir, *[str(p) for p in parts])

    def result(self, module, *parts):
        """Path under ``results/{module}/``."""
        return self._join("results", module, *parts)

    def log(self, module, rule, *wildcards):
        """Log file ``logs/{module}/{rule}[__{wildcard}...].log``.

        Args:
            module: Module name, e.g. ``ingest``.
            rule: Rule name.
            *wildcards: Wildcard placeholders such as ``"{dataset}"``, joined
                with ``__`` so each job gets its own log.
        """
        name = "__".join([rule, *wildcards])
        return self._join("logs", module, f"{name}.log")

    def benchmark(self, module, rule, *wildcards):
        """Benchmark table ``benchmarks/{module}/{rule}[__...].tsv``."""
        name = "__".join([rule, *wildcards])
        return self._join("benchmarks", module, f"{name}.tsv")

    def report(self, *parts):
        """Path under ``reports/``."""
        return self._join("reports", *parts)

    def config_copy(self):
        """Where the setup module copies the run's config."""
        return self._join("config", "config.yaml")

    def abs(self, path):
        """Absolute version of a path built by this class."""
        return os.path.join(self.root, path)
