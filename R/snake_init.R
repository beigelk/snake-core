###############################################################################
# File:           snake_init.R
# Purpose:        One call at the top of every R script run by Snakemake
#
# Description:
#   Replaces the block every pipeline script used to copy: open the log,
#   source the shared helpers, set the seed and memory options, and (when the
#   config says `debug: true`) save the `snakemake` object so the script can
#   be re-run by hand in an interactive R session. It also writes the job's
#   standalone copy (reproduce/, export.R) and starts its record for the
#   per-rule methods reports (records/, record.R).
#
# Usage (top of a script run through Snakemake's `script:` directive):
#   source(file.path(Sys.getenv("SNAKE_CORE"), "R", "snake_init.R"))
#   smk <- snake_init(snakemake)
#
#   # Later, by hand, to debug the same job:
#   snakemake <- readRDS("output/<project>/debug/<module>/<rule>__<wildcards>.rds")
#   source("workflow/modules/<module>/scripts/<rule>.R")
###############################################################################

.snake_core_dir <- function() {
  dir <- Sys.getenv("SNAKE_CORE")
  if (!nzchar(dir)) stop("SNAKE_CORE is not set; start the pipeline through its controller script.")
  dir
}

source(file.path(.snake_core_dir(), "R", "logging.R"))
source(file.path(.snake_core_dir(), "R", "io.R"))
source(file.path(.snake_core_dir(), "R", "record.R"))
source(file.path(.snake_core_dir(), "R", "export.R"))


#' Path of the saved Snakemake object for a job
#'
#' Mirrors the job's log path: `<output>/logs/<module>/<job>.log` becomes
#' `<output>/debug/<module>/<job>.rds`.
#'
#' @param log_path Character. The job's log file.
#'
#' @return Character path ending in `.rds`.
debug_object_path <- function(log_path) {
  path <- sub("/logs/", "/debug/", log_path, fixed = TRUE)
  sub("\\.log$", ".rds", path)
}


#' Set up an R script run by Snakemake
#'
#' Sends output and messages to the job's log, logs the rule, its inputs and
#' outputs, sets the random seed, raises the `future` globals limit, adds an
#' optional extra R library and saves the Snakemake object when debugging.
#'
#' Config keys read (all optional):
#'   - `seed` (default 42)
#'   - `debug` (default FALSE): save the Snakemake object
#'   - `r_options$future_globals_gb` (default 200): `future.globals.maxSize`
#'   - `software$r_library`: extra library put first on `.libPaths()` (it must
#'     be built for the env's R version; null uses only the env's packages)
#'   - `export$r_scripts` (default TRUE): write reproduce/<module>/<job>.R
#'   - `export$reports` (default TRUE): keep records/<module>/<job>.json
#'
#' @param smk The `snakemake` object Snakemake defines for the script.
#' @param log Logical. Redirect output to `smk@log[[1]]`. Default TRUE.
#'
#' @return `smk`, invisibly.
snake_init <- function(smk, log = TRUE) {
  cfg <- smk@config
  log_path <- if (length(smk@log) > 0) smk@log[[1]] else NULL

  if (isTRUE(log) && !is.null(log_path)) {
    dir.create(dirname(log_path), recursive = TRUE, showWarnings = FALSE)
    redirect_to_log(log_path)
  }

  lib <- cfg$software$r_library
  if (!is.null(lib) && nzchar(lib)) {
    message("software.r_library: using packages from ", lib, " before the env's own; ",
            "packages built for another R version there fail to load (set it to null to use only the env)")
    .libPaths(c(lib, .libPaths()))
  }

  if (isTRUE(cfg$debug) && !is.null(log_path)) {
    obj <- debug_object_path(log_path)
    dir.create(dirname(obj), recursive = TRUE, showWarnings = FALSE)
    saveRDS(smk, obj)
    log_message(sprintf("Saved Snakemake object to %s", obj), "DEBUG")
  }

  loc <- if (!is.null(log_path)) job_location(log_path) else NULL
  if (!is.null(loc)) {
    script <- tryCatch(running_script(smk), error = function(e) NULL)
    if (!identical(cfg$export$reports, FALSE)) {
      tryCatch(start_job_record(smk, loc, script),
               error = function(e) log_message(paste("No job record:", conditionMessage(e)), "WARN"))
    }
    if (!identical(cfg$export$r_scripts, FALSE)) {
      tryCatch(export_r_job(smk, loc),
               error = function(e) log_message(paste("No standalone copy:", conditionMessage(e)), "WARN"))
    }
  }

  seed <- if (is.null(cfg$seed)) 42 else cfg$seed
  set.seed(seed)
  gb <- cfg$r_options$future_globals_gb
  if (is.null(gb)) gb <- 200
  options(future.globals.maxSize = gb * 1024^3)

  log_message(sprintf("Rule %s", smk@rule), "START")
  wc <- smk@wildcards[names(smk@wildcards) != ""]
  if (length(wc) > 0) {
    log_message(paste("Wildcards:", paste(names(wc), unlist(wc), sep = "=", collapse = ", ")), "INFO")
  }
  for (nm in setdiff(names(smk@input), "")) {
    log_message(sprintf("Input  %s: %s", nm, paste(unlist(smk@input[[nm]]), collapse = ", ")), "INFO")
  }
  for (nm in setdiff(names(smk@output), "")) {
    log_message(sprintf("Output %s: %s", nm, paste(unlist(smk@output[[nm]]), collapse = ", ")), "INFO")
  }
  log_message(sprintf("Seed %s; R %s", seed, getRversion()), "INFO")
  invisible(smk)
}
