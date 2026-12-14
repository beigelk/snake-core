"""Unit tests for snake-core."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

import pytest  # noqa: E402
from snake_core.docs import check_documented, parse_rules, update_readme  # noqa: E402
from snake_core.paths import ProjectPaths  # noqa: E402
from snake_core.software import module_env  # noqa: E402
from snake_core.targets import collect_targets, flatten  # noqa: E402

SMK = '''
rule documented:
    """Do one thing.

    More detail.
    """
    output: "a"

checkpoint one_line:
    """Single line docstring."""
    output: "b"

rule bare:
    output: "c"
'''


def test_paths():
    p = ProjectPaths({"project": {"name": "demo", "version": "v1"}}, root="/r")
    assert p.output_dir == "output/demo_v1"
    assert p.log("ingest", "fetch", "{dataset}") == "output/demo_v1/logs/ingest/fetch__{dataset}.log"
    assert p.benchmark("m", "r") == "output/demo_v1/benchmarks/m/r.tsv"
    assert p.result("m", "x.h5ad") == "output/demo_v1/results/m/x.h5ad"


def test_software_modes():
    cfg = {"software": {"mode": "conda", "env_prefix": "sb"}}
    assert module_env("ingest", cfg, "/m").conda == "sb-ingest"
    cfg = {"software": {"mode": "container", "env_prefix": "sb", "registry": "ghcr.io/me", "image_tag": "v1"}}
    env = module_env("ingest", cfg, "/m")
    assert env.container == "docker://ghcr.io/me/sb-ingest:v1" and env.conda is None
    assert module_env("ingest", {"software": {"mode": "conda_yaml"}}, "/m").conda == "/m/ingest/env.yaml"
    assert module_env("ingest", {"software": {"mode": "conda_yaml"}}, "/m", "r").conda == "/m/ingest/env_r.yaml"
    assert module_env("ingest", {"software": {"mode": "conda", "env_prefix": "sb"}}, "/m", "r").conda == "sb-ingest-r"
    with pytest.raises(ValueError):
        module_env("x", {"software": {"mode": "pixi"}}, "/m")


def test_docs(tmp_path):
    mod = tmp_path / "demo"
    mod.mkdir()
    (mod / "demo.smk").write_text(SMK)
    (mod / "README.md").write_text("# demo\n<!-- RULES:START -->\n<!-- RULES:END -->\n")
    rules = parse_rules(mod / "demo.smk")
    assert [(k, n, s) for k, n, s, _ in rules] == [
        ("rule", "documented", "Do one thing."),
        ("checkpoint", "one_line", "Single line docstring."),
        ("rule", "bare", ""),
    ]
    assert check_documented(mod / "demo.smk") == ["bare"]
    assert update_readme(str(mod))
    assert "| `documented` | rule | Do one thing. |" in (mod / "README.md").read_text()
    assert not update_readme(str(mod))


def test_collect_targets(tmp_path):
    mod = tmp_path / "m1"
    mod.mkdir()
    (mod / "targets.py").write_text("def targets(config, paths):\n    return [['a', ['b']], 'c', None]\n")
    assert collect_targets(str(tmp_path), ["m1"], {}, None, verbose=False) == ["a", "b", "c"]
    assert flatten([("x",), [], ["y"]]) == ["x", "y"]


def test_report_markdown_table_and_notion_limits():
    import pandas as pd

    from snake_core.report import Report, markdown_table

    df = pd.DataFrame({"a": [1.23456, float("nan")], "b": ["x|y", "z"]})
    text = markdown_table(df, digits=2)
    assert "| 1.23 | x/y |" in text and "|  | z |" in text
    r = Report("T", notion_max_rows=1)
    r.heading("Deep", 5)
    r.table(df)
    assert "##### Deep" in r.markdown() and "### Deep" in r.markdown(notion=True)
    assert "Showing 1 of 2 rows" in r.markdown(notion=True)


def test_tool_envmodules():
    from snake_core.software import tool_envmodules

    assert tool_envmodules("cellranger", {}) == []
    cfg = {"software": {"envmodules": {"cellranger": "CellRanger/9.0.1", "r": ["gcc", "R/4.5.3"]}}}
    assert tool_envmodules("cellranger", cfg) == ["CellRanger/9.0.1"]
    assert tool_envmodules("r", cfg) == ["gcc", "R/4.5.3"]


def test_slurm_job_name():
    from types import SimpleNamespace

    from snake_core.slurm_names import slurm_job_name

    def job(name, wildcards=(), group=False):
        return SimpleNamespace(name=name, wildcards=list(wildcards), is_group=lambda: group)

    prefix = "rat-snake_proj_v1"
    assert slurm_job_name(job("cellranger_multi", ["d1", "25_13_1205"]), prefix) == (
        "cellranger_multi.d1.25_13_1205.rat-snake_proj_v1"
    )
    assert slurm_job_name(job("merge_samples"), prefix) == "merge_samples.rat-snake_proj_v1"
    assert slurm_job_name(job("dotplot", ["d1", "T cells,x"]), prefix) == "dotplot.d1.T_cells_x.rat-snake_proj_v1"
    assert slurm_job_name(job("soupx", ["d1", "S1"]), prefix, array=True) == "soupx.rat-snake_proj_v1"
    assert slurm_job_name(job("g1", group=True), prefix) == "group_g1.rat-snake_proj_v1"


def test_name_slurm_jobs_patches_plugin():
    slurm = pytest.importorskip("snakemake_executor_plugin_slurm")
    from snake_core.slurm_names import name_slurm_jobs

    assert name_slurm_jobs("pipe_proj_v1")
    assert "--user" in slurm.query_job_status_sacct("x") and "--name" not in slurm.query_job_status_sacct("x")
    assert "--user" in slurm.query_job_status_squeue("x")


def test_rule_report_from_records(tmp_path):
    import json

    from snake_core.rule_reports import legend_from_name, load_records, rule_report, script_description

    root = tmp_path / "out"
    (root / "records" / "analysis").mkdir(parents=True)
    res = root / "results" / "analysis" / "de" / "CD4"
    res.mkdir(parents=True)
    (res / "CD4__results_filtered.tsv").write_text("gene\tlog2fc\nA\t1.5\nB\t-2\n")
    (res / "CD4__extra_table.tsv").write_text("x\n1\n")
    script = tmp_path / "de.R"
    script.write_text("# Purpose: Test DE.\n#\n# Description:\n#   Dev notes.\n#\n# Methods:\n#   Genes were\n#   tested.\n# Inputs: x\nlibrary(x)\n")
    for ct, alpha in (("CD4", 0.05), ("CD8", 0.1)):
        rec = {"module": "analysis", "rule": "de", "job": f"de_{ct}", "status": "finished",
               "wildcards": {"celltype": ct}, "params": {"de": {"method": "wilcox", "genes": ["A", "B"]}, "alpha": alpha},
               "input": {"obj": str(root / "obj.qs2")}, "output": {"dir": str(res) if ct == "CD4" else ""},
               "script": str(script), "r_version": "4.5.1", "packages": {"Seurat": "5.1.0"},
               "items": [{"type": "table", "path": str(res / "CD4__results_filtered.tsv"),
                          "caption": "Significant genes."}] if ct == "CD4" else []}
        (root / "records" / "analysis" / f"de_{ct}.json").write_text(json.dumps(rec))
    (root / "records" / "analysis" / "running.json").write_text(json.dumps({"status": "running"}))

    recs = load_records(str(root))
    assert len(recs) == 2
    assert script_description(str(script)) == "Genes were tested."
    assert legend_from_name("a/CD4__extra_table.tsv") == "CD4: extra table"
    md = rule_report(recs, str(root), docstring="Differential expression.").markdown()
    assert "Differential expression." in md and "Genes were tested." in md and "Dev notes" not in md
    assert "`de.method`: wilcox" in md and "`de.genes`: A, B" in md and "`alpha`: 0.1" in md
    assert "Table 1. Significant genes. (2 rows; `results/analysis/de/CD4/CD4__results_filtered.tsv`)" in md
    assert "Table 2. CD4: extra table" in md
    assert "obj.qs2" in md and "| Seurat | 5.1.0 |" in md
