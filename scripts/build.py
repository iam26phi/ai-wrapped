# -*- coding: utf-8 -*-
"""Turn stats.json (+ optional story.json) into a single self-contained HTML page.

The page is the shared skeleton (templates/base.html: sections, text table, page logic)
dressed in one theme (templates/themes/<name>/: colors, fonts, shapes, animation).
See templates/THEMES.md.
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, '..', 'templates')
BASE = os.path.join(TEMPLATES, 'base.html')
THEMES = os.path.join(TEMPLATES, 'themes')
DEFAULT_THEME = 'classic'


class ThemeError(ValueError):
    pass


def themes():
    """Names of the installed themes (folders under templates/themes/ that have a theme.css)."""
    if not os.path.isdir(THEMES): return []
    return sorted(n for n in os.listdir(THEMES) if os.path.isfile(os.path.join(THEMES, n, 'theme.css')))


def check_theme(name):
    avail = themes()
    if name not in avail:
        raise ThemeError('Unknown theme "%s". Available themes: %s' % (name, ', '.join(avail) or '(none)'))
    return name


def _read(path, default=None):
    if not os.path.exists(path): return default
    return open(path, encoding='utf-8').read()


def _sections(text):
    """sections.html -> {section id: (classes, decoration html)}."""
    out = {}
    parts = re.split(r'<!--\s*@section\s+([\w-]+)([^>]*?)-->', text or '')
    for i in range(1, len(parts), 3):
        out[parts[i]] = (parts[i + 1].strip(), parts[i + 2].strip('\n'))
    return out


def load_theme(name):
    check_theme(name)
    d = os.path.join(THEMES, name)
    try:
        cfg = json.loads(_read(os.path.join(d, 'theme.json'), '{}'))
    except ValueError as e:
        raise ThemeError('Theme "%s": theme.json is not valid JSON (%s)' % (name, e))
    js = _read(os.path.join(d, 'theme.js'))
    return dict(name=name, css=_read(os.path.join(d, 'theme.css')).strip('\n'), cfg=cfg,
                sections=_sections(_read(os.path.join(d, 'sections.html'), '')),
                js='<script>\n%s\n</script>' % js.strip('\n') if js else '')


def _dress(html, theme):
    ids = set(re.findall(r'<section id="([\w-]+)">', html))
    unknown = sorted(set(theme['sections']) - ids)
    if unknown:
        raise ThemeError('Theme "%s": sections.html names sections the page does not have: %s (valid: %s)'
                         % (theme['name'], ', '.join(unknown), ', '.join(sorted(ids))))

    def sec(m):
        cls, decor = theme['sections'].get(m.group(1), ('', ''))
        return '<section id="%s"%s>\n%s' % (m.group(1), ' class="%s"' % cls if cls else '', decor + '\n' if decor else '')
    return re.sub(r'<section id="([\w-]+)">\n', sec, html)


def build(stats, story=None, theme=DEFAULT_THEME):
    story = story or {}
    show = dict(topics=True, habits=True, marathon=False, first=False)
    show.update(story.get('show') or {})
    D = {k: stats[k] for k in ('year', 'tz', 'srcs', 'src', 'prompts', 'chars', 'sessions', 'autos', 'allSessions', 'month', 'monTot', 'days',
                               'activeDays', 'busiest', 'streak', 'hour', 'night', 'weekday', 'models', 'nModels', 'tok', 'tokOut',
                               'toolCalls', 'shell', 'say', 'slash', 'notes')}
    D['nHosts'] = len(stats.get('hosts') or [1])
    D['name'] = story.get('name') or ''
    D['lang'] = story.get('lang') or 'en'
    D['phrases'] = story.get('phrases') or stats.get('phrases') or []
    D['topics'] = (story.get('topics') or stats.get('topics') or []) if show['topics'] else []
    first = stats.get('first') or {}
    D['firstSrc'] = first.get('src')
    D['habits'] = (stats.get('habits') or None) if show['habits'] else None
    D['marathon'] = stats.get('marathon') if show['marathon'] else None       # session titles: opt-in
    D['first'] = first if show['first'] else None                             # a verbatim quote: opt-in
    for k_story, k_data in (('title', 'title'), ('sourceNames', 'srcNames'), ('text', 'text'), ('storyLines', 'storyLines'),
                            ('autoRows', 'autoRows'), ('notes', 'extraNotes')):
        if story.get(k_story): D[k_data] = story[k_story]
    th = load_theme(theme)
    js = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    fill = {'__DATA__': js(D), '__THEME__': js(th['cfg']), '__THEME_CSS__': th['css'], '__THEME_JS__': th['js']}
    html = _dress(_read(BASE), th)
    # one pass, so text inside the data or the theme is never mistaken for a placeholder
    return re.sub('|'.join(fill), lambda m: fill[m.group(0)], html)


if __name__ == '__main__':
    import sys
    args = [a for a in sys.argv[1:] if not a.startswith('--theme=')]
    th = next((a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--theme=')), DEFAULT_THEME)
    stats = json.load(open(args[0], encoding='utf-8'))
    story = json.load(open(args[1], encoding='utf-8')) if len(args) > 1 else None
    try:
        sys.stdout.write(build(stats, story, th))
    except ThemeError as e:
        sys.exit(str(e))
