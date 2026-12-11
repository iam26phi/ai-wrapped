# -*- coding: utf-8 -*-
"""Merge per-machine collector outputs into one stats.json (numbers only + candidates)."""
import json, re, collections, datetime

C = collections.Counter
SHELL_TOOLS = {'terminal', 'Bash', 'bash', 'exec', 'exec_command', 'shell', 'run_terminal_command_v2', 'local_shell_call', 'Shell'}
NOT_MODELS = {'test', 'default', 'codex-auto-review', '<synthetic>', None, ''}
EN_STOP = set('''the a an and or but if of to in on for with at by from is are was were be been it this that these those i you he she we they
me my your our their not no yes do does did can could will would should have has had just so as about into out up down what how
please thanks then than there here also any all some more most very now let lets get got make made use using need want'''.split())
ZH_STOP = set('一下 現在 可以 這個 什麼 我們 一個 沒有 然後 目前 需要 不要 使用 不是 裡面 看看 覺得 一次 直接 因為 怎麼 所以 應該 如果 這樣 這邊 之後 還是 這些 自己 已經 一點 的話 所有 就是 可能 是否 中的 的問 問題'.split())
TRIM = ' \t\r\n！!。.？?~～，,、'


def _contain_filter(items, keep_ratio=0.75):
    """Drop a gram when a longer gram containing it explains most of its count."""
    out = []
    for g, n in items:
        if any(len(h) > len(g) and g in h and m >= keep_ratio * n for h, m in items):
            continue
        out.append((g, n))
    return out


def merge(datasets):
    S = [s for d in datasets for s in d['sessions']]
    year = datasets[0].get('year') or datetime.date.today().year
    tz = datasets[0].get('tz', 0)
    TZ = datetime.timezone(datetime.timedelta(hours=tz))
    dk = lambda ts: datetime.datetime.fromtimestamp(ts, TZ).strftime('%Y-%m-%d')
    st = C(); ng = C(); wd = C(); wg = C(); sh = C(); sl = C()
    day = collections.defaultdict(C); hour = collections.defaultdict(C); tools = collections.defaultdict(C)
    for d in datasets:
        st.update(d['stat']); ng.update(dict(d['ngram'])); wd.update(dict(d['words'])); wg.update(dict(d.get('wgram', [])))
        sl.update(dict(d['slash']))
        for k, v in d['shorts']: sh[k.strip(TRIM)] += v
        for k in d['day']: day[k].update(d['day'][k])
        for k in d['hour']: hour[k].update({int(a): b for a, b in d['hour'][k].items()})
        for k in d['tools']: tools[k].update(dict(d['tools'][k]))
    is_human = lambda s: s['n_user'] > 0 and (s['src'] != 'hermes' or s.get('human'))
    H = [s for s in S if is_human(s)]; A = [s for s in S if not is_human(s)]
    srcs = sorted(set(s['src'] for s in S), key=lambda k: -st[k + ':prompts'])
    out = dict(version=1, year=year, tz=tz, hosts=[d['host'] for d in datasets], srcs=srcs,
               prompts=sum(st[s + ':prompts'] for s in srcs), chars=sum(st[s + ':chars'] for s in srcs),
               sessions=len(H), autos=len(A), allSessions=len(S), src={})
    for src in srcs:
        al = [s for s in S if s['src'] == src]
        tok = [sum(s['tok'][i] for s in al) for i in range(4)]
        if src == 'claude':
            tok = [tok[0] + st['claude:sub_tok_in'], tok[1] + st['claude:sub_tok_out'], tok[2] + st['claude:sub_tok_cr'], tok[3] + st['claude:sub_tok_cw']]
        ntools = sum(s.get('toolcalls', 0) for s in al) if src == 'hermes' else sum(tools[src].values())
        out['src'][src] = dict(prompts=st[src + ':prompts'], sessions=sum(1 for s in H if s['src'] == src), all=len(al),
                               autos=sum(1 for s in A if s['src'] == src), first=dk(min(s['start'] for s in al)),
                               tok=sum(tok), out=tok[1], tools=ntools, hours=round(sum(s['active_min'] for s in al) / 60))
    out['month'] = {src: [0] * 12 for src in day}
    allday = C()
    for src in day:
        allday.update(day[src])
        for d_, n in day[src].items(): out['month'][src][int(d_[5:7]) - 1] += n
    out['monTot'] = [sum(out['month'][s][i] for s in out['month']) for i in range(12)]
    out['days'] = dict(sorted(allday.items())); out['activeDays'] = len(allday)
    out['busiest'] = list(allday.most_common(1)[0]) if allday else None
    ds = sorted(allday); best = cur = 1 if ds else 0; bs = be = cs = ds[0] if ds else None
    for a, b in zip(ds, ds[1:]):
        if (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days == 1: cur += 1
        else: cur = 1; cs = b
        if cur > best: best, bs, be = cur, cs, b
    out['streak'] = [best, bs, be]
    out['hour'] = [sum(hour[s].get(h, 0) for s in hour) for h in range(24)]
    out['night'] = sum(out['hour'][:5])
    wk = C()
    for d_, n in allday.items(): wk[datetime.date.fromisoformat(d_).weekday()] += n
    out['weekday'] = [wk[i] for i in range(7)]
    models = C()
    for s in S:
        for m, n in (s.get('models') or {}).items():
            if m not in NOT_MODELS: models[m] += (s.get('msgs') or n) if s['src'] == 'hermes' else n
    out['models'] = models.most_common(6); out['nModels'] = len(models)
    out['tok'] = sum(v['tok'] for v in out['src'].values()); out['tokOut'] = sum(v['out'] for v in out['src'].values())
    out['toolCalls'] = sum(v['tools'] for v in out['src'].values())
    out['shell'] = sum(n for src in tools for t, n in tools[src].items() if t in SHELL_TOOLS)
    out['topTools'] = {k: v.most_common(8) for k, v in tools.items()}
    out['say'] = {k[4:]: v for k, v in st.items() if k.startswith('say:')}
    out['slash'] = sl.most_common(5)
    out['notes'] = {k: v for k, v in st.items() if k in ('antigravity:conversations', 'openclaw:trajectory_runs', 'codex:unreadable') and v}
    # ---- usage habits: shares of API requests (only tools that log every request; see README) ----
    hb = {}
    for d in datasets:
        for k, v in (d.get('habits') or {}).items():
            h = hb.setdefault(k, dict(n=0, big=0, bigAt=v.get('bigAt'), first=v['first'], last=v['last']))
            h['n'] += v['n']; h['big'] += v['big']
            if 'rebuild' in v: h['rebuild'] = h.get('rebuild', 0) + v['rebuild']
            h['first'] = min(h['first'], v['first']); h['last'] = max(h['last'], v['last'])
    out['habits'] = {k: dict({x: h[x] for x in ('n', 'big', 'bigAt', 'rebuild') if x in h}, **{'from': dk(h['first']), 'to': dk(h['last'])})
                     for k, h in sorted(hb.items(), key=lambda x: -x[1]['n']) if h['n']}
    # ---- catchphrases: whole short messages you keep sending ----
    shorts = [(k, v) for k, v in sh.most_common(200) if len(k) >= 2 and not k.isdigit() and v >= 3]
    out['phrases'] = [list(x) for x in shorts[:8]]
    grams = _contain_filter([(g, n) for g, n in ng.most_common(4000) if len(g) >= 3])
    wgrams = [(g, n) for g, n in wg.most_common(600) if not all(w in EN_STOP for w in g.split()) and g.split()[0] not in EN_STOP and g.split()[-1] not in EN_STOP]
    out['candidates'] = dict(shorts=shorts[:60], grams=grams[:80], wgrams=wgrams[:60], words=[(w, n) for w, n in wd.most_common(300) if w not in EN_STOP][:80])
    # ---- topics: terms that recur in session titles ----
    titles = [(s['src'], dk(s['start']), s['title']) for s in H if s.get('title')]
    tc = C()
    for _, _, t in titles:
        seen = set(w.lower() for w in re.findall(r'[A-Za-z][A-Za-z0-9.+#-]{2,}', t))
        for run in re.findall(r'[一-鿿]+|[぀-ヿ]+', t):
            for n in (2, 3, 4):
                for i in range(len(run) - n + 1): seen.add(run[i:i + n])
        tc.update(seen)
    terms = _contain_filter([(g, n) for g, n in tc.most_common(600) if n >= 3 and g not in EN_STOP and g not in ZH_STOP], 0.7)
    # drop grams that are a strict piece of an equally common longer gram's neighbour (e.g. 案進 / 專案進)
    terms = [(g, n) for g, n in terms if not any(g != h and g in h and abs(m - n) <= max(2, 0.15 * n) for h, m in terms)]
    out['topics'] = [list(x) for x in terms[:12]]
    out['candidates']['titleTerms'] = terms[:80]
    out['nTitles'] = len(titles)
    # ---- opt-in material (stays in stats.json on your disk; shown only if enabled at build time) ----
    out['marathon'] = [[s.get('title'), s['n_user'], s['src'], dk(s['start'])] for s in sorted(H, key=lambda s: -s['n_user']) if s.get('title')][:4]
    first = sorted(e for d in datasets for e in d['earliest'])[:1]
    out['first'] = dict(ts=first[0][0], date=dk(first[0][0]), src=first[0][1], text=first[0][2]) if first else None
    return out


if __name__ == '__main__':
    import sys
    json.dump(merge([json.load(open(f)) for f in sys.argv[1:]]), sys.stdout, ensure_ascii=False)
