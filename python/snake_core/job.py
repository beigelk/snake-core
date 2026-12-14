"""Start of every Python script: log, job record and standalone copy.

The Python twin of ``R/snake_init.R`` + ``R/record.R`` + ``R/export.R``.
``start_job(snakemake)`` at the top of a script (in place of
``redirect_to_log(snakemake.log[0])``):

- sends stdout and stderr to the rule's log;
- writes ``<output>/records/<module>/<job>.json``: rule, wildcards, inputs,
  outputs, params, Python and package versions, and the figures and tables
  the job wrote with their legends (``record_figure()``, ``record_table()``,
  ``record_note()``), read by ``rule_reports.build_rule_reports()``;
- writes ``<output>/reproduce/<module>/<job>.py``: the job as a plain Python
  script, with every input, output, param and config value written out and
  the rule's script unchanged below. Re-running it writes under
  ``<output>/rerun/``. The script's module folder (``scripts/``, ``lib/``)
  and ``core/python`` are copied next to it.

Config (``export:``): ``r_scripts: false`` turns the standalone copies off
(the key is shared with R), ``reports: false`` the records.

Usage::

    from snake_core.job import start_job, record_figure
    start_job(snakemake)
    ...
    fig.savefig(snakemake.output.figure, dpi=150)
    record_figure(snakemake.output.figure, "UMAP of the integrated cells, coloured by batch.")
"""

import atexit
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

from snake_core.logging import log_message, redirect_to_log

_JOB = {"file": None, "record": None, "items": []}
_LOG_RE = re.compile(r"^(.*)/logs/([^/]+)/([^/]+)\.log$")


def job_location(log_path):
    """``{root, module, job}`` from a log path ``<root>/logs/<module>/<job>.log``, or None."""
    m = _LOG_RE.match(os.path.abspath(log_path))
    return dict(root=m.group(1), module=m.group(2), job=m.group(3)) if m else None


def running_script(smk):
    """The rule's script (not Snakemake's temporary copy of it), or None."""
    main = getattr(sys.modules.get("__main__"), "__file__", None) or (sys.argv[0] if sys.argv else "")
    name = re.sub(r"^tmp[^.]*\.", "", os.path.basename(main or ""))
    path = os.path.join(getattr(smk, "scriptdir", "") or "", name)
    return path if name and os.path.exists(path) else None


def _named(nl):
    """The named entries of a Snakemake Namedlist (or dict) as a plain dict."""
    if nl is None:
        return {}
    if isinstance(nl, dict):
        return dict(nl)
    try:
        return {k: (list(v) if isinstance(v, list) else v) for k, v in nl.items()}
    except AttributeError:
        return {}


def _plain(x):
    """JSON-safe copy of a value."""
    return json.loads(json.dumps(x, default=str))


def _write_record():
    if not _JOB["file"]:
        return
    rec = dict(_JOB["record"], items=_JOB["items"])
    tmp = _JOB["file"] + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(rec, fh, indent=1, default=str)
    os.replace(tmp, _JOB["file"])


def _imported_names(script):
    """Top-level module names a script imports (None if it cannot be read)."""
    import ast

    try:
        with open(script) as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError, ValueError, TypeError):
        return None
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names


def _packages(script=None):
    """Versions of the third-party packages the script imports (all imported ones if unknown)."""
    try:
        from importlib.metadata import packages_distributions, version
    except ImportError:  # Python < 3.10
        return {}
    dists = packages_distributions()
    wanted = _imported_names(script) if script else None
    tops = wanted if wanted else {m.split(".")[0] for m in list(sys.modules)}
    out = {}
    for top in sorted(tops):
        if top.startswith("_") or top in ("snake_core",) or top not in sys.modules:
            continue
        for dist in dists.get(top, []):
            try:
                out[dist] = version(dist)
            except Exception:  # noqa: BLE001
                pass
    return out


def _finish():
    if not _JOB["file"]:
        return
    _JOB["record"]["status"] = "failed" if getattr(sys, "last_type", None) or _JOB.get("failed") else "finished"
    _JOB["record"]["finished"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _JOB["record"]["packages"] = _packages(_JOB["record"].get("script"))
    try:
        _write_record()
    except OSError:
        pass


def _excepthook(kind, value, tb):
    _JOB["failed"] = True
    sys.__excepthook__(kind, value, tb)


def start_job_record(smk, loc, script=None):
    """Start ``records/<module>/<job>.json``; it is completed when the script ends."""
    _JOB["file"] = os.path.join(loc["root"], "records", loc["module"], loc["job"] + ".json")
    os.makedirs(os.path.dirname(_JOB["file"]), exist_ok=True)
    _JOB["items"] = []
    _JOB["record"] = _plain(dict(
        module=loc["module"], rule=smk.rule, job=loc["job"],
        wildcards=_named(smk.wildcards), input=_named(smk.input), output=_named(smk.output),
        params=_named(smk.params), threads=smk.threads, script=script or "",
        language="Python", version=sys.version.split()[0],
        started=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), status="running", packages={},
    ))
    _write_record()
    sys.excepthook = _excepthook
    atexit.register(_finish)


def record_item(kind, path=None, caption=None):
    """Add a figure, table or note to the job's record."""
    if not _JOB["file"]:
        return
    _JOB["items"].append({"type": kind, "path": os.path.abspath(path) if path else None, "caption": caption or ""})
    _write_record()


def record_figure(path, caption=None):
    """Record a figure the job saved, with its legend."""
    record_item("figure", path, caption)


def record_table(path, caption=None):
    """Record a table (TSV) the job wrote, with its legend."""
    record_item("table", path, caption)


def record_note(text):
    """Add a sentence or paragraph to the methods section of the rule's report."""
    record_item("note", None, text)


def py_code(x, root, var="OUT", indent=0):
    """Python code for a value; paths under ``root`` become ``os.path.join(var, ...)``."""
    pad = " " * (indent + 4)
    if isinstance(x, str):
        full = os.path.abspath(x) if x and not x.startswith("/") and "\n" not in x else x
        if full == root:
            return var
        if full.startswith(root.rstrip("/") + "/"):
            return f"os.path.join({var}, {os.path.relpath(full, root)!r})"
        return repr(x)
    if isinstance(x, dict):
        if not x:
            return "{}"
        items = [f"{pad}{k!r}: {py_code(v, root, var, indent + 4)}," for k, v in x.items()]
        return "{\n" + "\n".join(items) + "\n" + " " * indent + "}"
    if isinstance(x, (list, tuple)):
        if not x:
            return "[]"
        parts = [py_code(v, root, var, indent + 4) for v in x]
        one = "[" + ", ".join(parts) + "]"
        if len(one) < 90 and "\n" not in one:
            return one
        return "[\n" + "\n".join(f"{pad}{p}," for p in parts) + "\n" + " " * indent + "]"
    if isinstance(x, (bool, int, float)) or x is None:
        return repr(x)
    return repr(str(x))


def _copy_tree(src, dst, exts=(".py", ".R", ".yaml", ".json", ".tsv", ".csv")):
    """Copy the files of a folder (recursively), skipping unchanged ones."""
    if not os.path.isdir(src):
        return
    for d, dirs, files in os.walk(src):
        dirs[:] = [x for x in dirs if not x.startswith((".", "__pycache__"))]
        for f in files:
            if not f.endswith(exts):
                continue
            s = os.path.join(d, f)
            t = os.path.join(dst, os.path.relpath(s, src))
            if os.path.exists(t) and filecmp.cmp(s, t, shallow=False):
                continue
            os.makedirs(os.path.dirname(t), exist_ok=True)
            tmp = t + f".tmp{os.getpid()}"
            shutil.copyfile(s, tmp)
            os.replace(tmp, t)


_SHIM = '''
class Namedlist(list):
    """The parts of Snakemake's Namedlist that scripts use: by position, .name, ["name"]."""

    def __init__(self, items=None, **named):
        super().__init__(items if items is not None else
                         [x for v in named.values() for x in (v if isinstance(v, list) else [v])])
        self._names = dict(named)

    def __getattr__(self, name):
        try:
            return self.__dict__["_names"][name]
        except KeyError:
            raise AttributeError(name) from None

    def __getitem__(self, key):
        return self._names[key] if isinstance(key, str) else super().__getitem__(key)

    def get(self, key, default=None):
        return self._names.get(key, default)

    def keys(self):
        return self._names.keys()

    def items(self):
        return self._names.items()


class Snakemake:
    """Stand-in for the ``snakemake`` object Snakemake gives Python scripts."""

    def __init__(self, **kw):
        self.__dict__.update(kw)
'''


def export_py_job(smk, loc, script):
    """Write ``reproduce/<module>/<job>.py``; returns its path."""
    root = loc["root"]
    rdir = os.path.join(root, "reproduce")
    module_dir = os.path.dirname(smk.scriptdir)              # workflow/modules/<m>
    module = os.path.basename(module_dir)
    workflow_dir = os.path.dirname(os.path.dirname(module_dir))
    core_py = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _copy_tree(core_py, os.path.join(rdir, "core", "python"), exts=(".py",))
    _copy_tree(module_dir, os.path.join(rdir, "workflow", "modules", module),
               exts=(".py", ".R"))
    if os.path.isdir(os.path.join(workflow_dir, "lib")):
        _copy_tree(os.path.join(workflow_dir, "lib"), os.path.join(rdir, "workflow", "lib"))

    cfg = _plain(dict(smk.config))
    cfg["debug"] = False
    cfg.setdefault("export", {})
    cfg["export"] = dict(cfg["export"] or {}, r_scripts=False, reports=False)
    try:
        commit = subprocess.run(["git", "-C", workflow_dir, "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        commit = ""
    with open(script) as fh:
        body = fh.read()

    def nl(x, var):
        named = _plain(_named(x))
        positional = _plain(list(x)) if isinstance(x, list) else []
        flat = [v for val in named.values() for v in (val if isinstance(val, list) else [val])]
        if named and flat == positional:
            return "Namedlist(**" + py_code(named, root, var, 4) + ")"
        if named:
            return f"Namedlist({py_code(positional, root, var, 4)}, **{py_code(named, root, var, 4)})"
        return f"Namedlist({py_code(positional, root, var, 4)})"

    rel_script = os.path.join("workflow", "modules", module, "scripts", os.path.basename(script))
    lines = [
        "#" * 79,
        f"# Standalone copy of job {loc['job']} (rule {smk.rule}, module {loc['module']})",
        f"# Written {datetime.now():%Y-%m-%d %H:%M} by {os.path.basename(os.path.dirname(workflow_dir))} "
        f"from {rel_script}" + (f" at commit {commit}" if commit else "") + ".",
        f"# Python {sys.version.split()[0]} ({sys.executable})",
        "#",
        "# Every input, output, parameter and config value the job used is written out",
        "# below, followed by the rule's script unchanged. Change a value (or the plot",
        "# code) and run:  python <this file>",
        "# OUT is the pipeline's output folder: change it if the results moved.",
        "# RERUN is where this copy writes, so the pipeline's own results are kept.",
        "#" * 79,
        "",
        "import os",
        "import sys",
        "",
        f"OUT = {root!r}",
        'RERUN = os.path.join(OUT, "rerun")',
        "# The folder the pipeline ran in: relative paths in its tables are relative to it",
        f"WORKDIR = {os.getcwd()!r}",
        "if os.path.isdir(WORKDIR):",
        "    os.chdir(WORKDIR)",
        'sys.path.insert(0, os.path.join(OUT, "reproduce", "core", "python"))',
        _SHIM,
        "snakemake = Snakemake(",
        f"    input={nl(smk.input, 'OUT')},",
        f"    output={nl(smk.output, 'RERUN')},",
        f"    params={nl(smk.params, 'OUT')},",
        f"    wildcards={nl(smk.wildcards, 'OUT')},",
        f"    threads={smk.threads!r},",
        "    log=Namedlist([]),  # messages go to the console",
        f"    resources=Namedlist(**{py_code(_plain(_named(smk.resources)), root, 'OUT', 4)}),",
        f"    config={py_code(cfg, root, 'OUT', 4)},",
        f"    rule={smk.rule!r},",
        "    bench_iteration=None,",
        f'    scriptdir=os.path.join(OUT, "reproduce", "workflow", "modules", {module!r}, "scripts"),',
        ")",
        "for _f in snakemake.output:",
        "    os.makedirs(os.path.dirname(_f) or '.', exist_ok=True)",
        "",
        f"# ---- {os.path.basename(script)}, as it ran " + "-" * 40,
        "",
        body,
    ]
    dest = os.path.join(rdir, loc["module"], loc["job"] + ".py")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w") as fh:
        fh.write("\n".join(lines))
    index = os.path.join(rdir, "jobs.tsv")
    new = not os.path.exists(index)
    with open(index, "a") as fh:
        if new:
            fh.write("started\tmodule\trule\tjob\tscript\n")
        fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}\t{loc['module']}\t{smk.rule}\t{loc['job']}\t"
                 f"{loc['module']}/{loc['job']}.py\n")
    log_message(f"Standalone copy: {dest}", level="INFO")
    return dest


def start_job(smk):
    """Log to the rule's log, start the job record and write the standalone copy.

    Args:
        smk: The ``snakemake`` object.

    Returns:
        The job location dict (root, module, job), or None when the log path
        does not follow ``<root>/logs/<module>/<job>.log``.
    """
    if smk.log:
        redirect_to_log(smk.log[0])
    loc = job_location(smk.log[0]) if smk.log else None
    if loc is None:
        return None
    export = (smk.config or {}).get("export") or {}
    script = running_script(smk)
    if export.get("reports", True):
        try:
            start_job_record(smk, loc, script)
        except Exception as e:  # noqa: BLE001
            log_message(f"No job record: {e}", level="WARN")
    if export.get("r_scripts", True) and script:
        try:
            export_py_job(smk, loc, script)
        except Exception as e:  # noqa: BLE001
            log_message(f"No standalone copy: {e}", level="WARN")
    return loc
