# -*- coding: utf-8 -*-
"""Fake but plausible stats, so the page can be previewed and screenshotted without real data."""
import random, datetime, math


def fake_stats(year=2026, seed=7):
    r = random.Random(seed)
    srcs = ['claude', 'codex', 'cursor', 'hermes']
    w = dict(claude=1.0, codex=.45, cursor=.3, hermes=.2); start = dict(claude=1, codex=3, cursor=2, hermes=6)
    days = {}; month = {s: [0] * 12 for s in srcs}; hour = [0] * 24; weekday = [0] * 7
    d = datetime.date(year, 1, 6)
    while d <= datetime.date(year, 12, 20):
        season = .5 + .5 * math.sin((d.timetuple().tm_yday - 60) / 58.0)
        if r.random() < .82 or 150 < d.timetuple().tm_yday < 260:
            tot = 0
            for s in srcs:
                if d.month >= start[s]:
                    n = int(r.gammavariate(2.2, 9) * w[s] * (.5 + season) * (1.3 if d.weekday() < 5 else .7))
                    month[s][d.month - 1] += n; tot += n
            if tot:
                days[d.isoformat()] = tot; weekday[d.weekday()] += tot
                for _ in range(tot): hour[min(23, max(0, int(r.choice([r.gauss(10.5, 1.6), r.gauss(15, 2), r.gauss(22, 1.8)])) % 24))] += 1
        d += datetime.timedelta(days=1)
    prompts = sum(days.values()); ds = sorted(days)
    best = cur = 1; bs = be = cs = ds[0]
    for a, b in zip(ds, ds[1:]):
        if (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days == 1: cur += 1
        else: cur = 1; cs = b
        if cur > best: best, bs, be = cur, cs, b
    src = {}
    for s in srcs:
        p = sum(month[s]); first = next(k for k in ds if int(k[5:7]) >= start[s])
        src[s] = dict(prompts=p, sessions=p // 7, all=p // 7 + (p // 3 if s in ('claude', 'hermes') else p // 40), autos=(p // 3 if s in ('claude', 'hermes') else p // 40),
                      first=first, tok=p * 2600000, out=p * 9000, tools=p * 14, hours=p // 30)
    busiest = max(days.items(), key=lambda x: x[1])
    return dict(version=1, year=year, tz=0, hosts=['laptop', 'desktop'], srcs=sorted(srcs, key=lambda s: -src[s]['prompts']), src=src, prompts=prompts, chars=prompts * 140,
                sessions=sum(v['sessions'] for v in src.values()), autos=sum(v['autos'] for v in src.values()), allSessions=sum(v['all'] for v in src.values()),
                month=month, monTot=[sum(month[s][i] for s in srcs) for i in range(12)], days=days, activeDays=len(days), busiest=list(busiest), streak=[best, bs, be],
                hour=hour, night=sum(hour[:5]), weekday=weekday,
                models=[['claude-opus-5-5', 41200], ['gpt-6-astra', 17800], ['claude-fable-5-2', 9100], ['composer-2.5', 6400], ['gpt-5.6-sol', 2300], ['glm-5.3', 800]], nModels=14,
                tok=sum(v['tok'] for v in src.values()), tokOut=sum(v['out'] for v in src.values()), toolCalls=sum(v['tools'] for v in src.values()), shell=prompts * 6,
                say=dict(help=1820, please=640, why=410, thanks=96, question=5200, exclaim=900), slash=[['/clear', 210], ['/compact', 64], ['/model', 31]], notes={},
                phrases=[['continue', 412], ['looks good', 268], ['try again', 190], ['ship it', 141], ['why?', 122], ['explain that simply', 97], ['yes', 88], ['run the tests', 71]],
                topics=[['refactor', 96], ['deploy', 81], ['tests', 77], ['auth', 52], ['dashboard', 47], ['migration', 41], ['docs', 36], ['billing', 29], ['onboarding', 24], ['search', 22], ['cron', 18], ['cache', 15]],
                habits=dict(claude={'n': 18432, 'big': 2211, 'bigAt': 400000, 'rebuild': 737, 'from': '%d-11-21' % year, 'to': '%d-12-20' % year},
                            codex={'n': 6240, 'big': 1067, 'bigAt': 150000, 'from': '%d-03-02' % year, 'to': '%d-12-20' % year}),
                marathon=None, first=dict(src='claude', date=ds[0], ts=0, text=''))
