"""Methods-style reports, one per rule, from the R jobs' records.

Every R job run through ``snake_init()`` keeps a record,
``<output>/records/<module>/<job>.json`` (``R/record.R``): rule, wildcards,
inputs, outputs, params, script, R and package versions, and the figures and
tables it wrote with their legends. ``build_rule_reports()`` gathers the
records of each rule into one report, rendered with :class:`Report` to HTML,
Word and Notion-ready Word::

    reports/rules/index.{md,html,docx}
    reports/rules/<module>/<rule>/<rule>.{md,html,docx}, <rule>_notion.docx

A report has: what the step does (the rule's docstring and the script's
header), the settings shared by every job, software versions, then one
section per job with its inputs, its other settings, its figures (with
legends) and its tables (with legends and the first rows). Figures and
tables a script wrote without ``plot_pdf_and_png()`` / ``write_table()`` are
found in the job's outputs and get a legend made from the file name.

Usage::

    from snake_core.rule_reports import build_rule_reports
    build_rule_reports("output/proj_v1", "output/proj_v1/reports/rules",
                       docstrings={"de_sc": "Single-cell DE ..."})
"""

import glob
import json
import os
import re

import pandas as pd

from snake_core.report import Report


def _outputs_exist(rec):
    """True when every output path of the record exists (Snakemake removes a failed job's)."""
    for v in (rec.get("output") or {}).values():
        for p in (v if isinstance(v, list) else [v]):
            if isinstance(p, str) and p and not os.path.exists(p):
                return False
    return True


def load_records(root):
    """Every finished job record under ``<root>/records`` whose outputs exist, as dicts."""
    out = []
    for path in sorted(glob.glob(os.path.join(root, "records", "*", "*.json"))):
        try:
            with open(path) as fh:
                rec = json.load(fh)
        except (OSError, ValueError):
            continue
        if rec.get("status") == "finished" and _outputs_exist(rec):
            out.append(rec)
    return out


def script_description(path):
    """The methods text of a script's header comment block.

    The ``Methods:`` section when the header has one (written for reports),
    else the ``Purpose:`` line. ``Description:`` holds developer notes and is
    left out.
    """
    if not path or not os.path.exists(path):
        return ""
    if path.endswith(".py"):
        return _py_description(path)
    sections, current = {}, None
    with open(path) as fh:
        for line in fh:
            if not line.startswith("#"):
                break
            body = line.lstrip("#").rstrip()
            m = re.match(r"\s*(Purpose|Description|Methods|Inputs|Params|Outputs|Usage|Rule|Rules|File)s?:\s*(.*)", body)
            if m:
                current = m.group(1)
                sections.setdefault(current, [])
                if m.group(2):
                    sections[current].append(m.group(2).strip())
                continue
            if current:
                sections[current].append(body.strip())
    text = sections.get("Methods") or sections.get("Purpose") or []
    paras = re.split(r"\n\s*\n", "\n".join(text).strip())
    out = "\n\n".join(_join_lines(p) for p in paras if p.strip())
    if out and not sections.get("Methods") and not out.endswith("."):
        out += "."
    return out


def _join_lines(text):
    """One line from a wrapped paragraph; a word split at a hyphen is joined back."""
    return re.sub(r"(?<=[A-Za-z])- (?=[a-z])", "-", " ".join(text.split()))


def _py_description(path):
    """Methods text of a Python script's docstring: its ``Methods:`` section, else the first paragraph."""
    import ast

    try:
        with open(path) as fh:
            doc = ast.get_docstring(ast.parse(fh.read())) or ""
    except (OSError, SyntaxError, ValueError):
        return ""
    m = re.search(r"^Methods:[ \t]*\n?(.*?)(?=^\S[^\n]*:\s*$|^[A-Z][a-z]+:\s|\Z)", doc, re.M | re.S)
    if m:
        paras = re.split(r"\n\s*\n", m.group(1).strip())
        return "\n\n".join(_join_lines(p) for p in paras if p.strip())
    first = doc.strip().split("\n\n")[0]
    first = " ".join(first.split())
    first = re.sub(r"^(Rule |Checkpoint )?\w+: ", "", first)  # "rule_name: what it does"
    return first[:1].upper() + first[1:] if first else ""


def flatten_settings(value, prefix=""):
    """Nested params as (dotted key, readable value) pairs."""
    if isinstance(value, dict) and value:
        out = []
        for k, v in value.items():
            out += flatten_settings(v, f"{prefix}.{k}" if prefix else str(k))
        return out
    if isinstance(value, list) and all(not isinstance(v, (dict, list)) for v in value):
        text = ", ".join(flatten_settings(v)[0][1] for v in value) or "(none)"
    elif value is None:
        text = "null"
    elif isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (dict, list)):
        text = json.dumps(value, default=str)
    else:
        text = str(value)
    return [(prefix, text)]


def legend_from_name(path):
    """A legend from a file name: no extension, ``__`` -> ``: ``, ``_`` -> space."""
    name = os.path.splitext(os.path.basename(path))[0]
    return name.replace("__", ": ").replace("_", " ").strip()


def _short(value, limit=300):
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= limit else text[:limit] + " ..."


def _rel(path, root):
    """Paths under root made relative to it, in strings, lists and dicts."""
    if isinstance(path, str):
        full = os.path.abspath(path) if path and not path.startswith("/") else path
        return os.path.relpath(full, root) if full.startswith(root.rstrip("/") + "/") else path
    if isinstance(path, list):
        return [_rel(x, root) for x in path]
    if isinstance(path, dict):
        return {k: _rel(v, root) for k, v in path.items()}
    return path


def _files(paths, exts):
    """Files with these extensions among the outputs (folders searched)."""
    found = []
    for p in paths:
        for q in (p if isinstance(p, list) else [p]):
            if not isinstance(q, str):
                continue
            if os.path.isdir(q):
                for ext in exts:
                    found += sorted(glob.glob(os.path.join(q, "**", f"*{ext}"), recursive=True))
            elif q.endswith(exts) and os.path.exists(q):
                found.append(q)
    return list(dict.fromkeys(os.path.abspath(f) for f in found))


def _read_table(path):
    try:
        return pd.read_csv(path, sep="\t")
    except (OSError, ValueError, pd.errors.EmptyDataError):
        return pd.DataFrame()


def _job_label(rec):
    wc = rec.get("wildcards") or {}
    return ", ".join(f"{k} = {v}" for k, v in wc.items()) or rec["job"]


def rule_report(records, root, docstring="", project="", max_rows=15, max_figures=12, max_tables=8):
    """One rule's report (a :class:`Report`, not yet rendered).

    Args:
        records: The rule's job records (same module and rule).
        root: The run's output folder (paths are shown relative to it).
        docstring: The rule's docstring.
        project: Project name shown in the subtitle.
        max_rows: Rows shown per table.
        max_figures, max_tables: Figures and tables shown per job.
    """
    first = records[0]
    rule, module = first["rule"], first["module"]
    r = Report(rule, subtitle=f"{module} module" + (f", {project}" if project else ""))

    r.heading("Methods")
    if docstring:
        r.text(docstring.strip())
    desc = script_description(first.get("script"))
    if desc:
        r.text(desc)
    notes = [i["caption"] for i in first.get("items", []) if i.get("type") == "note" and i.get("caption")]
    for n in dict.fromkeys(notes):
        r.text(n)
    script = first.get("script")
    if script:
        r.text(f"Script: `{os.path.join(*script.split(os.sep)[-4:])}`. "
               f"Standalone copies of each job: `reproduce/{module}/<job>{os.path.splitext(script)[1]}`.")

    # Settings shared by every job, and the ones that differ
    keys = list(dict.fromkeys(k for rec in records for k in (rec.get("params") or {})))
    shared, varying = {}, []
    for k in keys:
        vals = [json.dumps((rec.get("params") or {}).get(k), sort_keys=True, default=str) for rec in records]
        if len(set(vals)) == 1:
            shared[k] = (first.get("params") or {}).get(k)
        else:
            varying.append(k)
    if shared:
        r.heading("Settings", 2)
        r.bullets([f"`{k}`: {_short(v)}" for k, v in flatten_settings(shared)])

    r.heading("Software", 2)
    pk = first.get("packages") or {}
    lang = first.get("language", "R")
    version = first.get("version") or first.get("r_version", "")
    r.text(f"{lang} {version}" + (f", {first.get('threads')} thread(s)" if first.get("threads") else "") + ".")
    if pk:
        r.table(pd.DataFrame({"package": list(pk), "version": list(pk.values())}),
                caption="R packages attached" if lang == "R" else "Python packages imported", max_rows=60)

    r.heading("Results")
    if len(records) > 1:
        rows = [dict(job=rec["job"], **(rec.get("wildcards") or {})) for rec in records]
        r.table(pd.DataFrame(rows), caption=f"{len(records)} jobs", max_rows=200)
    fig_n = tab_n = 0
    for rec in records:
        if len(records) > 1:
            r.heading(_job_label(rec), 2)
        ins = [f"`{k}`: {_short(_rel(v, root), 200)}"
               for k, v in (rec.get("input") or {}).items() if v not in (None, [], "")]
        if ins:
            r.text("Inputs:")
            r.bullets(ins)
        diff = [f"`{k}`: {_short(v)}" for k, v in
                flatten_settings({k: (rec.get("params") or {}).get(k) for k in varying})]
        if diff:
            r.text("Settings for this job:")
            r.bullets(diff)
        items = rec.get("items") or []
        outputs = list((rec.get("output") or {}).values())
        figs = [(i["path"], i.get("caption")) for i in items if i.get("type") == "figure"]
        tabs = [(i["path"], i.get("caption")) for i in items if i.get("type") == "table"]
        known = {os.path.abspath(p) for p, _ in figs + tabs if p}
        figs += [(f, None) for f in _files(outputs, (".png",)) if f not in known]
        tabs += [(f, None) for f in _files(outputs, (".tsv",)) if f not in known]
        figs.sort(key=lambda x: not x[1])  # those with a written legend first
        tabs.sort(key=lambda x: not x[1])
        for path, cap in figs[:max_figures]:
            fig_n += 1
            r.figure(path, caption=f"Figure {fig_n}. {cap or legend_from_name(path)}")
        if len(figs) > max_figures:
            r.text(f"_{len(figs) - max_figures} more figures in the job's output folders._")
        for path, cap in tabs[:max_tables]:
            tab_n += 1
            df = _read_table(path)
            r.table(df, caption=f"Table {tab_n}. {cap or legend_from_name(path)} "
                                f"({len(df)} rows; `{_rel(path, root)}`)", max_rows=max_rows, max_cols=10)
        if len(tabs) > max_tables:
            r.text(f"_{len(tabs) - max_tables} more tables in the job's output folders._")
        if not figs and not tabs:
            outs = [f"`{k}`: {_short(_rel(v, root), 200)}"
                    for k, v in (rec.get("output") or {}).items() if v not in (None, [], "")]
            if outs:
                r.text("Outputs:")
                r.bullets(outs)
    return r


def build_rule_reports(root, out_dir, docstrings=None, formats=("html", "docx", "notion"), project="",
                       max_rows=15, max_figures=12, max_tables=8, log=print):
    """Write one report per rule that has job records, and an index.

    Args:
        root: The run's output folder (holds ``records/``).
        out_dir: Where the reports go (``reports/rules``).
        docstrings: Dict of rule name -> docstring.
        formats: Any of "html", "docx", "notion".
        project: Project name for the subtitles.
        max_rows, max_figures, max_tables: Limits per table / job.
        log: Function for progress messages.

    Returns:
        Dict of format -> written path of the index.
    """
    docstrings = docstrings or {}
    root = os.path.abspath(root)
    records = load_records(root)
    groups = {}
    for rec in records:
        groups.setdefault((rec["module"], rec["rule"]), []).append(rec)
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for (module, rule), recs in sorted(groups.items()):
        recs.sort(key=lambda x: x.get("started", ""))
        rep = rule_report(recs, root, docstrings.get(rule, ""), project, max_rows, max_figures, max_tables)
        prefix = os.path.join(out_dir, module, rule, rule)
        os.makedirs(os.path.dirname(prefix), exist_ok=True)
        rep.render(prefix, formats=formats)
        rows.append({"module": module, "rule": rule, "jobs": len(recs),
                     "report": os.path.relpath(prefix + ".html", out_dir),
                     "what it does": (docstrings.get(rule) or "").split("\n")[0]})
        log(f"Rule report: {prefix}.html ({len(recs)} jobs)")

    idx = Report("Rule reports", subtitle=project or None)
    idx.text("One report per rule: what the step does, its settings and software, and per job the "
             "figures and tables it made, with legends. Each report is in "
             "`<module>/<rule>/<rule>.html`, `.docx` and `_notion.docx`.")
    idx.table(pd.DataFrame(rows, columns=["module", "rule", "jobs", "what it does", "report"]), max_rows=500)
    return idx.render(os.path.join(out_dir, "index"), formats=[f for f in formats if f != "notion"])
