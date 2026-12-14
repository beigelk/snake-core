###############################################################################
# File:           export.R
# Purpose:        Write a standalone copy of every R job, with its inputs,
#                 outputs, params and config written out, for re-running
#                 one step without Snakemake
#
# Description:
#   snake_init() calls export_r_job() for each R job. It writes
#   <output>/reproduce/<module>/<job>.R: a header, two path variables (OUT,
#   where the pipeline's results are, and RERUN, where the copy writes), the
#   job's `snakemake` object as plain R values, and the rule's script as it
#   ran. The R helpers it sources are copied next to it
#   (reproduce/core/R/, reproduce/workflow/lib/R/), so the folder works on
#   another computer once OUT points at a copy of the results.
#   reproduce/jobs.tsv lists the jobs in the order they started.
#
# Usage:
#   Called by snake_init(); turned off with `export: {r_scripts: false}`.
#   To re-run a step:  Rscript output/<project>/reproduce/<module>/<job>.R
###############################################################################

#' Job location from its log path
#'
#' Logs are `<root>/logs/<module>/<job>.log` (snake_core.paths).
#'
#' @param log_path Character. The job's log file.
#' @return list(root, module, job), or NULL for another layout.
job_location <- function(log_path) {
  log_path <- normalizePath(log_path, mustWork = FALSE)
  m <- regmatches(log_path, regexec("^(.*)/logs/([^/]+)/([^/]+)\\.log$", log_path))[[1]]
  if (length(m) != 4) return(NULL)
  list(root = m[2], module = m[3], job = m[4])
}


#' The script file Snakemake is running
#'
#' Snakemake runs a copy, `.snakemake/scripts/tmpXXXX.<name>.R`; the original
#' is `<scriptdir>/<name>.R`.
#'
#' @param smk The Snakemake object.
#' @return Path of the original script, or NULL when it cannot be found.
running_script <- function(smk) {
  arg <- grep("^--file=", commandArgs(FALSE), value = TRUE)
  if (length(arg) == 0) return(NULL)
  name <- sub("^tmp[^.]*\\.", "", basename(sub("^--file=", "", arg[1])))
  path <- file.path(smk@scriptdir, name)
  if (file.exists(path)) path else NULL
}


#' Drop the unnamed copies Snakemake adds next to named entries
#'
#' Snakemake gives R scripts every input/output/param twice: by position and
#' by name. When the unnamed entries are just the named ones again, only the
#' named ones are kept (position indexing still works), so each value is
#' written once and edited in one place.
#'
#' @param x A Snakemake slot (input, output or params).
#' @return The list, without the duplicated unnamed entries.
named_only <- function(x) {
  x <- as.list(x)
  n <- names(x)
  if (is.null(n) || all(n == "") || all(n != "")) return(x)
  unnamed <- n == ""
  if (identical(unlist(unname(x[unnamed])), unlist(unname(x[!unnamed])))) x[!unnamed] else x
}

#' R code for a value, with paths under the output folder written relative to it
#'
#' @param x A value from the Snakemake object (list, vector, NULL).
#' @param root The output folder.
#' @param var Variable that stands for `root` in the code ("OUT" or "RERUN").
#' @param indent Indentation of nested lists.
#' @return Character: one R expression.
r_code <- function(x, root, var = "OUT", indent = "  ") {
  if (is.null(x)) return("NULL")
  if (is.list(x)) {
    if (length(x) == 0) return("list()")
    nms <- names(x)
    items <- vapply(seq_along(x), function(i) {
      key <- if (!is.null(nms) && nzchar(nms[i])) paste0("`", nms[i], "` = ") else ""
      paste0(key, r_code(x[[i]], root, var, paste0(indent, "  ")))
    }, character(1))
    return(paste0("list(\n", indent, paste(items, collapse = paste0(",\n", indent)), "\n",
                  substr(indent, 3, nchar(indent)), ")"))
  }
  if (is.character(x)) {
    prefix <- paste0(root, "/")
    one <- function(s) {
      full <- s
      if (!is.na(s) && nzchar(s) && !startsWith(s, "/") && !grepl("\n", s, fixed = TRUE)) {
        full <- file.path(getwd(), sub("^\\./", "", s))  # relative paths, as Snakemake gives them
      }
      if (!is.na(s) && (identical(full, root) || startsWith(full, prefix))) {
        rel <- substring(full, nchar(prefix) + 1)
        if (!nzchar(rel)) var else sprintf("file.path(%s, %s)", var, deparse(rel))
      } else {
        deparse(s)
      }
    }
    parts <- vapply(x, one, character(1), USE.NAMES = FALSE)
    if (!is.null(names(x))) parts <- paste0("`", names(x), "` = ", parts)
    return(if (length(parts) == 1 && is.null(names(x))) parts else paste0("c(", paste(parts, collapse = ", "), ")"))
  }
  paste(deparse(x, width.cutoff = 500L, control = c("keepNA", "keepInteger", "niceNames")), collapse = " ")
}


#' Copy R helper files into the reproduce folder (only when they changed)
#'
#' @param from Folder with .R files.
#' @param to Destination folder.
copy_r_files <- function(from, to) {
  if (!dir.exists(from)) return(invisible())
  dir.create(to, recursive = TRUE, showWarnings = FALSE)
  for (f in list.files(from, pattern = "\\.R$", full.names = TRUE)) {
    dest <- file.path(to, basename(f))
    if (file.exists(dest) && identical(unname(tools::md5sum(dest)), unname(tools::md5sum(f)))) next
    tmp <- tempfile(tmpdir = to)
    file.copy(f, tmp, overwrite = TRUE)
    file.rename(tmp, dest)  # atomic, so parallel jobs never see a half-written file
  }
}


#' Write the standalone copy of one R job
#'
#' @param smk The Snakemake object.
#' @param loc job_location() of the job.
#' @return Path of the written script, invisibly (NULL when skipped).
export_r_job <- function(smk, loc) {
  script <- running_script(smk)
  if (is.null(script)) {
    log_message("Could not find the running script; no reproduce/ copy written", "WARN")
    return(invisible(NULL))
  }
  root <- loc$root
  rdir <- file.path(root, "reproduce")
  workflow_dir <- normalizePath(file.path(smk@scriptdir, "..", "..", ".."), mustWork = FALSE)
  module_dir <- basename(dirname(smk@scriptdir))
  copy_r_files(file.path(.snake_core_dir(), "R"), file.path(rdir, "core", "R"))
  copy_r_files(file.path(workflow_dir, "lib", "R"), file.path(rdir, "workflow", "lib", "R"))
  copy_r_files(smk@scriptdir, file.path(rdir, "workflow", "modules", module_dir, "scripts"))

  cfg <- smk@config
  cfg$debug <- FALSE
  cfg$export$r_scripts <- FALSE
  cfg$export$reports <- FALSE
  wc <- smk@wildcards[names(smk@wildcards) != ""]
  commit <- tryCatch(system2("git", c("-C", shQuote(workflow_dir), "rev-parse", "--short", "HEAD"),
                             stdout = TRUE, stderr = FALSE), error = function(e) character(0))
  body <- readLines(script, warn = FALSE)

  code <- c(
    "###############################################################################",
    sprintf("# Standalone copy of job %s (rule %s, module %s)", loc$job, smk@rule, loc$module),
    sprintf("# Written %s by %s from %s%s.", format(Sys.time(), "%Y-%m-%d %H:%M"),
            basename(dirname(workflow_dir)), file.path("workflow", "modules", module_dir, "scripts", basename(script)),
            if (length(commit)) sprintf(" at commit %s", commit[1]) else ""),
    sprintf("# R %s; R library paths when it ran: %s", getRversion(), paste(.libPaths(), collapse = ", ")),
    "#",
    "# Every input, output, parameter and config value the job used is written out",
    "# below, followed by the rule's script unchanged. Change a value (or the plot",
    "# code) and run:  Rscript <this file>   or source() it in R.",
    "# OUT is the pipeline's output folder: change it if the results moved.",
    "# RERUN is where this copy writes, so the pipeline's own results are kept.",
    "###############################################################################",
    "",
    sprintf("OUT <- %s", deparse(root)),
    "RERUN <- file.path(OUT, \"rerun\")",
    "# The folder the pipeline ran in: relative paths in its tables are relative to it",
    sprintf("WORKDIR <- %s", deparse(getwd())),
    "if (dir.exists(WORKDIR)) setwd(WORKDIR)",
    "Sys.setenv(SNAKE_CORE = file.path(OUT, \"reproduce\", \"core\"))",
    "",
    "# The same class Snakemake defines for R scripts",
    "if (!isClass(\"Snakemake\")) {",
    "  setClass(\"Snakemake\", representation(input = \"list\", output = \"list\", params = \"list\",",
    "    wildcards = \"list\", threads = \"numeric\", log = \"list\", resources = \"list\", config = \"list\",",
    "    rule = \"character\", bench_iteration = \"numeric\", scriptdir = \"character\", source = \"function\"))",
    "}",
    "snakemake <- new(\"Snakemake\",",
    paste0("  input = ", r_code(named_only(smk@input), root, "OUT", "    "), ","),
    paste0("  output = ", r_code(named_only(smk@output), root, "RERUN", "    "), ","),
    paste0("  params = ", r_code(named_only(smk@params), root, "OUT", "    "), ","),
    paste0("  wildcards = ", r_code(as.list(wc), root, "OUT", "    "), ","),
    sprintf("  threads = %s,", deparse(as.numeric(smk@threads))),
    "  log = list(),  # messages go to the console",
    paste0("  resources = ", r_code(as.list(smk@resources[names(smk@resources) != ""]), root, "OUT", "    "), ","),
    paste0("  config = ", r_code(cfg, root, "OUT", "    "), ","),
    sprintf("  rule = %s,", deparse(smk@rule)),
    "  bench_iteration = as.numeric(NA),",
    sprintf("  scriptdir = file.path(OUT, \"reproduce\", \"workflow\", \"modules\", %s, \"scripts\"),", deparse(module_dir)),
    "  source = function(...) {",
    "    wd <- getwd(); on.exit(setwd(wd)); setwd(snakemake@scriptdir); source(...)",
    "  }",
    ")",
    "for (f in unlist(snakemake@output)) dir.create(dirname(f), recursive = TRUE, showWarnings = FALSE)",
    "",
    sprintf("# ---- %s, as it ran ------------------------------------------------", basename(script)),
    "",
    body
  )
  dest <- file.path(rdir, loc$module, paste0(loc$job, ".R"))
  dir.create(dirname(dest), recursive = TRUE, showWarnings = FALSE)
  writeLines(code, dest)

  index <- file.path(rdir, "jobs.tsv")
  if (!file.exists(index)) cat("started\tmodule\trule\tjob\tscript\n", file = index)
  cat(sprintf("%s\t%s\t%s\t%s\t%s\n", format(Sys.time(), "%Y-%m-%d %H:%M:%S"), loc$module, smk@rule, loc$job,
              file.path(loc$module, paste0(loc$job, ".R"))), file = index, append = TRUE)
  readme <- file.path(rdir, "README.md")
  if (!file.exists(readme)) writeLines(.reproduce_readme, readme)
  log_message(sprintf("Standalone copy: %s", dest), "INFO")
  invisible(dest)
}


.reproduce_readme <- c(
  "# Standalone R scripts",
  "",
  "One R file per R job of the pipeline, `<module>/<job>.R`. Each holds the job's",
  "inputs, outputs, parameters and config as plain R values, then the rule's",
  "script as it ran. `jobs.tsv` lists the jobs in the order they started.",
  "",
  "To re-run a step, change a value or the plot code in its file and run it:",
  "",
  "```",
  "Rscript reproduce/<module>/<job>.R",
  "```",
  "",
  "- `OUT` (top of each file) is the pipeline's output folder. Set it to wherever",
  "  the results are, e.g. after copying them to another computer.",
  "- The re-run writes under `OUT/rerun/`, so the pipeline's results stay as they are.",
  "- `core/R/` and `workflow/lib/R/` hold the shared functions the scripts source.",
  "- The R packages are those of the module's conda env or image (see the header",
  "  of each file for the R version)."
)
