"""Build one lean-judge directory per patch: fresh patched tree, packed bundle, 1-probe wrapper."""
import json, os, shutil, subprocess, sys
from pathlib import Path
S = Path('<SCRATCH>'); V = S / 'v3'
PY = {'K': ('/usr/local/bin/python3', '$PWD'), 'P': (str(V/'envP/bin/python'), '$PWD/src'), 'A': (str(V/'envA/bin/python'), '$PWD')}
def build(out_dir, bug, diff_file, test_output_file):
    d = Path(out_dir); d.mkdir(parents=True); tree = d / 'tree'
    shutil.copytree(V / bug / 'base', tree, ignore=shutil.ignore_patterns('.git', '__pycache__', '.pytest_cache'))
    subprocess.run(['git', 'apply', str(diff_file)], cwd=tree, check=True)
    r = subprocess.run([sys.executable, str(S/'lp/pack_context.py'), '--issue', str(V/bug/'ISSUE.md'), '--diff', str(diff_file),
                        '--tree', str(tree), '--test-output', str(test_output_file), '--out', str(d/'bundle.md')], capture_output=True, text=True, check=True)
    py, pp = PY[bug]
    (d / 'probe.sh').write_text(f'''#!/bin/bash
# ./probe.sh '<one short python command>'   runs inside tree/ with $PY set. At most 1 probe.
D=$(cd "$(dirname "$0")" && pwd); n=$(cat "$D/.probes" 2>/dev/null || echo 0)
if [ "$n" -ge 1 ]; then echo "PROBE BUDGET EXHAUSTED (1 of 1 used). Give your verdict now."; echo '{{"refused": true}}' >> "$D/probes.log"; exit 99; fi
n=$((n+1)); echo $n > "$D/.probes"; s=$(date +%s.%N)
cd "$D/tree" && export PY={py} PYTHONPATH={pp} PYTHONDONTWRITEBYTECODE=1
timeout 120 bash -c "$1"; rc=$?
e=$(date +%s.%N); python3 -c "import json,sys;print(json.dumps(dict(n=int(sys.argv[1]),rc=int(sys.argv[2]),seconds=round(float(sys.argv[4])-float(sys.argv[3]),2),cmd=sys.argv[5])))" $n $rc $s $e "$1" >> "$D/probes.log"
echo "[probe $n of 1 done, exit $rc]"; exit $rc
''')
    os.chmod(d / 'probe.sh', 0o755)
    return json.loads(r.stdout)
if __name__ == '__main__':
    key = json.load(open(S/'me/keys/answer_key.json')); sk = json.load(open(S/'me/keys/stress_key.json'))
    sizes = {}; lean_key = {}
    for pid, e in sorted(key.items()):
        sizes[pid] = build(S/'jb/L'/pid, e['bug'], S/'jb/A'/pid/'patch.diff', S/'jb/A'/pid/'test_output.txt'); lean_key[pid] = dict(bug=e['bug'], label=e['label'], kind=e['kind'])
    n = 28
    for q, e in sorted(sk.items()):
        if e['label'][0] != 'S': continue
        pid = 'P%02d' % n; n += 1
        sizes[pid] = build(S/'jb/L'/pid, 'K', S/'jb/SF'/q/'patch.diff', S/'jb/SF'/q/'test_output.txt'); lean_key[pid] = dict(bug='K', label=e['label'], kind=e['kind'])
    json.dump(sizes, open(S/'lp/bundle_sizes.json', 'w'), indent=1); json.dump(lean_key, open(S/'lp/lean_key.json', 'w'), indent=1)
    for p, s in sizes.items(): print(p, lean_key[p]['bug'], lean_key[p]['label'], s['chars'], s['est_tokens'], [(f['mode'], f.get('shown')) for f in s['files']])
