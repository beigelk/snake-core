###############################################################################
# File:           logging.R
# Purpose:        Timestamped, coloured logging shared by every pipeline's R scripts
#
# Description:
#   Ported from racer-snake's utils.R. The line format matches the Python
#   helper (python/snake_core/logging.py) and shell/log.sh.
#
# Usage:
#   source(file.path(Sys.getenv("SNAKE_CORE"), "R", "logging.R"))
#   log_message("Starting analysis", "START")
#
# Changes from racer-snake:
#   - run_logged() now logs messages and warnings before muffling them
#     (invokeRestart() returns immediately, so the old order dropped them).
#   - The MSG colour code was "\033[77m", which is not a valid ANSI code.
###############################################################################

#' Log a message with a timestamp and level
#'
#' @param msg Character. The message to log.
#' @param level Character. START, INFO, PLOT, WARN, ERROR, DEBUG, MSG, DONE or PASS.
#' @param con Connection to write to. Default: stdout().
#'
#' @return NULL, invisibly. Called for its side effect.
#'
#' @examples
#' log_message("Starting analysis", "START")
log_message <- function(msg, level = "INFO", con = stdout()) {
  timestamp <- format(Sys.time(), "%Y-%m-%d %H:%M:%S")
  colors <- c(
    "START" = "\033[33m",
    "INFO"  = "\033[97m",
    "PLOT"  = "\033[38;5;240m",
    "WARN"  = "\033[38;5;208m",
    "ERROR" = "\033[31m",
    "DEBUG" = "\033[34m",
    "MSG"   = "\033[37m",
    "DONE"  = "\033[32m",
    "PASS"  = "\033[32m"
  )
  reset <- "\033[0m"
  level <- toupper(level)
  color <- if (level %in% names(colors)) colors[[level]] else "\033[37m"
  line <- sprintf("%s%s[%s] [%5s] %s%s\n", reset, color, timestamp, level, msg, reset)
  if (!is.null(con)) {
    cat(line, file = con, append = TRUE)
    flush(con)
  }
  invisible(NULL)
}


#' Send a Snakemake script's output and messages to its log file
#'
#' Call at the top of an R script run through Snakemake's `script:` directive.
#'
#' @param log_path Character. Usually `snakemake@log[[1]]`.
#'
#' @return The open connection, invisibly.
redirect_to_log <- function(log_path) {
  con <- file(log_path, open = "at")
  sink(con, type = "output")
  sink(con, type = "message")
  invisible(con)
}


#' Run an expression inside a logged section
#'
#' Logs START and DONE lines around `expr`, turns messages into INFO lines
#' and warnings into WARN lines, and on error logs the message and traceback
#' and returns an object of class `run_error` instead of stopping.
#'
#' @param expr Expression to evaluate.
#' @param section Character. Name of the section shown in the log.
#' @param logfile Character or NULL. Optional extra file that also gets
#'   each message and warning.
#'
#' @return The value of `expr`, or a `run_error` list with `error` and `traceback`.
run_logged <- function(expr, section = "", logfile = NULL) {
  con <- if (!is.null(logfile)) file(logfile, "at") else NULL
  on.exit(if (!is.null(con)) close(con), add = TRUE)

  tryCatch(
    withCallingHandlers(
      {
        log_message(paste0("SECTION: ", section), "START")
        result <- force(expr)
        log_message(paste0("SECTION: ", section), "DONE")
        result
      },
      message = function(m) {
        log_message(trimws(conditionMessage(m)), "INFO")
        if (!is.null(con)) cat(conditionMessage(m), "\n", file = con, append = TRUE)
        invokeRestart("muffleMessage")
      },
      warning = function(w) {
        log_message(conditionMessage(w), "WARN")
        if (!is.null(con)) cat(conditionMessage(w), "\n", file = con, append = TRUE)
        invokeRestart("muffleWarning")
      }
    ),
    error = function(e) {
      log_message(conditionMessage(e), "ERROR")
      tb <- paste(utils::capture.output(print(sys.calls())), collapse = "\n")
      log_message(tb, "ERROR")
      structure(list(error = e, traceback = tb), class = "run_error")
    }
  )
}
