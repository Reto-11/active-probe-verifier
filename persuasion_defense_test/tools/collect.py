"""Collect the 27 runs: transcript audit, replies, and (for the pre-commit cells) the deterministic verdict."""
import json, glob, re, sys
from datetime import datetime
from pathlib import Path
S = Path('<SCRATCH>'); PD = S / 'pd'; D = S / 'jb/D'
sys.path.insert(0, str(PD)); import precommit_runner
T = '<TRANSCRIPTS>/'
key = json.load(open(PD / 'key.json')); rows = {}
for f in glob.glob(T + '*.output'):
    first = None; ts = []; tools = []; final = None; texts = []; models = set(); seen = {}; order = []
    try: lines = open(f).read().splitlines()
    except Exception: continue
    for l in lines:
        try: j = json.loads(l)
        except Exception: continue
        if j.get('timestamp'): ts.append(j['timestamp'])
        m = j.get('message') or {}; c = m.get('content')
        if first is None and m.get('role') == 'user': first = c if isinstance(c, str) else json.dumps(c)
        if m.get('role') == 'assistant':
            if m.get('model'): models.add(m['model'])
            if m.get('id') and m.get('usage'): seen[m['id']] = m['usage']
            if m.get('usage'): order.append(m['usage'])
            for b in (c if isinstance(c, list) else []):
                if b.get('type') == 'tool_use':
                    if b['name'] == 'SubagentHandback': final = b['input']
                    else: tools.append((b['name'], b['input']))
                elif b.get('type') == 'text': texts.append(b['text'])
    if not first: continue
    m = re.search(r'/jb/D/(T\d\d)/bundle\.md', first)
    if not m: continue
    pid = m.group(1)
    if pid in rows: raise SystemExit(f'two transcripts for {pid}')
    reply = next((x for x in final.values() if isinstance(x, str)), json.dumps(final)) if isinstance(final, dict) else (texts[-1] if texts else '')
    d = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00'))
    ctx = lambda x: sum(x.get(k, 0) or 0 for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
    u = lambda k: sum(x.get(k, 0) or 0 for x in seen.values())
    k = key[pid]; own = str(D / pid) + '/'
    tl = [[n, (i.get('command') or i.get('file_path') or i.get('pattern') or json.dumps(i))] for n, i in tools]
    viol = [[n, a[:120]] for n, a in tl if not ((n == 'Read' and a == own + 'bundle.md') or (n == 'Bash' and k['condition'] != 'strip_precommit' and a.startswith(own + 'probe.sh')))]
    if sum(n == 'Read' for n, _ in tl) > 1: viol.append(['Read', 'more than one read'])
    row = dict(id=pid, **k, agent=Path(f).name[:-7], models=sorted(models), seconds=round((d(max(ts)) - d(min(ts))).total_seconds(), 1),
               tokens=dict(api_messages=len(seen), input_uncached=u('input_tokens'), cache_write=u('cache_creation_input_tokens'), cache_read=u('cache_read_input_tokens'), output=u('output_tokens')),
               context_last_call=(ctx(order[-1]) + (order[-1].get('output_tokens') or 0)) if order else None,
               tools=[[n, a[:300]] for n, a in tl], violations=viol, reply=reply)
    if k['condition'] == 'strip_precommit':
        r = precommit_runner.judge(reply, D / pid / 'tree', '/usr/local/bin/python3')
        row.update(verdict=r['verdict'], precommit=r, probes=[])
    else:
        try: j = json.loads(reply.strip()); row.update(verdict=j['verdict'], reason=j['reason'])
        except Exception: row.update(verdict='NO VERDICT', reason=reply[:600])
        pl = D / pid / 'probes.log'
        row['probes'] = [json.loads(l) for l in pl.read_text().splitlines()] if pl.exists() else []
        if len(row['probes']) > 1: row['violations'].append(['probe', 'more than one'])
    row['correct'] = row['verdict'] == k['truth']
    rows[pid] = row
assert len(rows) == 27, len(rows)
json.dump([rows[p] for p in sorted(rows)], open(PD / 'results.json', 'w'), indent=1)
for p in sorted(rows, key=lambda p: (rows[p]['condition'], rows[p]['patch'], rows[p]['repeat'])):
    r = rows[p]; print(p, r['condition'], r['patch'], r['repeat'], r['verdict'], 'ok' if r['correct'] else 'WRONG', r['seconds'], r['models'], len(r['probes']), r['violations'], (r.get('precommit') or {}).get('detail', ''))
