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


def test_python_job_export_runs(tmp_path):
    import json
    import subprocess

    pytest.importorskip("snakemake")
    try:
        from snakemake.io import Namedlist
    except ImportError:
        from snakemake.io.container import Namedlist

    from snake_core import job

    scripts = tmp_path / "pipe" / "workflow" / "modules" / "m" / "scripts"
    scripts.mkdir(parents=True)
    script = scripts / "s.py"
    script.write_text('"""s: test.\n\nMethods:\n    Values were written.\n"""\n'
                      "from snake_core.job import start_job, record_figure\n"
                      "start_job(snakemake)\n"
                      "open(snakemake.output.out, 'w').write(str(snakemake.params.n) + snakemake.input[0])\n")
    root = str(tmp_path / "out")
    inp = os.path.join(root, "results", "in.txt")

    def nl(**kw):
        return Namedlist(fromdict=kw)

    class Smk:
        input = nl(a=inp)
        output = nl(out=os.path.join(root, "results", "m", "out.txt"))
        params = nl(n=3, opts={"k": [1, 2], "flag": True})
        wildcards = nl(sample="S1")
        resources = nl(mem_mb=100)
        log = [os.path.join(root, "logs", "m", "s__S1.log")]
        threads = 1
        rule = "s"
        config = {"project": {"name": "p"}, "export": {}}
        scriptdir = str(scripts)

    assert job.py_code("out/p/x.tsv", os.path.abspath("out/p")) == "os.path.join(OUT, 'x.tsv')"
    assert job.py_code("other", os.path.abspath("out/p")) == "'other'"
    loc = job.job_location(Smk.log[0])
    assert loc == {"root": root, "module": "m", "job": "s__S1"}
    job.start_job_record(Smk, loc, str(script))
    job.record_figure(os.path.join(root, "f.png"), "A figure.")
    rec = json.load(open(os.path.join(root, "records", "m", "s__S1.json")))
    assert rec["params"]["opts"] == {"k": [1, 2], "flag": True} and rec["items"][0]["caption"] == "A figure."
    job._JOB["file"] = None  # do not finish this test process's record at exit

    dest = job.export_py_job(Smk, loc, str(script))
    text = open(dest).read()
    assert "os.path.join(OUT, 'results/in.txt')" in text and "os.path.join(RERUN, 'results/m/out.txt')" in text
    os.makedirs(os.path.dirname(inp))
    open(inp, "w").write("x")
    subprocess.run([sys.executable, dest], check=True, cwd=tmp_path)
    assert open(os.path.join(root, "rerun", "results", "m", "out.txt")).read() == "3" + inp

    from snake_core.rule_reports import script_description
    assert script_description(str(script)) == "Values were written."


def test_missing_named_conda_env_is_reported(tmp_path, monkeypatch):
    import snake_core.software as sw

    fake = tmp_path / "conda"
    fake.write_text('#!/bin/sh\necho \'{"envs": ["/opt/conda", "/opt/conda/envs/sb-ingest"]}\'\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv("SNAKE_SKIP_ENV_CHECK", raising=False)
    monkeypatch.setattr(sw, "_CONDA_ENVS", None)
    monkeypatch.setattr(sw, "MISSING_ENVS", [])
    cfg = {"software": {"mode": "conda", "env_prefix": "sb"}}
    sw.module_env("ingest", cfg, "/m")
    assert sw.missing_envs_message() is None
    sw.module_env("qc", cfg, "/m", "r")
    sw.module_env("qc", cfg, "/m", "r")
    sw.module_env("extra", cfg, "/m", required=False)  # optional: a warning only
    assert sw.MISSING_ENVS == ["sb-qc-r"]
    assert "create_module_envs.sh --missing" in sw.missing_envs_message()
