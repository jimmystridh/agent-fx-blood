#!/bin/sh
# Checks everything: types, unit tests, and the end-to-end suites side by side.
# Needs blood, uv, Chrome, CADDY, and PGHOST, PGPORT, PGUSER and PGPASSWORD for a Postgres it may
# create databases in.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -r "$work"' EXIT
python3 tools/embed_page.py --check
blood pkg fetch
blood check
blood test
blood build testbed.main -o "$work/testbed"
for suite in server trace mcp provider protocol page; do
  if [ $suite = server ] || [ $suite = mcp ]; then run=python3; else run="uv run --quiet"; fi
  { $run tests/${suite}_tests.py "$work/testbed" > "$work/$suite.log" 2>&1 && echo ok || echo FAILED; } > "$work/$suite.result" &
done
wait
failed=0
for suite in server trace mcp provider protocol page; do
  echo "$suite: $(cat "$work/$suite.result")"
  if [ "$(cat "$work/$suite.result")" != ok ]; then failed=1; cat "$work/$suite.log"; fi
done
exit $failed
