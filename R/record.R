###############################################################################
# File:           record.R
# Purpose:        Keep a record of what each R job did, for the per-rule
#                 methods reports
#
# Description:
#   snake_init() starts a record for the job; plot_pdf_and_png() and
#   write_table() add each figure and table with its caption (legend). The
#   record is <output>/records/<module>/<job>.json: rule, wildcards, inputs,
#   outputs, params, script, R version, the figures and tables, and at exit
#   the attached packages and their versions. snake_core.rule_reports turns
#   the records of each rule into one HTML / Word report. Files a script
#   writes another way are found later from the job's outputs.
#
# Usage:
#   Automatic through snake_init(); turned off with `export: {reports: false}`.
#   In a script, give legends:
#     plot_pdf_and_png(p, file, h = 5, w = 6, caption = "Volcano plot of ...")
#     write_table(df, file, caption = "Genes with padj < 0.05 ...")
#     record_table("path/to/table.tsv", "Caption")   # for tables written otherwise
#     record_note("Free text for the report's methods section")
###############################################################################

.snake_job <- new.env()


#' JSON text for an R value (lists, vectors, NULL); no packages needed
#'
#' @param x Value.
#' @return Character scalar.
to_json <- function(x) {
  esc <- function(s) {
    s <- gsub("\\\\", "\\\\\\\\", s)
    s <- gsub("\"", "\\\\\"", s)
    s <- gsub("\n", "\\\\n", s)
    s <- gsub("\t", "\\\\t", s)
    s <- gsub("[[:cntrl:]]", " ", s)
    paste0("\"", s, "\"")
  }
  scalar <- function(v) {
    if (is.na(v)) return("null")
    if (is.logical(v)) return(if (v) "true" else "false")
    if (is.numeric(v)) return(if (is.finite(v)) format(v, digits = 15) else "null")
    esc(as.character(v))
  }
  if (is.null(x)) return("null")
  if (is.function(x) || is.environment(x)) return("null")
  if (is.factor(x)) x <- as.character(x)
  nms <- names(x)
  named <- !is.null(nms) && all(nzchar(nms))
  if (is.list(x) || length(x) != 1 || named) {
    if (named) {
      return(paste0("{", paste(esc(nms), vapply(x, function(v) to_json(v), character(1)), sep = ":", collapse = ","), "}"))
    }
    items <- if (is.list(x)) vapply(x, to_json, character(1)) else vapply(x, scalar, character(1))
    return(paste0("[", paste(items, collapse = ","), "]"))
  }
  scalar(x)
}


#' Write the job's record file
.write_record <- function() {
  if (is.null(.snake_job$file)) return(invisible())
  rec <- .snake_job$record
  rec$items <- .snake_job$items
  tmp <- paste0(.snake_job$file, ".tmp")
  writeLines(to_json(rec), tmp)
  file.rename(tmp, .snake_job$file)
  invisible()
}


#' Start the record of a job (called by snake_init)
#'
#' @param smk The Snakemake object.
#' @param loc job_location() of the job.
#' @param script Path of the rule's script (or NULL).
start_job_record <- function(smk, loc, script = NULL) {
  named <- function(l) { l <- as.list(l); l[names(l) != ""] }
  .snake_job$file <- file.path(loc$root, "records", loc$module, paste0(loc$job, ".json"))
  dir.create(dirname(.snake_job$file), recursive = TRUE, showWarnings = FALSE)
  .snake_job$items <- list()
  .snake_job$record <- list(
    module = loc$module, rule = smk@rule, job = loc$job,
    wildcards = named(smk@wildcards), input = named(smk@input), output = named(smk@output),
    params = named(smk@params), threads = smk@threads,
    script = script %||% "", r_version = as.character(getRversion()),
    started = format(Sys.time(), "%Y-%m-%d %H:%M:%S"), status = "running", packages = list()
  )
  .write_record()
  reg.finalizer(.snake_job, function(e) {
    pk <- utils::sessionInfo()$otherPkgs
    if (!is.null(pk)) e$record$packages <- lapply(pk, function(p) p$Version)
    e$record$status <- if (isTRUE(e$failed)) "failed" else "finished"
    e$record$finished <- format(Sys.time(), "%Y-%m-%d %H:%M:%S")
    try(.write_record(), silent = TRUE)
  }, onexit = TRUE)
  # A script that stops with an error is marked failed (Rscript only: an
  # interactive session is never quit)
  if (!interactive()) {
    options(error = function() {
      .snake_job$failed <- TRUE
      q("no", status = 1, runLast = FALSE)
    })
  }
  invisible()
}


#' Add an item (figure, table or note) to the job's record
#'
#' @param type "figure", "table" or "note".
#' @param path File (figure PNG or table TSV), or NULL for a note.
#' @param caption Legend or note text.
record_item <- function(type, path = NULL, caption = NULL) {
  if (is.null(.snake_job$file)) return(invisible())
  .snake_job$items[[length(.snake_job$items) + 1]] <- list(
    type = type, path = if (is.null(path)) NULL else normalizePath(path, mustWork = FALSE),
    caption = caption %||% ""
  )
  .write_record()
}

#' Record a table written without write_table(), with its legend
record_table <- function(path, caption = NULL) record_item("table", path, caption)

#' Record a figure saved without plot_pdf_and_png(), with its legend
record_figure <- function(path, caption = NULL) record_item("figure", path, caption)

#' Add a sentence or paragraph to the methods section of the rule's report
record_note <- function(text) record_item("note", NULL, text)

if (!exists("%||%")) `%||%` <- function(a, b) if (is.null(a)) b else a
