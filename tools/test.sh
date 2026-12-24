#!/bin/sh
# Checks everything: types, unit tests, and the end-to-end suites, a few at a time side by side.
# Needs blood, uv, sqlite3, Chrome, CADDY, and PGHOST, PGPORT, PGUSER and PGPASSWORD for a Postgres it
# may create databases in. A suite for Claude Code uses `claude` if it is there, or else a stand-in.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -r "$work"' EXIT
python3 tools/embed_page.py --check
blood pkg fetch
blood check
blood test --all-reaching
blood build testbed.main -o "$work/testbed"

failed=0
# Runs suites side by side. `NAME-on-file` runs one with its conversations in a file and not in Postgres.
suites() {
  for name in "$@"; do
    suite=${name%-on-file}
    case $suite in server|mcp|telegram|claude_code) run=python3 ;; *) run="uv run --quiet" ;; esac
    {
      if [ "$name" != "$suite" ]; then export STORAGE=file FIRST_PORT=17600; fi
      $run tests/${suite}_tests.py "$work/testbed" > "$work/$name.log" 2>&1 && echo ok || echo FAILED
    } > "$work/$name.result" &
  done
  wait
  for name in "$@"; do
    echo "$name: $(cat "$work/$name.result")"
    if [ "$(cat "$work/$name.result")" != ok ]; then failed=1; cat "$work/$name.log"; fi
  done
}
suites server trace mcp provider protocol page
suites server-on-file telegram foundry claude_code
exit $failed
