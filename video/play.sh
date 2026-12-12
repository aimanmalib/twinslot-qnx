#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Play video/steps.txt for the terminal take: each command is typed after a
# prompt, then really runs, and its exit status is shown. "@mark NAME" appends
# "NAME SECONDS" (seconds into the take) to $TS_MARKS so cuts land on it.
#
#   bash video/play.sh video/steps.txt
set -u
steps=${1:?usage: play.sh STEPS}
marks=${TS_MARKS:-/dev/null}
key_delay=${TS_KEY_DELAY:-0.02}
start=$(date +%s.%N)

since_start() { awk -v a="$start" -v b="$(date +%s.%N)" 'BEGIN { printf "%.3f", b - a }'; }
prompt() { printf '\033[38;2;232;162;58mtwinslot\033[0m \033[38;2;127;149;141m$\033[0m '; }
type_line() {
    local text=$1 n
    for ((n = 0; n < ${#text}; n++)); do
        printf '%s' "${text:n:1}"
        sleep "$key_delay"
    done
    printf '\n'
}

while IFS= read -r line || [ -n "$line" ]; do
    case $line in
        '' | '#'*) ;;
        '@wait '*) sleep "${line#@wait }" ;;
        '@mark '*) printf '%s %s\n' "${line#@mark }" "$(since_start)" >> "$marks" ;;
        '@say '*) printf '\033[38;2;127;149;141m# %s\033[0m\n' "${line#@say }"; sleep 1 ;;
        *)
            prompt
            sleep 0.3
            type_line "$line"
            bash -c "$line" < /dev/null 2>&1
            rc=$?
            colour='127;211;168'
            [ "$rc" -eq 0 ] || colour='242;192;111'
            printf '\033[38;2;%sm(exit %s)\033[0m\n\n' "$colour" "$rc"
            sleep 1 ;;
    esac
done < "$steps"
prompt
sleep 1
