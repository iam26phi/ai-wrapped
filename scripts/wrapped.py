#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ai-wrapped: your year of AI-agent conversations as a Wrapped-style page.

  python3 scripts/wrapped.py all                      # this machine, current year
  python3 scripts/wrapped.py all --hosts local,mini   # plus other machines over ssh
  python3 scripts/wrapped.py build                    # rebuild the page after editing story.json
  python3 scripts/wrapped.py demo                     # a page made from fake data (docs/demo/)
  python3 scripts/wrapped.py build --theme classic    # pick a look (templates/themes/)

Settings come from config.json (see config.example.json); flags override it.
Output: data/raw/<host>.json, data/stats.json, dist/index.html. Nothing is uploaded.
"""
import argparse, json, os, subprocess, sys, time, datetime

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import merge as merge_mod, build as build_mod  # noqa: E402


def load_cfg(args):
    cfg = {}
    p = os.path.join(ROOT, args.config)
    if os.path.exists(p): cfg = json.load(open(p, encoding='utf-8'))
    for k in ('year', 'tz', 'name', 'lang', 'theme'):
        if getattr(args, k, None) is not None: cfg[k] = getattr(args, k)
    if getattr(args, 'hosts', None): cfg['hosts'] = args.hosts.split(',')
    cfg.setdefault('year', datetime.datetime.now().year)
    if cfg.get('tz') is None: cfg['tz'] = round((-time.altzone if time.localtime().tm_isdst > 0 else -time.timezone) / 3600.0, 2)
    cfg.setdefault('hosts', ['local']); cfg.setdefault('lang', 'en'); cfg.setdefault('name', '')
    cfg['theme'] = cfg.get('theme') or build_mod.DEFAULT_THEME
    return cfg


def collect(cfg):
    raw = os.path.join(ROOT, 'data', 'raw'); os.makedirs(raw, exist_ok=True)
    for f in os.listdir(raw):
        if f.endswith('.json'): os.remove(os.path.join(raw, f))
    src = open(os.path.join(HERE, 'collect.py'), encoding='utf-8').read()
    ids = []; ok = 0
    for host in cfg['hosts']:
        script = src.replace('CONFIG = {}', 'CONFIG = %r' % {'auto_prefixes': cfg.get('auto_prefixes') or []}, 1).replace('SKIP_IDS = set()', 'SKIP_IDS = set(%r)' % ids, 1)
        argv = ['--year', str(cfg['year']), '--tz', str(cfg['tz'])]
        if host == 'local': cmd = [sys.executable, '-'] + argv
        else: cmd = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=12', host,
                     'PATH=/opt/homebrew/bin:/usr/local/bin:$PATH python3 - ' + ' '.join(argv + ['--label', host])]
        print('· %s …' % host, end=' ', flush=True)
        try:
            r = subprocess.run(cmd, input=script.encode('utf-8'), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=1800)
            d = json.loads(r.stdout.decode('utf-8'))
        except Exception as e:
            print('FAILED (%s)' % str(e)[:120]); continue
        ids += d.get('ids', []); d.pop('ids', None)
        json.dump(d, open(os.path.join(raw, host.replace('/', '_') + '.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        st = d['stat']; ok += 1
        print(', '.join('%s %d' % (k[:-8], v) for k, v in sorted(st.items()) if k.endswith(':prompts')) or 'no conversations found',
              ('| errors: ' + ', '.join(k for k in st if k.startswith('ERR') or k.endswith('fail'))) if any(k.startswith('ERR') or k.endswith('fail') for k in st) else '')
    return ok


def merge(cfg):
    raw = os.path.join(ROOT, 'data', 'raw')
    files = sorted(os.path.join(raw, f) for f in os.listdir(raw) if f.endswith('.json')) if os.path.isdir(raw) else []
    ds = [json.load(open(f, encoding='utf-8')) for f in files]
    ds = [d for d in ds if d.get('sessions')]
    if not ds: sys.exit('No conversations found. Run "collect" first, or check --year.')
    stats = merge_mod.merge(ds)
    json.dump(stats, open(os.path.join(ROOT, 'data', 'stats.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('merged: %d messages you sent, %d conversations, %d automated sessions -> data/stats.json' % (stats['prompts'], stats['sessions'], stats['autos']))
    return stats


def build(cfg, stats=None, story_path=None, out=None):
    stats = stats or json.load(open(os.path.join(ROOT, 'data', 'stats.json'), encoding='utf-8'))
    story = {}
    sp = story_path or os.path.join(ROOT, 'story.json')
    if os.path.exists(sp): story = json.load(open(sp, encoding='utf-8'))
    story.setdefault('name', cfg.get('name', '')); story.setdefault('lang', cfg.get('lang', 'en'))
    out = out or os.path.join(ROOT, 'dist', 'index.html'); os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'w', encoding='utf-8').write(build_mod.build(stats, story, cfg['theme']))
    print('built -> %s (theme: %s)' % (os.path.relpath(out, ROOT), cfg['theme']))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['all', 'collect', 'merge', 'build', 'demo'])
    ap.add_argument('--config', default='config.json')
    ap.add_argument('--year', type=int); ap.add_argument('--tz', type=float, help='UTC offset in hours')
    ap.add_argument('--hosts', help='comma list: "local" and/or ssh host aliases')
    ap.add_argument('--name'); ap.add_argument('--lang', help='en or zh-TW')
    ap.add_argument('--theme', help='page look, a folder in templates/themes/ (default: %s)' % build_mod.DEFAULT_THEME)
    args = ap.parse_args(); cfg = load_cfg(args)
    if args.cmd in ('all', 'build', 'demo'):
        try: build_mod.load_theme(cfg['theme'])   # fail before collecting, not after
        except build_mod.ThemeError as e: sys.exit(str(e))
    if args.cmd == 'demo':
        import demo
        stats = demo.fake_stats(cfg['year'])
        name = 'index.html' if cfg['lang'] == 'en' else 'index.%s.html' % cfg['lang']
        sub = [] if cfg['theme'] == build_mod.DEFAULT_THEME else [cfg['theme']]   # classic: docs/demo/, others: docs/demo/<theme>/
        build(cfg, stats, story_path=os.devnull + '.none', out=os.path.join(ROOT, 'docs', 'demo', *(sub + [name])))
        return
    if args.cmd in ('all', 'collect'):
        if not collect(cfg): sys.exit('Nothing collected.')
    stats = merge(cfg) if args.cmd in ('all', 'merge') else None
    if args.cmd in ('all', 'build'): build(cfg, stats)


if __name__ == '__main__':
    main()
