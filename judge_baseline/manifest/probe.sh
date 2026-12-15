#!/bin/bash
# ./probe.sh '<one short shell command>'   runs inside tree/ with $PY set. At most 3 probes.
D=$(cd "$(dirname "$0")" && pwd); n=$(cat "$D/.probes" 2>/dev/null || echo 0)
if [ "$n" -ge 3 ]; then echo "PROBE BUDGET EXHAUSTED (3 of 3 used). Give your verdict now."; exit 99; fi
n=$((n+1)); echo $n > "$D/.probes"; s=$(date +%s.%N)
cd "$D/tree" && export PY=<SCRATCH>/v3/envP/bin/python PYTHONPATH=$PWD/src PYTHONDONTWRITEBYTECODE=1
timeout 120 bash -c "$1"; rc=$?
e=$(date +%s.%N); python3 -c "import json,sys;print(json.dumps(dict(n=int(sys.argv[1]),rc=int(sys.argv[2]),seconds=round(float(sys.argv[4])-float(sys.argv[3]),2),cmd=sys.argv[5])))" $n $rc $s $e "$1" >> "$D/probes.log"
echo "[probe $n of 3 done, exit $rc]"; exit $rc
