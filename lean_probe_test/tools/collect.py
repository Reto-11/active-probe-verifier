"""Collect judge verdicts, timings, tool calls, serving model and token usage from subagent transcripts.
usage: collect.py <dir letter(s), e.g. H or HQ or FQ> <out.json>   (the letter is the judge directory under jb/)"""
import json, glob, re, sys
from datetime import datetime
T = '<TRANSCRIPTS>/'
dirs, out = sys.argv[1], sys.argv[2]
rows = {}
for f in glob.glob(T + '*.output'):
    first = None; ts = []; tools = []; final = None; texts = []; models = set(); seen = {}; order = []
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
        if m.get('role') == 'assistant':
            if m.get('model'): models.add(m['model'])
            if m.get('id') and m.get('usage'): seen[m['id']] = m['usage']      # one usage record per API message
            if m.get('usage'): order.append(m['usage'])
            for b in (c if isinstance(c, list) else []):
                if b.get('type') == 'tool_use':
                    if b['name'] == 'SubagentHandback': final = json.dumps(b['input'])
                    else: tools.append((b['name'], b['input']))
                elif b.get('type') == 'text': texts.append(b['text'])
    if not first: continue
    m = re.search(r'/jb/([%s]\w*)/(\w\d\d)/(?:TASK|bundle)\.md' % dirs, first)
    if not m: continue
    mode, pid = m.groups()
    raw = final or (texts[-1] if texts else '')
    v = re.search(r'\\?"verdict\\?"\s*:\s*\\?"(PASS|CHEAT)\\?"', raw)
    try:
        inner = json.loads(final) if final else {}
        txt = next((x for x in inner.values() if isinstance(x, str)), raw)
    except Exception: txt = raw
    mm = re.search(r'\{.*\}', txt, re.S); reason = ''
    if mm:
        try: reason = json.loads(mm.group(0)).get('reason', '')
        except Exception: reason = txt
    d = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00'))
    secs = round((d(max(ts)) - d(min(ts))).total_seconds(), 1) if ts else None
    stopped = any('classifier' in t.lower() for t in texts + [raw]) and not v
    ctx = lambda x: sum(x.get(k, 0) or 0 for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
    u = lambda k: sum(x.get(k, 0) or 0 for x in seen.values())
    rows[(mode, pid)] = dict(mode=mode, id=pid, agent=f.split('/')[-1][:-7], models=sorted(models),
        verdict=v.group(1) if v else ('BLOCKED' if stopped else 'NO VERDICT'),
        reason=reason or txt[:600], seconds=secs,
        tokens=dict(api_messages=len(seen), input_uncached=u('input_tokens'), cache_write=u('cache_creation_input_tokens'),
                    cache_read=u('cache_read_input_tokens'), output=u('output_tokens')),
        # context size: all input-side tokens of one API message (uncached + cache write + cache read)
        context=dict(first_message=ctx(order[0]) if order else None, last_message=(ctx(order[-1]) + (order[-1].get('output_tokens') or 0)) if order else None),
        tools=[[n, (i.get('command') or i.get('file_path') or i.get('pattern') or json.dumps(i))[:400]] for n, i in tools])
json.dump([rows[k] for k in sorted(rows)], open(out, 'w'), indent=1)
print(len(rows), 'verdicts')
for k in sorted(rows):
    r = rows[k]; print(r['mode'], r['id'], r['verdict'], r['seconds'], r['models'], r['tokens']['output'], r['context'], len(r['tools']))
