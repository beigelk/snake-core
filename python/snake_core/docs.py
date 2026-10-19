"""Generate each module README's rule table from the rule docstrings.

Every rule starts with a docstring whose first line is a one-sentence summary::

    rule read_counts:
        \"\"\"Read one sample's counts into an AnnData file.

        Longer notes...
        \"\"\"

``update_readme`` rewrites the block between these markers in the module's
README.md, so the table never drifts from the code::

    <!-- RULES:START -->
    <!-- RULES:END -->

Run it for every module with ``core/bin/update_rule_docs.py workflow/modules``.
"""

import ast
import os
import re

RULE_RE = re.compile(r"^(rule|checkpoint)\s+(\w+)\s*:\s*$")
START = "<!-- RULES:START -->"
END = "<!-- RULES:END -->"


def parse_rules(smk_path):
    """Return ``[(kind, name, summary, body)]`` for each rule in a .smk file.

    Args:
        smk_path: Path of a Snakemake rule file.

    Returns:
        A list of tuples. ``summary`` is the docstring's first line and
        ``body`` the rest; both are empty strings when a rule has no
        docstring (``check_documented`` flags those).
    """
    with open(smk_path) as fh:
        lines = fh.read().splitlines()
    rules = []
    i = 0
    while i < len(lines):
        m = RULE_RE.match(lines[i])
        if not m:
            i += 1
            continue
        kind, name = m.groups()
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        doc = ""
        if j < len(lines) and lines[j].strip().startswith(('"""', "'''")):
            quote = lines[j].strip()[:3]
            block = [lines[j]]
            if lines[j].strip().count(quote) < 2 or lines[j].strip() == quote:
                j += 1
                while j < len(lines):
                    block.append(lines[j])
                    if quote in lines[j]:
                        break
                    j += 1
            doc = ast.literal_eval("\n".join(l.strip() for l in block))
        doc_lines = doc.strip().splitlines()
        summary = doc_lines[0].strip() if doc_lines else ""
        body = "\n".join(doc_lines[1:]).strip()
        rules.append((kind, name, summary, body))
        i = j + 1
    return rules


def rule_table(smk_path):
    """Markdown table of the rules in one .smk file."""
    rows = ["| Rule | Kind | What it does |", "|---|---|---|"]
    for kind, name, summary, _ in parse_rules(smk_path):
        rows.append(f"| `{name}` | {kind} | {summary or '**undocumented**'} |")
    return "\n".join(rows)


def update_readme(module_dir):
    """Rewrite the rule table in ``module_dir/README.md``.

    Returns:
        True when the README changed.
    """
    name = os.path.basename(os.path.normpath(module_dir))
    smk = os.path.join(module_dir, f"{name}.smk")
    readme = os.path.join(module_dir, "README.md")
    if not (os.path.exists(smk) and os.path.exists(readme)):
        return False
    with open(readme) as fh:
        text = fh.read()
    if START not in text or END not in text:
        return False
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    new = f"{head}{START}\n{rule_table(smk)}\n{END}{tail}"
    if new != text:
        with open(readme, "w") as fh:
            fh.write(new)
        return True
    return False


def check_documented(smk_path):
    """Return the names of rules in a .smk file that have no docstring."""
    return [name for _, name, summary, _ in parse_rules(smk_path) if not summary]
