# -*- coding: utf-8 -*-
"""Turn stats.json (+ optional story.json) into a single self-contained HTML page."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, '..', 'templates', 'wrapped.html')


def build(stats, story=None, template=TEMPLATE):
    story = story or {}
    show = dict(topics=True, marathon=False, first=False)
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
    D['marathon'] = stats.get('marathon') if show['marathon'] else None       # session titles: opt-in
    D['first'] = first if show['first'] else None                             # a verbatim quote: opt-in
    for k_story, k_data in (('title', 'title'), ('sourceNames', 'srcNames'), ('text', 'text'), ('storyLines', 'storyLines'),
                            ('autoRows', 'autoRows'), ('notes', 'extraNotes')):
        if story.get(k_story): D[k_data] = story[k_story]
    data = json.dumps(D, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return open(template, encoding='utf-8').read().replace('__DATA__', data)


if __name__ == '__main__':
    import sys
    stats = json.load(open(sys.argv[1], encoding='utf-8'))
    story = json.load(open(sys.argv[2], encoding='utf-8')) if len(sys.argv) > 2 else None
    sys.stdout.write(build(stats, story))
