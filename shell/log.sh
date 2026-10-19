#!/usr/bin/env bash
# ──────────────────────────────────────────────────────────────────────────────
# log.sh: the log() helper from racer-snake.sh, shared by every controller.
#
# Usage:
#   source core/shell/log.sh
#   log INFO "Starting"
#
# The line format matches snake_core.logging.log_message and R's log_message.
# ──────────────────────────────────────────────────────────────────────────────

# log LEVEL MESSAGE
#   Print "[YYYY-mm-dd HH:MM:SS] [LEVEL] MESSAGE" to stdout.
log() {
    local level=$1
    local message=$2
    local timestamp
    timestamp=$(date '+%Y-%m-%d %H:%M:%S')
    printf '[%s] [%5s] %s\n' "$timestamp" "$level" "$message"
}

# die MESSAGE
#   Log an ERROR line and exit 1.
die() {
    log "ERROR" "$1"
    exit 1
}
