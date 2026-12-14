"""Build simple reports as Markdown and render them to HTML and Word.

Every pipeline in the suite writes its report through this module, so all
reports look alike and all come in three forms:

    report.html          one self-contained page (figures embedded)
    report.docx          Word, with a table of contents
    report_notion.docx   plain Word that pastes cleanly into Notion:
                         headings 1-3 only, small plain tables, PNG figures,
                         no table of contents, captions as plain paragraphs

Usage::

    from snake_core.report import Report

    r = Report("My project", subtitle="run v0.1.0")
    r.heading("Datasets")
    r.text("Four datasets were analysed.")
    r.table(df, caption="Datasets", max_rows=30)
    r.figure("figures/umap.png", caption="UMAP by dataset")
    r.render("reports/my_report")      # writes .md, .html, .docx, _notion.docx

Rendering uses pandoc through pypandoc (the ``pypandoc_binary`` package
ships pandoc itself, so nothing else needs installing). Quarto is not
needed; the Markdown is plain pandoc Markdown, so a ``.qmd`` can be made
from it later if wanted.
"""

import os
import shutil

import pandas as pd


def _cell(value, digits):
    """Format one table cell; pipes would break a Markdown table."""
    if isinstance(value, float):
        if pd.isna(value):
            return ""
        return f"{value:.{digits}f}"
    return str(value).replace("|", "/").replace("\n", " ")


def markdown_table(df, max_rows=None, max_cols=None, digits=3, index=False):
    """Return a DataFrame as a pipe table.

    Args:
        df: The table.
        max_rows: Keep only this many rows (a note says how many were cut).
        max_cols: Keep only this many columns.
        digits: Decimal places for floats.
        index: Include the index as the first column.

    Returns:
        Markdown text.
    """
    if index:
        df = df.reset_index()
    note = ""
    if max_cols is not None and df.shape[1] > max_cols:
        note += f" {df.shape[1] - max_cols} more columns are in the TSV."
        df = df.iloc[:, :max_cols]
    if max_rows is not None and len(df) > max_rows:
        note += f" Showing {max_rows} of {len(df)} rows."
        df = df.head(max_rows)
    if df.empty:
        return "_No rows._\n"
    head = "| " + " | ".join(_cell(c, digits) for c in df.columns) + " |"
    rule = "|" + "|".join("---" for _ in df.columns) + "|"
    body = ["| " + " | ".join(_cell(v, digits) for v in row) + " |" for row in df.itertuples(index=False)]
    text = "\n".join([head, rule, *body]) + "\n"
    return text + (f"\n_{note.strip()}_\n" if note else "")


class Report:
    """A report built section by section, kept as two Markdown versions.

    The full version goes to HTML and Word; the Notion version keeps
    headings at levels 1-3 and cuts tables to ``notion_max_rows`` rows and
    ``notion_max_cols`` columns.
    """

    def __init__(self, title, subtitle=None, notion_max_rows=20, notion_max_cols=8):
        self.title = title
        self.subtitle = subtitle
        self.notion_max_rows = notion_max_rows
        self.notion_max_cols = notion_max_cols
        self._full = []
        self._notion = []
        self._figures = []

    def _add(self, full, notion=None):
        self._full.append(full)
        self._notion.append(full if notion is None else notion)

    def heading(self, text, level=1):
        """Add a heading (level 1 is a section; Notion gets at most level 3)."""
        self._add(f"{'#' * level} {text}\n", f"{'#' * min(level, 3)} {text}\n")

    def text(self, text):
        """Add a paragraph of Markdown text."""
        self._add(text.strip() + "\n")

    def bullets(self, items):
        """Add a bulleted list."""
        self._add("\n".join(f"- {i}" for i in items) + "\n")

    def table(self, df, caption=None, max_rows=50, max_cols=None, digits=3, index=False):
        """Add a table, with a caption paragraph above it."""
        cap = f"**{caption}**\n\n" if caption else ""
        self._add(cap + markdown_table(df, max_rows, max_cols, digits, index),
                  cap + markdown_table(df, min(max_rows or 10**9, self.notion_max_rows),
                                       min(max_cols or 10**9, self.notion_max_cols), digits, index))

    def figure(self, path, caption=""):
        """Add a figure. The file is copied next to the report when rendered."""
        if not path or not os.path.exists(path):
            self.text(f"_Figure not available: {os.path.basename(str(path))}_")
            return
        name = f"fig{len(self._figures) + 1:02d}_{os.path.basename(path)}"
        self._figures.append((path, name))
        rel = f"figures/{name}"
        self._add(f"![{caption}]({rel})\n", f"![]({rel})\n\n{caption}\n" if caption else f"![]({rel})\n")

    def markdown(self, notion=False):
        """The report as Markdown text."""
        meta = f"---\ntitle: \"{self.title}\"\n" + (f"subtitle: \"{self.subtitle}\"\n" if self.subtitle else "")
        meta += "---\n\n"
        return meta + "\n".join(self._notion if notion else self._full)

    def render(self, prefix, formats=("html", "docx", "notion")):
        """Write ``{prefix}.md`` and the requested formats next to it.

        Args:
            prefix: Output path without extension, e.g. ``reports/gut/report``.
            formats: Any of "html", "docx", "notion".

        Returns:
            Dict of format -> written path.
        """
        import pypandoc

        out_dir = os.path.dirname(os.path.abspath(prefix))
        fig_dir = os.path.join(out_dir, "figures")
        if self._figures:
            os.makedirs(fig_dir, exist_ok=True)
        for src, name in self._figures:
            shutil.copyfile(src, os.path.join(fig_dir, name))

        written = {"md": f"{prefix}.md"}
        with open(written["md"], "w") as fh:
            fh.write(self.markdown())
        notion_md = f"{prefix}_notion.md"
        with open(notion_md, "w") as fh:
            fh.write(self.markdown(notion=True))

        common = [f"--resource-path={out_dir}"]
        if "html" in formats:
            written["html"] = f"{prefix}.html"
            pypandoc.convert_file(written["md"], "html", outputfile=written["html"],
                                  extra_args=common + ["--standalone", "--embed-resources", "--toc",
                                                       "--metadata=lang:en", f"--css={_css_path(out_dir)}"])
        if "docx" in formats:
            written["docx"] = f"{prefix}.docx"
            pypandoc.convert_file(written["md"], "docx", outputfile=written["docx"], extra_args=common + ["--toc"])
        if "notion" in formats:
            written["notion"] = f"{prefix}_notion.docx"
            pypandoc.convert_file(notion_md, "docx", outputfile=written["notion"], extra_args=common)
        return written


_CSS = """
body { font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; max-width: 1100px;
       margin: 2rem auto; padding: 0 1rem; line-height: 1.5; color: #1f2328; }
table { border-collapse: collapse; font-size: 0.85rem; margin: 0.5rem 0 1.5rem; display: block; overflow-x: auto; }
th, td { border: 1px solid #d0d7de; padding: 0.25rem 0.5rem; text-align: left; }
th { background: #f6f8fa; }
img { max-width: 100%; height: auto; }
figcaption { font-size: 0.85rem; color: #57606a; }
"""


def _css_path(out_dir):
    path = os.path.join(out_dir, ".report.css")
    with open(path, "w") as fh:
        fh.write(_CSS)
    return path
