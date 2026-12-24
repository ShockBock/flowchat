"""Finds mistakes in a dialogue. No GUI imports."""
from . import script


def _reach(start, after):
    seen, todo = set(), list(start)
    while todo:
        nid = todo.pop()
        if nid not in seen:
            seen.add(nid)
            todo += after.get(nid, ())
    return seen


def problems(d):
    """[(node id, response index or None, text)] in reading order."""
    after = {n['id']: [c['target'] for c in n['choices'] if c['target'] and not c['end']] for n in d['nodes']}
    before = {}
    for nid, targets in after.items():
        for t in targets:
            before.setdefault(t, []).append(nid)
    reachable = _reach([d['start']], after)

    # A character is dumb or not for the whole dialogue, and sees only their own responses.
    def route(dumb):
        return _reach([d['start']], {n['id']: [c['target'] for c in n['choices'] if c['target'] and not c['end']
                                               and c['dumb'] == dumb] for n in d['nodes']})
    start_dumb = any(c['dumb'] for n in d['nodes'] if n['id'] == d['start'] for c in n['choices'])
    normal_route, dumb_route = route(False), route(True) if start_dumb else set()
    ends = {n['id'] for n in d['nodes'] if not n['choices'] or any(c['end'] for c in n['choices'])}
    unlinked = {n['id'] for n in d['nodes'] if any(not c['end'] and not c['target'] for c in n['choices'])}
    # Branches still being written are reported once, as unlinked, not as endless too.
    finishes = _reach(ends | unlinked, before)

    out = []
    if not d['nodes']:
        return [(None, None, 'No nodes')]
    if not ends:
        out.append((None, None, 'Nothing ends this dialogue'))
    for n in script.reading_order(d):
        nid, choices = n['id'], n['choices']
        if nid not in reachable:
            out.append((nid, None, 'Cannot be reached from START'))
        elif nid not in normal_route | dumb_route:
            out.append((nid, None, 'Only reached by mixing DUMB and normal responses'))
        if choices and nid in normal_route and all(c['dumb'] for c in choices):
            out.append((nid, None, 'Only DUMB responses, on a normal route'))
        if choices and nid in dumb_route and not any(c['dumb'] for c in choices):
            out.append((nid, None, 'No DUMB response, on a dumb route'))
        if nid not in finishes:
            out.append((nid, None, 'No route to an ending'))
        if not n['npc'].strip():
            out.append((nid, None, 'NPC line is empty'))
        if not choices:
            out.append((nid, None, 'No responses, so the dialogue stops here'))
        elif all(c['condition'].strip() for c in choices):
            out.append((nid, None, 'Every response has a condition'))
        for i, c in enumerate(choices):
            if not c['end'] and not c['target']:
                out.append((nid, i, 'Response %d is not linked' % (i + 1)))
            if not c['text'].strip():
                out.append((nid, i, 'Response %d is empty' % (i + 1)))
    return out
