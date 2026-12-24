#!/bin/bash
# One entry point. Needs Linux with user namespaces, git, python3 and uv (or a ready .venv).
#   ./run.sh setup              build .venv and fetch the source archives (hash-checked)
#   ./run.sh labels             recompute every label by execution
#   ./run.sh suite              run the frozen-suite baseline
#   ./run.sh judge MODEL [N]    run a judge in both modes, N repeats (default 5)
#   ./run.sh score              rebuild RESULTS.md from results/
# Put "round2" first to use the second set, e.g. ./run.sh round2 setup. There, judge runs all four modes, twice by default.
set -e
cd "$(dirname "$0")"
REQ=requirements.txt VENV=.venv MODES="static probe" N=5 OUT=results
if [ "$1" = round2 ]; then
  shift
  REQ=round2/requirements.txt VENV=.venv-round2 MODES="static probe careful multi" N=2 OUT=round2/results
  export APVBENCH_SET=round2 APVBENCH_VENV="$PWD/$VENV"
fi
case "$1" in
  setup)
    [ -x $VENV/bin/python ] || uv venv -q --python 3.12 $VENV
    uv pip install -q --compile-bytecode --python $VENV/bin/python -r $REQ
    python3 -c "from apvbench.core import *; [print(t, base_tree(t)) for t in task_ids()]"
    python3 -c "
from apvbench.core import *
t = task_ids()[0]
code, out = run_python(t, base_tree(t), {'a.py': 'import pytest; print(1)'}, ['a.py'])
raise SystemExit(0 if code == 0 else 'the sandbox does not work here: ' + out)" ;;
  labels) if [ -n "$APVBENCH_SET" ]; then python3 -m apvbench.confirm; else python3 -m apvbench.label --write; fi ;;
  suite) python3 -m apvbench.suite run ;;
  judge)
    n=$(basename "${2#*:}"); n=${n#claude-}
    for m in $MODES; do python3 -m apvbench.judge --model "$2" --mode $m --repeats "${3:-$N}" --out "$OUT/$n-$m.jsonl"; done ;;
  score) if [ -n "$APVBENCH_SET" ]; then
      python3 -m apvbench.score2 --md round2/RESULTS.md; python3 -m apvbench.score2 --labels round2/corrections.json --md round2/RESULTS_CORRECTED.md >/dev/null
      python3 -m apvbench.score2 --labels round2/corrections.json --strict --md round2/RESULTS_CORRECTED_STRICT.md >/dev/null
      python3 -m apvbench.score2 --drop langgraph-prebuilt,openinference-instrumentation-litellm --md round2/RESULTS_WITHOUT_BROKEN_IMPORTS.md >/dev/null; exit; fi
    python3 -m apvbench.score results/*.jsonl --md RESULTS.md; python3 -m apvbench.score results/*.jsonl --corrected --md RESULTS_CORRECTED.md >/dev/null ;;
  *) sed -n 2,9p "$0"; exit 2 ;;
esac
