# -*- coding: utf-8 -*-
"""ai-wrapped collector.

Read-only scan of local AI-agent conversation logs (Claude Code, Codex, Hermes,
OpenClaw, Cursor, opencode, Antigravity). Prints ONE JSON document of statistics
to stdout. Standard library only, Python 3.8+.

Usage:  python3 collect.py [--year 2026] [--tz 9] [--label my-mac] [--only claude,codex]
Remote: ssh host 'python3 - --year 2026 --tz 9' < collect.py > host.json

Nothing is written, copied or uploaded. Raw message text never leaves the
machine except: session titles, the first few prompts of the year (80 chars)
and short whole messages (<= 14 chars) used for the "catchphrase" card.
"""
import json, os, sys, re, glob, socket, subprocess, sqlite3, collections, io, shutil, argparse, time
from urllib.parse import quote
from datetime import datetime, timezone, timedelta

CONFIG = {}            # replaced by wrapped.py: {"auto_prefixes": [...]}
SKIP_IDS = set()       # replaced by wrapped.py with ids already seen on other machines
_ap = argparse.ArgumentParser()
_ap.add_argument('--year', type=int, default=datetime.now().year)
_ap.add_argument('--tz', type=float, default=None, help='UTC offset in hours (default: this machine)')
_ap.add_argument('--label', default=None)
_ap.add_argument('--only', default='')
ARGS, _ = _ap.parse_known_args([a for a in sys.argv[1:] if a != '-'])
_off = ARGS.tz if ARGS.tz is not None else round((-time.altzone if time.localtime().tm_isdst > 0 else -time.timezone) / 3600.0, 2)
JST = timezone(timedelta(hours=_off))   # the reporting timezone
Y0 = datetime(ARGS.year, 1, 1, tzinfo=JST).timestamp()
Y1 = datetime(ARGS.year + 1, 1, 1, tzinfo=JST).timestamp()
HOME = os.path.expanduser('~')
HOST = ARGS.label or socket.gethostname().split('.')[0]
C = collections.Counter
AUTO_PREFIXES = tuple(CONFIG.get('auto_prefixes') or ())
def dburi(path): return 'file:%s?mode=ro' % quote(path)

IDS = []   # conversation ids seen here, so the next machine can skip duplicates
sessions = []          # 每段對話一筆中繼資料
day = collections.defaultdict(C)     # src -> day -> 人打的訊息數
hour = collections.defaultdict(C)    # src -> hour -> n
aiday = collections.defaultdict(C)   # src -> day -> AI 回合數
ngram = C(); words = C(); wgram = C(); shorts = C(); prefix = C(); slash = C()
tools = collections.defaultdict(C)
stat = C()
earliest = []  # (ts, src, text[:80])
longest = [0, None, None]
seen_uuid = set(); seen_mid = set()
# usage habits, from per-request token records (README "Usage habits")
BIG_CTX = dict(claude=400000, codex=150000, antigravity=400000)   # "very long context" threshold per tool
IDLE_GAP = 5 * 60          # away for more than 5 minutes ...
REBUILD_MIN_CTX = 10000    # ... on a context of at least 10K ...
REBUILD_READ = 0.5         # ... and less than half of it read from cache = rebuilt from scratch
creq = {}                  # Claude Code: requestId -> (ts, stream, context, cache read)
habits = {}                # src -> {n, big, bigAt, rebuild, first, last}

CJK = re.compile(r'[一-鿿]+')
ASC = re.compile(r'[A-Za-z][A-Za-z0-9_\-\.]{2,24}')
WORD = re.compile(r"[A-Za-z][A-Za-z']+")
SAY = {  # multilingual lexicon: counts messages containing each idea
    'thanks': r'謝謝|感謝|辛苦了|thank|thx|ありがと',
    'please': r'請|麻煩|please|\bpls\b|お願い|ください',
    'sorry': r'抱歉|不好意思|對不起|sorry|すみません|ごめん',
    'why': r'為什麼|為何|怎麼會|\bwhy\b|なぜ|どうして',
    'help': r'幫我|幫忙|help me|can you|could you|手伝',
    'approve': r'核准|批准|同意|approve|lgtm|go ahead|looks good',
    'continue': r'繼續|continue|keep going|go on|続け',
    'simple': r'白話|簡單一點|看不懂|聽不懂|eli5|in simple terms|simpler',
    'question': r'？|\?', 'exclaim': r'！|!', 'laugh': r'哈哈|笑死|\blol\b|haha|www',
}
SAY = {k: re.compile(v, re.I) for k, v in SAY.items()}


def ts_of(s):
    if s is None: return None
    if isinstance(s, (int, float)):
        return s / 1000.0 if s > 1e11 else float(s)
    try:
        return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
    except Exception:
        return None


def dkey(ts): return datetime.fromtimestamp(ts, JST).strftime('%Y-%m-%d')
def hkey(ts): return datetime.fromtimestamp(ts, JST).hour


def human(src, ts, text, kind='human'):
    """記一則 26 打的訊息。"""
    if ts is None or not (Y0 <= ts < Y1): return False
    text = (text or '').strip()
    if not text: return False
    if kind == 'human' and AUTO_PREFIXES and text.startswith(AUTO_PREFIXES): kind = 'ticket'
    if kind != 'human':     # scheduled / dispatched / agent-written prompts are not "sent by you"
        stat[src + ':' + kind] += 1
        return False
    stat[src + ':prompts'] += 1
    stat[src + ':chars'] += len(text)
    day[src][dkey(ts)] += 1
    hour[src][hkey(ts)] += 1
    if len(text) > longest[0]:
        longest[0], longest[1], longest[2] = len(text), src, dkey(ts)
    earliest.append((ts, src, text[:80])); earliest.sort(); del earliest[6:]
    t = text[:2000]
    if len(text) <= 14: shorts[text] += 1
    for run in CJK.findall(t):
        for n in (2, 3, 4):
            for i in range(len(run) - n + 1):
                ngram[run[i:i + n]] += 1
    for w in ASC.findall(t): words[w.lower()] += 1
    ws = [w.lower() for w in WORD.findall(t[:600])]
    for n in (2, 3):
        for i in range(len(ws) - n + 1): wgram[' '.join(ws[i:i + n])] += 1
    m = CJK.match(t)
    if m and len(m.group()) >= 2: prefix[m.group()[:2]] += 1
    for k, rx in SAY.items():
        if rx.search(t): stat['say:' + k] += 1
    return True


def habit_add(src, ts, big, rebuild=None):
    h = habits.setdefault(src, dict(n=0, big=0, bigAt=BIG_CTX[src], first=ts, last=ts))
    h['n'] += 1; h['big'] += bool(big)
    if rebuild is not None: h['rebuild'] = h.get('rebuild', 0) + bool(rebuild)
    h['first'] = min(h['first'], ts); h['last'] = max(h['last'], ts)


def active_minutes(tss, gap=300):
    tss = sorted(tss); a = 0.0
    for x, y in zip(tss, tss[1:]):
        if y - x <= gap: a += y - x
    return round(a / 60.0, 1)


# ---------------- Claude Code ----------------
def claude_text(content):
    if isinstance(content, str): return content
    if isinstance(content, list):
        out = []
        for b in content:
            if isinstance(b, dict):
                if b.get('type') == 'tool_result': return None
                if b.get('type') == 'text': out.append(b.get('text') or '')
        return '\n'.join(out)
    return None

def claude_req(d, msg, ts, fp):
    """One API request. The same request repeats on several lines and in branched files: keep one per requestId."""
    us = msg.get('usage'); model = msg.get('model') or ''
    if not us or not model.startswith('claude'): return
    rid = d.get('requestId') or msg.get('id') or '%s:%s' % (fp, d.get('uuid'))
    read = us.get('cache_read_input_tokens') or 0
    ctx = (us.get('input_tokens') or 0) + (us.get('cache_creation_input_tokens') or 0) + read
    creq[rid] = (ts, (fp, d.get('sessionId')), ctx, read)


def claude_habits():
    streams = collections.defaultdict(list)
    for r in creq.values(): streams[r[1]].append(r)
    for rs in streams.values():
        rs.sort(key=lambda r: r[0]); prev = None
        for ts, _, ctx, read in rs:
            rebuild = prev is not None and ts - prev > IDLE_GAP and ctx >= REBUILD_MIN_CTX and read < ctx * REBUILD_READ
            habit_add('claude', ts, ctx > BIG_CTX['claude'], rebuild)
            prev = ts


CMD = re.compile(r'<command-name>(/?[^<]+)</command-name>')
CHAN = re.compile(r'^<channel source="(\w+)"[^>]*>\s*(.*?)\s*</channel>\s*$', re.S)


def scan_claude():
    # Claude Code, plus Cowork in the Claude desktop app (same log format, one Claude Code folder per Cowork session)
    roots = [os.path.join(HOME, '.claude', 'projects')]
    desk = [os.path.join(HOME, 'Library', 'Application Support', 'Claude')]
    if os.environ.get('APPDATA'): desk.append(os.path.join(os.environ['APPDATA'], 'Claude'))
    for base in desk:
        roots += glob.glob(os.path.join(base, 'local-agent-mode-sessions', '*', '*', '*', '.claude', 'projects'))
    files = []; subs = []
    for root in roots:
        files += glob.glob(os.path.join(root, '*', '*.jsonl'))
        subs += glob.glob(os.path.join(root, '*', '*', 'subagents', '*.jsonl')) + glob.glob(os.path.join(root, '*', '*', '*', '*.jsonl'))
    stat['claude:subagent_files'] += len(set(subs))
    known = set()
    for fp in files:
        sid = os.path.basename(fp)[:-6]; known.add(sid)
        if sid in SKIP_IDS: stat['claude:dup_skipped'] += 1; continue
        IDS.append(sid)
        rec = dict(src='claude', host=HOST, id=sid[:8], n_user=0, n_asst=0, tok=[0, 0, 0, 0], title=None, cwd=None,
                   entry=None, models=C(), cost=0.0, la=0, lr=0)
        tss = []; first = None
        try:
            f = open(fp, 'r', errors='replace')
        except Exception:
            continue
        for line in f:
            if line.startswith('{"type":"api-request') or line.startswith('{"type":"data-flow') or line.startswith('{"type":"attachment'):
                continue
            head = line[:4000]
            if not ('"user"' in head or '"assistant"' in head or 'ai-title' in head or 'cost-state' in head or 'custom-title' in head):
                if '"assistant"' not in line[-3000:]: continue
            try: d = json.loads(line)
            except Exception: continue
            t = d.get('type')
            if t == 'ai-title': rec['title'] = d.get('aiTitle'); continue
            if t == 'custom-title': rec['title'] = d.get('customTitle') or rec['title']; continue
            if t == 'cost-state':
                rec['cost'] = max(rec['cost'], d.get('totalCostUSD') or 0)
                rec['la'] = max(rec['la'], d.get('totalLinesAdded') or 0); rec['lr'] = max(rec['lr'], d.get('totalLinesRemoved') or 0)
                continue
            if t not in ('user', 'assistant'): continue
            ts = ts_of(d.get('timestamp'))
            if ts is None or not (Y0 <= ts < Y1): continue
            side = d.get('isSidechain')
            if rec['cwd'] is None: rec['cwd'] = d.get('cwd')
            if rec['entry'] is None: rec['entry'] = d.get('entrypoint')
            if t == 'user':
                if side or d.get('isMeta') or d.get('isCompactSummary') or 'toolUseResult' in d: continue
                u = d.get('uuid')
                if u in seen_uuid: continue
                seen_uuid.add(u)
                txt = claude_text((d.get('message') or {}).get('content'))
                if not txt: continue
                txt = txt.strip()
                stat['claude:promptSource:%s' % d.get('promptSource')] += 1
                m = CMD.search(txt)
                if m:
                    slash[m.group(1).strip()] += 1; tss.append(ts); continue
                kind = 'human'
                mc = CHAN.match(txt)
                if mc:
                    txt = mc.group(2); stat['claude:via_' + mc.group(1)] += 1
                elif txt.startswith('<') or txt.startswith('Caveat:') or txt.startswith('[Request interrupted') or txt.startswith('This session is being continued'):
                    stat['claude:sys_user'] += 1; continue
                if d.get('entrypoint') not in (None, 'cli', 'claude-desktop', 'claude-vscode', 'local-agent') and kind == 'human':
                    kind = 'auto'
                if human('claude', ts, txt, kind):
                    rec['n_user'] += 1; tss.append(ts)
                    if first is None: first = ts
            else:
                msg = d.get('message') or {}
                mid = msg.get('id')
                tss.append(ts); claude_req(d, msg, ts, fp)
                for b in msg.get('content') or []:
                    if isinstance(b, dict) and b.get('type') == 'tool_use':
                        tools['claude'][b.get('name')] += 1
                if mid in seen_mid: continue
                seen_mid.add(mid)
                if side: stat['claude:side_turns'] += 1
                rec['n_asst'] += 1; aiday['claude'][dkey(ts)] += 1
                model = msg.get('model')
                if model and model != '<synthetic>': rec['models'][model] += 1
                us = msg.get('usage') or {}
                rec['tok'][0] += us.get('input_tokens') or 0; rec['tok'][1] += us.get('output_tokens') or 0
                rec['tok'][2] += us.get('cache_read_input_tokens') or 0; rec['tok'][3] += us.get('cache_creation_input_tokens') or 0
        f.close()
        if not tss: continue
        rec['start'] = min(tss); rec['end'] = max(tss); rec['active_min'] = active_minutes(tss)
        rec['models'] = dict(rec['models'])
        sessions.append(rec)
    # 子代理檔：只算 token 與回合
    for fp in sorted(set(subs)):
        if any(p in SKIP_IDS for p in fp.split(os.sep)): continue
        try: f = open(fp, 'r', errors='replace')
        except Exception: continue
        for line in f:
            if '"assistant"' not in line: continue
            try: d = json.loads(line)
            except Exception: continue
            if d.get('type') != 'assistant': continue
            ts = ts_of(d.get('timestamp'))
            if ts is None or not (Y0 <= ts < Y1): continue
            msg = d.get('message') or {}
            claude_req(d, msg, ts, fp)
            for b in msg.get('content') or []:
                if isinstance(b, dict) and b.get('type') == 'tool_use': tools['claude'][b.get('name')] += 1
            mid = msg.get('id')
            if mid in seen_mid: continue
            seen_mid.add(mid)
            us = msg.get('usage') or {}
            stat['claude:sub_turns'] += 1
            stat['claude:sub_tok_in'] += us.get('input_tokens') or 0; stat['claude:sub_tok_out'] += us.get('output_tokens') or 0
            stat['claude:sub_tok_cr'] += us.get('cache_read_input_tokens') or 0; stat['claude:sub_tok_cw'] += us.get('cache_creation_input_tokens') or 0
        f.close()
    claude_habits()
    # 已刪掉的舊對話：用輸入歷史補
    hp = os.path.join(HOME, '.claude', 'history.jsonl')
    if os.path.exists(hp):
        by = collections.defaultdict(list)
        for line in open(hp, errors='replace'):
            try: d = json.loads(line)
            except Exception: continue
            sid = d.get('sessionId') or 'x'
            if sid in known: continue
            ts = ts_of(d.get('timestamp')); txt = (d.get('display') or '').strip()
            if ts is None or not txt: continue
            if txt.startswith('/'):
                if Y0 <= ts < Y1: slash[txt.split()[0]] += 1
                continue
            if human('claude', ts, txt): by[sid].append((ts, d.get('project')))
        for sid, v in by.items():
            tss = [x[0] for x in v]
            sessions.append(dict(src='claude', host=HOST, id=sid[:8], n_user=len(v), n_asst=0, tok=[0, 0, 0, 0], title=None, cwd=v[0][1],
                                 entry='history', models={}, cost=0, la=0, lr=0, start=min(tss), end=max(tss), active_min=active_minutes(tss)))


# ---------------- Codex ----------------
TOOLJS = re.compile(r'tools\.(\w+)')

def scan_codex():
    root = os.path.join(HOME, '.codex')
    files = []
    for sub in ('sessions', 'archived_sessions'):
        for dp, dn, fn in os.walk(os.path.join(root, sub)):
            for n in fn:
                if n.endswith('.jsonl') or n.endswith('.jsonl.zst'): files.append(os.path.join(dp, n))
    zstd = shutil.which('zstd') or '/opt/homebrew/bin/zstd'
    seen = set(); seen_resp = set()
    for fp in files:
        base = os.path.basename(fp).replace('.zst', '')
        if base in seen or 'c:' + base in SKIP_IDS: continue
        seen.add(base); IDS.append('c:' + base)
        try:
            if fp.endswith('.zst'):
                p = subprocess.Popen([zstd, '-dc', fp], stdout=subprocess.PIPE)
                f = io.TextIOWrapper(p.stdout, errors='replace')
            else:
                f = open(fp, 'r', errors='replace')
        except Exception:
            stat['codex:unreadable'] += 1; continue
        rec = dict(src='codex', host=HOST, id=base[-17:-6], n_user=0, n_asst=0, tok=[0, 0, 0, 0], title=None, cwd=None, entry=None,
                   models=C(), cost=0, la=0, lr=0)
        tss = []; ev_users = []; ri_users = []; tot = None; model = None
        rq_new = []; rq_old = []   # per-request usage: token_usage_record (newer logs) or token_count.last_token_usage (older)
        for line in f:
            if '"encrypted_content"' in line[:300] or len(line) > 400000 and '"token_count"' not in line[:300]:
                if '"user' not in line[:400] and '"User' not in line[:600]: continue
            try: d = json.loads(line)
            except Exception: continue
            t = d.get('type'); p = d.get('payload')
            if not isinstance(p, dict): continue
            ts = ts_of(d.get('timestamp'))
            pt = p.get('type')
            if t == 'session_meta':
                rec['cwd'] = p.get('cwd'); rec['entry'] = p.get('originator') or p.get('source')
                if isinstance(rec['entry'], dict): rec['entry'] = 'subagent'
                if ts is None: ts = ts_of(p.get('timestamp'))
                continue
            if t == 'turn_context':
                model = p.get('model') or model
                if rec['cwd'] is None: rec['cwd'] = p.get('cwd')
                continue
            if ts is None: continue
            if t == 'token_usage_record':
                if Y0 <= ts < Y1: rq_new.append((p.get('response_id') or (base, d.get('ordinal')), ts, (p.get('usage') or {}).get('input_tokens') or 0))
                continue
            if t == 'event_msg':
                if pt == 'user_message':
                    ev_users.append((ts, p.get('message') or ''))
                elif pt == 'item_completed':
                    it = p.get('item') or {}
                    if it.get('type') == 'UserMessage':
                        ev_users.append((ts, '\n'.join(c.get('text') or '' for c in it.get('content') or [] if isinstance(c, dict))))
                elif pt == 'token_count':
                    info = p.get('info') or {}
                    if info.get('total_token_usage'): tot = info['total_token_usage']
                    lu = info.get('last_token_usage')
                    if lu and Y0 <= ts < Y1: rq_old.append(((base, (info.get('total_token_usage') or {}).get('total_tokens')), ts, lu.get('input_tokens') or 0))
                elif pt == 'thread_settings_applied':
                    model = (p.get('thread_settings') or {}).get('model') or model
                elif pt in ('agent_message', 'task_complete'):
                    tss.append(ts)
            elif t == 'response_item':
                if pt == 'message':
                    role = p.get('role')
                    if role == 'user':
                        txt = '\n'.join(c.get('text') or '' for c in p.get('content') or [] if isinstance(c, dict))
                        if txt and not txt.lstrip().startswith('<'): ri_users.append((ts, txt))
                    elif role == 'assistant':
                        rec['n_asst'] += 1; tss.append(ts)
                        if Y0 <= ts < Y1: aiday['codex'][dkey(ts)] += 1
                        if model: rec['models'][model] += 1
                elif pt in ('function_call', 'custom_tool_call', 'local_shell_call', 'web_search_call', 'tool_search_call'):
                    tss.append(ts)
                    name = p.get('name') or pt
                    if name == 'exec' and isinstance(p.get('input'), str):
                        for m in set(TOOLJS.findall(p['input'])): tools['codex'][m] += 1
                    else:
                        tools['codex'][name] += 1
        f.close()
        for key, ts, inp in rq_new or rq_old:
            if key in seen_resp: continue
            seen_resp.add(key); habit_add('codex', ts, inp > BIG_CTX['codex'])
        users = ev_users or ri_users
        auto = rec['entry'] not in (None, 'codex_cli_rs', 'codex-tui', 'Codex Desktop', 'codex_vscode', 'cli', 'vscode')
        for ts, txt in users:
            if txt.lstrip().startswith('The following is the Codex agent history'): continue
            if '## My request for Codex:' in txt: txt = txt.split('## My request for Codex:', 1)[1]
            if human('codex', ts, txt, 'auto' if auto else 'human'):
                rec['n_user'] += 1; tss.append(ts)
        tss = [x for x in tss if Y0 <= x < Y1]
        if not tss: continue
        if tot:
            cached = tot.get('cached_input_tokens') or 0
            rec['tok'] = [max(0, (tot.get('input_tokens') or 0) - cached), tot.get('output_tokens') or 0, cached, tot.get('cache_write_input_tokens') or 0]
        rec['start'] = min(tss); rec['end'] = max(tss); rec['active_min'] = active_minutes(tss)
        rec['models'] = dict(rec['models'])
        sessions.append(rec)


# ---------------- Hermes ----------------
HUMAN_SRC = ('discord', 'cli', 'telegram', 'desktop', 'local', 'photon', 'weixin')
SPEAKER = re.compile(r'(?:^|\n)\[[^\]\n:~]{1,24}\] ')
DPRE = re.compile(r'^\s*\[[^\]\n]{1,40}\]\s*')

def scan_hermes():
    dbs = [('default', os.path.join(HOME, '.hermes', 'state.db'))]
    for p in sorted(glob.glob(os.path.join(HOME, '.hermes', 'profiles', '*', 'state.db'))):
        dbs.append((os.path.basename(os.path.dirname(p)), p))
    for prof, path in dbs:
        if not os.path.exists(path): continue
        try:
            con = sqlite3.connect(dburi(path), uri=True, timeout=30)
            con.execute('select 1 from sessions limit 1').fetchall()
        except Exception as e:
            stat['hermes:db_fail:' + prof] += 1; continue
        cols = [r[1] for r in con.execute('pragma table_info(sessions)')]
        def col(c, d='NULL'): return c if c in cols else d
        mcols = [r[1] for r in con.execute('pragma table_info(messages)')]
        def mcol(c): return c if c in mcols else 'NULL'
        q = 'select id, source, user_id, model, started_at, coalesce(%s, ended_at, started_at), message_count, tool_call_count, input_tokens, output_tokens, %s, %s, %s, %s, %s from sessions where started_at>=? and started_at<?' % (
            col('last_activity_at'), col('cache_read_tokens', '0'), col('cache_write_tokens', '0'), col('title'), col('chat_type'), col('estimated_cost_usd', '0'))
        rows = con.execute(q, (Y0, Y1)).fetchall()
        # 26 的帳號：discord 上最常出現的 user_id
        uc = C(r[2] for r in rows if r[1] == 'discord' and r[2])
        me = uc.most_common(1)[0][0] if uc else None
        for (sid, source, uid, model, st, en, mc, tc, ti, to, tcr, tcw, title, ctype, cost) in rows:
            if 'h:' + str(sid) in SKIP_IDS: stat['hermes:dup_skipped'] += 1; continue
            IDS.append('h:' + str(sid))
            is_h = source in HUMAN_SRC and (source != 'discord' or uid == me) and (mc or 0) > 0
            rec = dict(src='hermes', host=HOST, prof=prof, id=str(sid)[:8], n_user=0, n_asst=0, tok=[ti or 0, to or 0, tcr or 0, tcw or 0],
                       title=title, cwd=None, entry=source, models={model: 1} if model else {}, cost=cost or 0, la=0, lr=0,
                       start=st, end=en or st, active_min=0, msgs=mc or 0, toolcalls=tc or 0, human=bool(is_h))
            if is_h:
                tss = []
                for role, ts, tname, content, dk in con.execute(
                        "select role, timestamp, %s, case when role='user' then content end, %s from messages where session_id=? order by timestamp" % (mcol('tool_name'), mcol('display_kind')), (sid,)):
                    if ts is None or not (Y0 <= ts < Y1): continue
                    tss.append(ts)
                    if role == 'user':
                        txt = content or ''
                        if isinstance(txt, bytes): txt = txt.decode('utf-8', 'replace')
                        txt = txt.strip()
                        if dk in ('hidden', 'internal_notification', 'process_complete'):
                            stat['hermes:sys_user'] += 1; continue
                        ms = list(SPEAKER.finditer(txt))
                        if ms: txt = txt[ms[-1].end():]
                        elif txt.startswith('[') or txt.startswith("You've reached") or txt.startswith('Reply ') or txt.startswith('Gateway message'):
                            stat['hermes:sys_user'] += 1; continue
                        txt = txt.strip()
                        if txt.startswith(('[ASYNC', '[IMPORTANT', '[Background', '[System', '[INTERNAL', '[CONTEXT', '[SESSION', '<', '{"')):
                            stat['hermes:sys_user'] += 1; continue
                        if human('hermes', ts, txt): rec['n_user'] += 1
                    elif role == 'assistant':
                        rec['n_asst'] += 1; aiday['hermes'][dkey(ts)] += 1
                    elif role == 'tool' and tname:
                        tools['hermes'][tname] += 1
                rec['active_min'] = active_minutes(tss)
                if tss: rec['start'] = min(tss); rec['end'] = max(tss)
            sessions.append(rec)
        con.close()



# ---------------- OpenClaw ----------------
OC_META = re.compile(r'(?m)^[^\n]{0,60}\(untrusted[^\n]*\):\n```json\n.*?\n```\s*', re.S)
OC_MEM = re.compile(r'<relevant-memories>.*?</relevant-memories>\s*', re.S)
OC_SYS = re.compile(r'^(?:System: [^\n]*\n+)+')
OC_TS = re.compile(r'^\[[A-Z][a-z]{2} \d{4}-\d\d-\d\d [^\]]*\]\s*')
OC_SENDER = re.compile(r'"sender_id":\s*"?(\w+)"?')
OC_HUMAN_KEY = re.compile(r':(discord|telegram|slack|whatsapp|signal|imessage|line|webchat|tui|direct):|:main$')

def oc_clean(txt):
    head = txt[:4000]
    meta = 'untrusted metadata' in head
    m = OC_SENDER.search(head)
    txt = txt.split('\n\nUntrusted context (metadata', 1)[0]
    txt = OC_MEM.sub('', txt); txt = OC_META.sub('', txt); txt = OC_SYS.sub('', txt.lstrip()); txt = OC_TS.sub('', txt.lstrip())
    return txt.strip(), meta, (m.group(1) if m else None)

def scan_openclaw():
    root = None
    for d in ('.openclaw', '.clawdbot', '.moltbot'):
        if os.path.isdir(os.path.join(HOME, d, 'agents')): root = os.path.join(HOME, d); break
    if not root: return
    keys = {}
    for idx in glob.glob(os.path.join(root, 'agents', '*', 'sessions', 'sessions.json')):
        try:
            for k, v in json.load(open(idx, errors='replace')).items():
                if isinstance(v, dict) and v.get('sessionId'): keys[v['sessionId']] = k
        except Exception: pass
    best = {}
    for fp in glob.glob(os.path.join(root, 'agents', '*', 'sessions', '*')):
        b = os.path.basename(fp)
        if '.jsonl' not in b or 'trajectory' in b or b.endswith('.json') or '.codex-app-server' in b: continue
        sid = b.split('.')[0]
        try: sz = os.path.getsize(fp)
        except Exception: continue
        if sid not in best or sz > best[sid][0]: best[sid] = (sz, fp)
    pend = []   # (rec, [(ts, txt, meta, sender)])
    done = set()
    for sid, (sz, fp) in best.items():
        if 'o:' + sid in SKIP_IDS: continue
        IDS.append('o:' + sid); done.add(sid)
        agent = fp.split(os.sep)[-3]
        key = keys.get(sid, '')
        rec = dict(src='openclaw', host=HOST, prof=agent, id=sid[:8], n_user=0, n_asst=0, tok=[0, 0, 0, 0], title=None, cwd=None,
                   entry=(key.split(':')[2] if key.count(':') >= 2 else 'unknown'), models=C(), cost=0, la=0, lr=0, keyok=bool(OC_HUMAN_KEY.search(key)))
        tss = []; us = []
        try: f = open(fp, 'r', errors='replace')
        except Exception: continue
        for line in f:
            if '"message"' not in line[:200]: continue
            try: d = json.loads(line)
            except Exception: continue
            if d.get('type') != 'message': continue
            ts = ts_of(d.get('timestamp')); msg = d.get('message') or {}
            if ts is None or not (Y0 <= ts < Y1): continue
            role = msg.get('role')
            if role == 'user':
                c = msg.get('content')
                txt = c if isinstance(c, str) else '\n'.join(x.get('text') or '' for x in c or [] if isinstance(x, dict) and x.get('type') == 'text')
                us.append((ts,) + oc_clean(txt))
            elif role == 'assistant':
                tss.append(ts); rec['n_asst'] += 1; aiday['openclaw'][dkey(ts)] += 1
                if msg.get('model'): rec['models'][msg['model']] += 1
                u = msg.get('usage') or {}
                rec['tok'][0] += u.get('input') or 0; rec['tok'][1] += u.get('output') or 0; rec['tok'][2] += u.get('cacheRead') or 0; rec['tok'][3] += u.get('cacheWrite') or 0
                for x in msg.get('content') or []:
                    if isinstance(x, dict) and x.get('type') in ('toolCall', 'tool_use'): tools['openclaw'][x.get('name')] += 1
        f.close()
        pend.append((rec, us, tss))
    lcm = os.path.join(root, 'lcm.db')
    if os.path.exists(lcm):
        try:
            con = sqlite3.connect(dburi(lcm), uri=True, timeout=30)
            convs = con.execute('select conversation_id, session_id, session_key, created_at from conversations').fetchall()
            for cid, sid, key, cat in convs:
                if sid in done or 'o:' + str(sid) in SKIP_IDS: continue
                IDS.append('o:' + str(sid)); done.add(sid); key = key or ''
                rec = dict(src='openclaw', host=HOST, prof=(key.split(':')[1] if key.count(':') >= 1 else '?'), id=str(sid)[:8], n_user=0, n_asst=0, tok=[0, 0, 0, 0],
                           title=None, cwd=None, entry=(key.split(':')[2] if key.count(':') >= 2 else 'unknown'), models=C(), cost=0, la=0, lr=0, keyok=bool(OC_HUMAN_KEY.search(key)))
                tss = []; us = []
                for role, content, at in con.execute('select role, content, created_at from messages where conversation_id=? order by seq', (cid,)):
                    ts = ts_of((at or '').replace(' ', 'T') + '+00:00')
                    if ts is None or not (Y0 <= ts < Y1): continue
                    if role == 'user': us.append((ts,) + oc_clean(content or ''))
                    elif role == 'assistant': tss.append(ts); rec['n_asst'] += 1; aiday['openclaw'][dkey(ts)] += 1
                    elif role == 'tool': tools['openclaw']['(tool)'] += 1
                pend.append((rec, us, tss))
            con.close()
        except Exception:
            stat['openclaw:lcm_fail'] += 1
    owner = C(s for _, us, _ in pend for (_, _, meta, s) in us if meta and s).most_common(1)
    owner = owner[0][0] if owner else None
    for rec, us, tss in pend:
        for ts, txt, meta, sender in us:
            if not txt or txt.startswith(('<', '[', 'System:', 'Read HEARTBEAT', 'HEARTBEAT', 'A new session was started', 'Pre-compaction', '{"')):
                stat['openclaw:sys_user'] += 1; continue
            if meta:
                if sender != owner: stat['openclaw:other_sender'] += 1; continue
            elif not rec['keyok']:
                stat['openclaw:auto_user'] += 1; continue
            if human('openclaw', ts, txt): rec['n_user'] += 1; tss.append(ts)
        tss = [x for x in tss if Y0 <= x < Y1]
        if not tss: continue
        del rec['keyok']
        rec['start'] = min(tss); rec['end'] = max(tss); rec['active_min'] = active_minutes(tss); rec['models'] = dict(rec['models'])
        sessions.append(rec)
    stat['openclaw:trajectory_runs'] += len(glob.glob(os.path.join(root, 'agents', '*', 'sessions', '*.trajectory-path.json')))


# ---------------- Cursor ----------------
UQ = re.compile(r'<user_query>\s*(.*?)\s*</user_query>', re.S)
TSTAG = re.compile(r'<timestamp>\s*\w+, (\w+ \d+, \d{4}, \d+:\d+ [AP]M) \(UTC([+-]\d+)\)')

def scan_cursor():
    cands = [os.path.join(HOME, 'Library', 'Application Support', 'Cursor', 'User', 'globalStorage', 'state.vscdb'),
             os.path.join(HOME, '.config', 'Cursor', 'User', 'globalStorage', 'state.vscdb'),
             os.path.join(os.environ.get('APPDATA', ''), 'Cursor', 'User', 'globalStorage', 'state.vscdb')]
    comp = {}
    for path in cands:
        if not os.path.exists(path): continue
        try:
            con = sqlite3.connect(dburi(path), uri=True, timeout=30)
            subs = set()
            for k, v in con.execute("select key, value from cursorDiskKV where key like 'composerData:%'"):
                try: d = json.loads(v)
                except Exception: continue
                cid = k.split(':', 1)[1]
                if 'u:' + cid in SKIP_IDS: continue
                for x in (d.get('subagentComposerIds') or []) + (d.get('subComposerIds') or []): subs.add(x)
                comp[cid] = dict(src='cursor', host=HOST, id=cid[:8], n_user=0, n_asst=0, tok=[0, 0, 0, 0], title=d.get('name'), cwd=None, entry=d.get('unifiedMode') or 'chat',
                                 models=C(), cost=0, la=d.get('totalLinesAdded') or 0, lr=d.get('totalLinesRemoved') or 0, _c=ts_of(d.get('createdAt')), _tss=[], _us=[],
                                 _m=(d.get('modelConfig') or {}).get('modelName'), _sub=bool(d.get('isBestOfNSubcomposer')))
            q = ("select key, json_extract(value,'$.type'), json_extract(value,'$.text'), json_extract(value,'$.createdAt'), json_extract(value,'$.tokenCount.inputTokens'),"
                 " json_extract(value,'$.tokenCount.outputTokens'), json_extract(value,'$.toolFormerData.name') from cursorDiskKV where key like 'bubbleId:%'")
            for k, t, text, cat, ti, to, tool in con.execute(q):
                cid = k.split(':')[1]; rec = comp.get(cid)
                if rec is None: continue
                ts = ts_of(cat) or rec['_c']
                if ts is None or not (Y0 <= ts < Y1): continue
                rec['_tss'].append(ts)
                if t == 1:
                    if text: rec['_us'].append((ts, text))
                else:
                    rec['n_asst'] += 1; aiday['cursor'][dkey(ts)] += 1
                    rec['tok'][0] += ti or 0; rec['tok'][1] += to or 0
                    if tool: tools['cursor'][tool] += 1
            con.close()
            for cid, rec in comp.items():
                if cid in subs: rec['_sub'] = True
        except Exception:
            import traceback; sys.stderr.write(traceback.format_exc()); stat['cursor:db_fail'] += 1
    # 新版 agent 的文字紀錄
    for fp in glob.glob(os.path.join(HOME, '.cursor', 'projects', '*', 'agent-transcripts', '*', '*.jsonl')):
        cid = os.path.basename(fp)[:-6]
        if cid in comp and comp[cid]['_tss'] or 'u:' + cid in SKIP_IDS: continue
        rec = comp.get(cid) or dict(src='cursor', host=HOST, id=cid[:8], n_user=0, n_asst=0, tok=[0, 0, 0, 0], title=None, cwd=None, entry='agent-cli', models=C(), cost=0, la=0, lr=0,
                                    _c=None, _tss=[], _us=[], _m=None, _sub='subagents' in fp)
        comp[cid] = rec
        last = os.path.getmtime(fp)
        try:
            for line in open(fp, errors='replace'):
                d = json.loads(line); c = (d.get('message') or {}).get('content') or []
                txt = '\n'.join(x.get('text') or '' for x in c if isinstance(x, dict) and x.get('type') == 'text')
                if d.get('role') == 'user':
                    m = TSTAG.search(txt)
                    if m:
                        try: last = datetime.strptime(m.group(1), '%b %d, %Y, %I:%M %p').replace(tzinfo=timezone(timedelta(hours=int(m.group(2))))).timestamp()
                        except Exception: pass
                    q = UQ.search(txt)
                    if Y0 <= last < Y1:
                        rec['_tss'].append(last)
                        if q: rec['_us'].append((last, q.group(1)))
                elif Y0 <= last < Y1:
                    rec['n_asst'] += 1; rec['_tss'].append(last); aiday['cursor'][dkey(last)] += 1
                    for x in c:
                        if isinstance(x, dict) and x.get('type') == 'tool_use': tools['cursor'][x.get('name')] += 1
        except Exception: pass
    for cid, rec in comp.items():
        tss = rec.pop('_tss'); us = rec.pop('_us'); sub = rec.pop('_sub'); m = rec.pop('_m'); rec.pop('_c')
        if not tss: continue
        IDS.append('u:' + cid)
        for ts, txt in us:
            if human('cursor', ts, txt, 'auto' if sub else 'human'): rec['n_user'] += 1
        if sub: rec['n_user'] = 0
        if m: rec['models'][m] += rec['n_asst'] or 1
        rec['models'] = dict(rec['models']); rec['start'] = min(tss); rec['end'] = max(tss); rec['active_min'] = active_minutes(tss)
        sessions.append(rec)


# ---------------- opencode ----------------
def scan_opencode():
    path = os.path.join(HOME, '.local', 'share', 'opencode', 'opencode.db')
    if not os.path.exists(path): return
    con = sqlite3.connect(dburi(path), uri=True, timeout=30)
    cols = [r[1] for r in con.execute('pragma table_info(session_v2)')]
    if not cols: return
    def col(c): return c if c in cols else 'NULL'
    q = 'select id, %s, %s, %s, %s, %s, %s, %s, %s, %s from session_v2' % tuple(col(c) for c in ('title', 'directory', 'parent_id', 'tokens_input', 'tokens_output', 'tokens_cache_read', 'tokens_cache_write', 'model', 'time_created'))
    for sid, title, cwd, parent, ti, to, tcr, tcw, model, tc in con.execute(q).fetchall():
        if 'p:' + sid in SKIP_IDS: continue
        rec = dict(src='opencode', host=HOST, id=sid[-8:], n_user=0, n_asst=0, tok=[ti or 0, to or 0, tcr or 0, tcw or 0], title=title, cwd=cwd, entry='sub' if parent else 'tui',
                   models=C(), cost=0, la=0, lr=0)
        tss = []
        for typ, tcr8, data in con.execute('select type, time_created, data from session_message where session_id=? order by seq', (sid,)):
            ts = ts_of(tcr8)
            if ts is None or not (Y0 <= ts < Y1): continue
            try: d = json.loads(data)
            except Exception: continue
            if typ == 'user':
                tss.append(ts)
                if human('opencode', ts, d.get('text') or '', 'auto' if parent else 'human') and not parent: rec['n_user'] += 1
            elif typ == 'assistant':
                tss.append(ts); rec['n_asst'] += 1; aiday['opencode'][dkey(ts)] += 1
                mid = (d.get('model') or {}).get('id')
                if mid: rec['models'][mid] += 1
                for x in d.get('content') or []:
                    if isinstance(x, dict) and x.get('type') in ('tool', 'tool-call', 'tool_use'): tools['opencode'][x.get('tool') or x.get('name') or 'tool'] += 1
        if not tss: continue
        IDS.append('p:' + sid)
        rec['models'] = dict(rec['models']); rec['start'] = min(tss); rec['end'] = max(tss); rec['active_min'] = active_minutes(tss)
        sessions.append(rec)
    con.close()


# ---------------- Antigravity ----------------
# Newer versions keep a readable transcript per conversation in brain/<id>/.system_generated/logs/.
# Conversations without one (older format) are only counted and listed in the footer.
AGY_REQ = re.compile(r'<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>', re.S)

def num(x):
    try: return int(x or 0)
    except Exception: return 0

def scan_antigravity():
    readable = set()
    for root in sorted(glob.glob(os.path.join(HOME, '.gemini', 'antigravity*'))):
        typed = set()   # conversations with prompts typed in the interactive app; the rest were run headless (scripts, -p)
        hp = os.path.join(root, 'history.jsonl')
        if os.path.exists(hp):
            for line in open(hp, errors='replace'):
                try: d = json.loads(line)
                except Exception: continue
                if not isinstance(d, dict): continue
                if d.get('conversationId'): typed.add(d['conversationId'])
                ts = ts_of(d.get('timestamp'))
                if d.get('type') == 'slash_command' and ts is not None and Y0 <= ts < Y1:
                    slash[(d.get('display') or '').split(' ')[0]] += 1
        for cdir in sorted(glob.glob(os.path.join(root, 'brain', '*'))):
            logs = os.path.join(cdir, '.system_generated', 'logs')
            fp = os.path.join(logs, 'transcript_full.jsonl')
            if not os.path.exists(fp): fp = os.path.join(logs, 'transcript.jsonl')
            if not os.path.exists(fp): continue
            cid = os.path.basename(cdir); readable.add(cid)
            if 'g:' + cid in SKIP_IDS: stat['antigravity:dup_skipped'] += 1; continue
            rec = dict(src='antigravity', host=HOST, id=cid[:8], n_user=0, n_asst=0, tok=[0, 0, 0, 0], title=None, cwd=None,
                       entry='app' if cid in typed else 'headless', models=C(), cost=0, la=0, lr=0)
            tss = []; us = []; reqs = []; seen = set(); model = None
            try: f = open(fp, 'r', errors='replace')
            except Exception: continue
            for line in f:
                try: d = json.loads(line)
                except Exception: continue
                if not isinstance(d, dict): continue
                ts = ts_of(d.get('created_at'))
                if ts is None or not (Y0 <= ts < Y1): continue
                key = d.get('step_index')
                if key is not None:
                    if key in seen: continue
                    seen.add(key)
                t = d.get('type'); model = d.get('model') or model
                if t == 'USER_INPUT' and d.get('source') == 'USER_EXPLICIT':
                    txt = d.get('content') or ''
                    m = AGY_REQ.search(txt)
                    us.append((ts, m.group(1) if m else txt)); tss.append(ts)
                elif d.get('source') == 'MODEL' or 'input_tokens' in d:
                    tss.append(ts)
                    if t == 'PLANNER_RESPONSE':
                        rec['n_asst'] += 1; aiday['antigravity'][dkey(ts)] += 1
                        if model: rec['models'][model] += 1
                        for x in d.get('tool_calls') or []:
                            if isinstance(x, dict) and x.get('name'): tools['antigravity'][x['name']] += 1
                if 'input_tokens' in d:   # one model request
                    inp = num(d.get('input_tokens')); read = num(d.get('cache_read_tokens'))
                    rec['tok'][0] += inp; rec['tok'][1] += num(d.get('output_tokens')); rec['tok'][2] += read
                    reqs.append((ts, inp + read, read))
            f.close()
            if not tss: continue
            IDS.append('g:' + cid)
            for ts, txt in us:
                if human('antigravity', ts, txt, 'human' if cid in typed else 'auto'): rec['n_user'] += 1
            reqs.sort(); prev = None
            for ts, ctx, read in reqs:
                rebuild = prev is not None and ts - prev > IDLE_GAP and ctx >= REBUILD_MIN_CTX and read < ctx * REBUILD_READ
                habit_add('antigravity', ts, ctx > BIG_CTX['antigravity'], rebuild)
                prev = ts
            rec['models'] = dict(rec['models']); rec['start'] = min(tss); rec['end'] = max(tss); rec['active_min'] = active_minutes(tss)
            sessions.append(rec)
    fs = glob.glob(os.path.join(HOME, '.gemini', 'antigravity*', 'conversations', '*.db'))
    stat['antigravity:conversations'] += sum(1 for f in fs if os.path.basename(f)[:-3] not in readable and Y0 <= os.path.getmtime(f) < Y1)


for name, fn in (('claude', scan_claude), ('codex', scan_codex), ('hermes', scan_hermes), ('openclaw', scan_openclaw), ('cursor', scan_cursor), ('opencode', scan_opencode), ('antigravity', scan_antigravity)):
    if ARGS.only and name not in ARGS.only.split(','): continue
    try:
        fn()
    except Exception as e:
        import traceback
        stat['ERR:' + name] += 1; sys.stderr.write(traceback.format_exc())

out = dict(host=HOST, year=ARGS.year, tz=_off, version=1, sessions=sessions, day={k: dict(v) for k, v in day.items()}, hour={k: dict(v) for k, v in hour.items()},
           aiday={k: dict(v) for k, v in aiday.items()}, ngram=ngram.most_common(6000), words=words.most_common(800), wgram=wgram.most_common(1500),
           shorts=shorts.most_common(300), prefix=prefix.most_common(200), slash=slash.most_common(100),
           tools={k: v.most_common(60) for k, v in tools.items()}, stat=dict(stat), habits=habits, ids=IDS, earliest=earliest, longest=longest)
json.dump(out, sys.stdout, ensure_ascii=False)
