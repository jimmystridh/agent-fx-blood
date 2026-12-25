#!/bin/sh
# Checks everything: types, unit tests, and the end-to-end suites, a few at a time side by side.
# Needs blood, uv, sqlite3, Chrome, CADDY, and PGHOST, PGPORT, PGUSER and PGPASSWORD for a Postgres it
# may create databases in. A suite for Claude Code uses `claude` if it is there, or else a stand-in.
#
# `units` only does the types and unit tests, `suites` only the end-to-end suites, and names, such as
# `server-on-firestore trace`, only those suites. `NAME-on-STORAGE` keeps conversations somewhere else
# than in Postgres: in a `file`, or in the emulator of `firestore` or `cosmos` at FIRESTORE_URL or
# COSMOS_URL. CHECKS="NAME NAME" picks checks from the server's suite. The suites run against a new
# build of the testbed, or against the program at TESTBED, a full path.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -r "$work"' EXIT
part=${1:-everything}
blood pkg fetch
case $part in everything|units)
  python3 tools/embed_page.py --check
  blood check
  blood test --all-reaching
  blood build python.main -o "$work/python"
  python3 tools/compare_python.py "$work/python" ;;
esac
if [ "$part" = units ]; then exit; fi
testbed=${TESTBED:-$work/testbed}
if [ -z "${TESTBED:-}" ]; then blood build testbed.main -o "$testbed"; fi

failed=0
# Runs suites side by side.
suites() {
  for name in "$@"; do
    suite=${name%-on-*}
    case $suite in server|mcp|telegram|claude_code|package|docs) run=python3 ;; *) run="uv run --quiet" ;; esac
    {
      if [ "$name" != "$suite" ]; then export STORAGE="${name##*-on-}"; fi
      case $name in server-on-*) export FIRST_PORT=17600 ;; esac
      $run "tests/${suite}_tests.py" "$testbed" > "$work/$name.log" 2>&1 && echo ok || echo FAILED
    } > "$work/$name.result" &
  done
  wait
  for name in "$@"; do
    echo "$name: $(cat "$work/$name.result")"
    if [ "$(cat "$work/$name.result")" != ok ]; then failed=1; cat "$work/$name.log"; fi
  done
}
case $part in
  everything|suites)
    suites server trace mcp provider protocol page
    suites server-on-file telegram foundry claude_code
    # These compile programs, which would slow down the checks above that measure time.
    suites package docs ;;
  *) suites "$@" ;;
esac
exit $failed
