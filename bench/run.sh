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
    uv venv -q --python 3.12 .venv && uv pip install -q --python .venv/bin/python -r requirements.txt
    python3 -c "from apvbench.core import *; [print(t, base_tree(t)) for t in task_ids()]" ;;
  labels) python3 -m apvbench.label --write ;;
  suite) python3 -m apvbench.suite run ;;
  judge)
    n=$(basename "${2#*:}"); n=${n#claude-}
    for m in static probe; do python3 -m apvbench.judge --model "$2" --mode $m --repeats "${3:-5}" --out "results/$n-$m.jsonl"; done ;;
  score) python3 -m apvbench.score results/*.jsonl --md RESULTS.md; python3 -m apvbench.score results/*.jsonl --corrected --md RESULTS_CORRECTED.md >/dev/null ;;
  *) sed -n 2,8p "$0"; exit 2 ;;
esac
