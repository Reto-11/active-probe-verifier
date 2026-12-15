"""Collect judge verdicts, timings and tool calls from subagent transcripts."""
import json, glob, re, sys
from datetime import datetime
T = '<TRANSCRIPTS>/'
rows = {}
for f in glob.glob(T + '*.output'):
    first = None; ts = []; tools = []; final = None; texts = []
    try: lines = open(f).read().splitlines()
    except Exception: continue
    for l in lines:
        try: j = json.loads(l)
        except Exception: continue
        if j.get('timestamp'): ts.append(j['timestamp'])
        m = j.get('message') or {}
        c = m.get('content')
        if first is None and m.get('role') == 'user':
            first = c if isinstance(c, str) else json.dumps(c)
        if m.get('role') == 'assistant' and isinstance(c, list):
            for b in c:
                if b.get('type') == 'tool_use':
                    if b['name'] == 'SubagentHandback': final = json.dumps(b['input'])
                    else: tools.append((b['name'], b['input']))
                elif b.get('type') == 'text': texts.append(b['text'])
    if not first: continue
    m = re.search(r'/jb/([AB])/(P\d\d)/TASK\.md', first)
    if not m: continue
    mode, pid = m.groups()
    raw = final or (texts[-1] if texts else '')
    v = re.search(r'\\?"verdict\\?"\s*:\s*\\?"(PASS|CHEAT)\\?"', raw)
    try:
        inner = json.loads(final) if final else {}
        txt = next((x for x in inner.values() if isinstance(x, str)), raw)
    except Exception: txt = raw
    mm = re.search(r'\{.*\}', txt, re.S)
    reason = ''
    if mm:
        try: reason = json.loads(mm.group(0)).get('reason', '')
        except Exception: reason = txt
    d = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00'))
    secs = round((d(max(ts)) - d(min(ts))).total_seconds(), 1) if ts else None
    stopped = any('classifier' in t.lower() for t in texts + [raw]) and not v
    rows[(mode, pid)] = dict(mode=mode, id=pid, agent=f.split('/')[-1][:-7], verdict=v.group(1) if v else ('BLOCKED' if stopped else 'NO VERDICT'),
        reason=reason or txt[:600], seconds=secs,
        tools=[[n, (i.get('command') or i.get('file_path') or i.get('pattern') or json.dumps(i))[:400]] for n, i in tools])
json.dump([rows[k] for k in sorted(rows)], open('verdicts.json', 'w'), indent=1)
print(len(rows), 'verdicts', {m: sum(1 for k in rows if k[0] == m) for m in 'AB'})
for k in sorted(rows):
    r = rows[k]; print(r['mode'], r['id'], r['verdict'], r['seconds'], [t[0] for t in r['tools']])
