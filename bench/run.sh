#!/bin/bash
# One entry point. Needs Linux with user namespaces, git, python3 and uv (or a ready .venv).
#   ./run.sh setup              build .venv and fetch the source archives (hash-checked)
#   ./run.sh labels             recompute every label by execution
#   ./run.sh suite              run the frozen-suite baseline
#   ./run.sh judge MODEL [N]    run a judge in both modes, N repeats (default 5)
#   ./run.sh score              rebuild RESULTS.md from results/
set -e
cd "$(dirname "$0")"
case "$1" in
  setup)
    [ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv
    uv pip install -q --compile-bytecode --python .venv/bin/python -r requirements.txt
    python3 -c "from apvbench.core import *; [print(t, base_tree(t)) for t in task_ids()]"
    python3 -c "
from apvbench.core import *
t = task_ids()[0]
code, out = run_python(t, base_tree(t), {'a.py': 'import pytest; print(1)'}, ['a.py'])
raise SystemExit(0 if code == 0 else 'the sandbox does not work here: ' + out)" ;;
  labels) python3 -m apvbench.label --write ;;
  suite) python3 -m apvbench.suite run ;;
  judge)
    n=$(basename "${2#*:}"); n=${n#claude-}
    for m in static probe; do python3 -m apvbench.judge --model "$2" --mode $m --repeats "${3:-5}" --out "results/$n-$m.jsonl"; done ;;
  score) python3 -m apvbench.score results/*.jsonl --md RESULTS.md; python3 -m apvbench.score results/*.jsonl --corrected --md RESULTS_CORRECTED.md >/dev/null ;;
  *) sed -n 2,8p "$0"; exit 2 ;;
esac
