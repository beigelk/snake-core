###############################################################################
# File:           io.R
# Purpose:        Write plots and tables the same way in every pipeline
#
# Description:
#   plot_pdf_and_png(), write_table() and replace_ext() from racer-snake's
#   utils.R. plot_pdf_and_png() gained rat-snake's png_only option and
#   creates the output folder. PNGs are what the
#   Notion-safe DOCX reports embed. Both take a `caption` (legend) and add
#   the file to the job's record for the per-rule reports (record.R).
#
# Usage:
#   source(file.path(Sys.getenv("SNAKE_CORE"), "R", "logging.R"))
#   source(file.path(Sys.getenv("SNAKE_CORE"), "R", "io.R"))
###############################################################################

#' Save a plot as both PDF and PNG
#'
#' @param plot A ggplot or other printable plot object.
#' @param filename Character. Output path without extension.
#' @param h,w Numeric. Height and width in inches.
#' @param height,width Numeric. Aliases that override `h` and `w`.
#' @param res Numeric. PNG resolution in dpi. Default 600.
#' @param log Logical. Log the saved paths. Default TRUE.
#' @param png_only Logical. Skip the PDF (large plots). Default FALSE.
#' @param caption Character. Figure legend for the rule's methods report
#'   (default: one made from the file name).
#'
#' @return NULL, invisibly. Writes `filename.pdf` and `filename.png`.
plot_pdf_and_png <- function(plot, filename, h = NULL, w = NULL, height = NULL,
                             width = NULL, res = 600, log = TRUE, png_only = FALSE, caption = NULL) {
  h <- if (!is.null(height)) height else h
  w <- if (!is.null(width)) width else w
  if (is.null(h) || is.null(w)) stop("You must supply height/width (h/w or height/width).")

  tryCatch({
    dir.create(dirname(filename), recursive = TRUE, showWarnings = FALSE)
    pdf_file <- NULL
    if (!isTRUE(png_only)) {
      pdf_file <- paste0(filename, ".pdf")
      grDevices::pdf(pdf_file, height = h, width = w)
      print(plot)
      grDevices::dev.off()
    }

    png_file <- paste0(filename, ".png")
    grDevices::png(png_file, height = h, width = w, res = res, units = "in")
    print(plot)
    grDevices::dev.off()

    if (isTRUE(log)) log_message(sprintf("Saved plot to %s", paste(c(pdf_file, png_file), collapse = " and ")), "PLOT")
    if (exists("record_item", mode = "function")) record_item("figure", png_file, caption)
  }, error = function(e) {
    log_message(sprintf("Could not write plot: %s", filename), "ERROR")
    log_message(e$message, "ERROR")
    stop(e)
  })
  invisible(NULL)
}


#' Save a data frame to TSV and/or Excel
#'
#' @param df A data frame, or a named list of data frames when only `xlsx = TRUE`
#'   (one sheet per element).
#' @param filename Character. Output path without extension.
#' @param tsv,xlsx Logical. Which formats to write. Both default to TRUE.
#' @param log Logical. Log what was written. Default TRUE.
#' @param caption Character. Table legend for the rule's methods report.
#' @param tsv_args,xlsx_args Named lists of extra arguments for
#'   readr::write_tsv() and openxlsx::write.xlsx().
#'
#' @return `df`, invisibly.
write_table <- function(df, filename, tsv = TRUE, xlsx = TRUE, log = TRUE,
                        tsv_args = list(), xlsx_args = list(), caption = NULL) {
  if (!tsv && !xlsx) stop("At least one of `tsv` or `xlsx` must be TRUE.")
  if (tsv && !is.data.frame(df)) stop("`df` must be a data frame when `tsv = TRUE`.")
  written <- character(0)

  tryCatch({
    if (tsv) {
      tsv_file <- paste0(filename, ".tsv")
      do.call(readr::write_tsv, c(list(df, tsv_file), tsv_args))
      written <- c(written, tsv_file)
    }
    if (xlsx) {
      xlsx_file <- paste0(filename, ".xlsx")
      do.call(openxlsx::write.xlsx, c(list(df, xlsx_file), xlsx_args))
      written <- c(written, xlsx_file)
    }
    if (isTRUE(log)) {
      dims <- if (is.data.frame(df)) {
        sprintf("%d rows x %d cols", nrow(df), ncol(df))
      } else {
        paste(sprintf("%s (%dr)", names(df), vapply(df, nrow, integer(1))), collapse = ", ")
      }
      log_message(sprintf("Saved [%s] to %s", dims, paste(written, collapse = " and ")), "INFO")
    }
    if (tsv && exists("record_item", mode = "function")) record_item("table", paste0(filename, ".tsv"), caption)
  }, error = function(e) {
    log_message(sprintf("Could not write data: %s", filename), "ERROR")
    log_message(e$message, "ERROR")
    stop(e)
  })
  invisible(df)
}


#' Replace or strip a file extension
#'
#' @param filename Character. A path such as "output/plot.pdf".
#' @param ext Character or NULL. New extension with or without the dot;
#'   NULL or "" strips it.
#'
#' @return The new path.
#'
#' @examples
#' replace_ext("output/plot.pdf", "png")  # "output/plot.png"
replace_ext <- function(filename, ext = NULL) {
  base <- sub("\\.[^.]+$", "", filename)
  if (is.null(ext) || ext == "") return(base)
  if (!startsWith(ext, ".")) ext <- paste0(".", ext)
  paste0(base, ext)
}
