"""The plain-text dialogue script format. No GUI imports, so other tools can reuse it.

loads() returns, and dumps() takes:
    {title, npc_name, start,
     nodes: [{id, pos: [x, y], npc,
              choices: [{text, condition, dumb: bool, end: bool, target: node id or ''}]}],
     groups: [{id, title, color: '#rrggbb' or '', collapsed: bool, nodes: [node ids]}]}

Group ids are only for the editor; they are not saved.
"""
import json
import re
from collections import deque

HEADER = r'''# DIALOGUE SCRIPT v1
#
# Format notes (for humans, agents and parsers):
#   - Lines starting with '#' are comments. Blank lines are ignored.
#   - Indentation is cosmetic only. Every other line is `key: value`.
#   - All text values are JSON string literals: double-quoted, with JSON
#     escapes (\" \\ \n \t \uXXXX). Decode them with any JSON parser.
#   - `start:` names the node the conversation opens with.
#   - `node <id>:` opens a node block and `endnode` closes it.
#   - Inside a node block:
#       pos:        editor layout only (x, y); safe to ignore
#       npc:        the line the NPC speaks when this node is reached
#       choice:     a player response, in display order. The lines that
#                   follow it, up to the next choice/endnode, belong to it:
#         condition:  optional; free-text requirement for showing the choice
#         goto:       <node id>  -> jump to that node
#                     END        -> choosing this ends the dialogue
#                     NONE       -> not connected yet (unfinished branch)
#   - A node with no choices also ends the dialogue after the NPC speaks.
'''

# Only added to files that use them.
DUMB_NOTES = '''#   - `dumb: yes` under a choice: only characters with low intelligence get it.
#     They get no other choices. Everyone else gets only the choices without it.
'''
GROUP_NOTES = '''#   - `group:` ... `endgroup` blocks are editor layout only; safe to ignore.
'''


def quote(s):
    return json.dumps(s, ensure_ascii=False)


def unquote(s):
    if s.startswith('"'):
        try:
            return json.loads(s, strict=False)
        except ValueError:
            pass
    return s


def id_number(nid):
    tail = nid.rsplit('_', 1)[-1]
    return int(tail) if tail.isdecimal() else 0


def natural(nid):
    """Sort key that puts node_2 before node_10."""
    return [(int(part), '') if part.isdecimal() else (-1, part) for part in re.split(r'(\d+)', nid)]


def reading_order(d):
    """Nodes breadth-first from the start node, then any that nothing leads to."""
    by_id = {n['id']: n for n in d['nodes']}
    out = {}
    for root in [d['start']] + sorted(by_id, key=natural):
        queue = deque([root])
        while queue:
            nid = queue.popleft()
            if nid in out or nid not in by_id:
                continue
            out[nid] = by_id[nid]
            queue.extend(c['target'] for c in by_id[nid]['choices'] if not c['end'])
    return list(out.values())


def dumps(d):
    dumb = any(c['dumb'] for n in d['nodes'] for c in n['choices'])
    out = [HEADER + (DUMB_NOTES if dumb else '') + (GROUP_NOTES if d['groups'] else ''), 'dialogue: ' + quote(d['title']), 'npc_name: ' + quote(d['npc_name']),
           'start: ' + (d['start'] or 'NONE'), '']
    for n in reading_order(d):
        out += ['node %s:' % n['id'], '    pos: %d, %d' % tuple(round(v) for v in n['pos']),
                '    npc: ' + quote(n['npc'])]
        for c in n['choices']:
            out.append('    choice: ' + quote(c['text']))
            if c['condition'].strip():
                out.append('        condition: ' + quote(c['condition'].strip()))
            if c['dumb']:
                out.append('        dumb: yes')
            out.append('        goto: ' + ('END' if c['end'] else c['target'] or 'NONE'))
        out += ['endnode', '']
    for g in d['groups']:
        out += ['group:', '    title: ' + quote(g['title'])]
        if g['color']:
            out.append('    color: ' + g['color'])
        if g['collapsed']:
            out.append('    collapsed: yes')
        out += ['    member: ' + nid for nid in g['nodes']]
        out += ['endgroup', '']
    return '\n'.join(out)


def loads(text):
    """Returns (dialogue, warnings). Raises ValueError if this isn't a dialogue script."""
    d = {'title': '', 'npc_name': '', 'start': '', 'nodes': [], 'groups': []}
    warnings, seen = [], set()
    node = choice = group = None
    understood = False
    for num, line in enumerate(text.replace('\r\n', '\n').split('\n'), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line in ('endnode', 'endgroup'):
            node = choice = group = None
            continue
        if line == 'group:':
            node = choice = None
            group = {'id': len(d['groups']) + 1, 'title': '', 'color': '', 'collapsed': False, 'nodes': []}
            d['groups'].append(group)
            continue
        if line.startswith('node ') and line.endswith(':'):
            nid = line[5:-1].strip()
            node, choice = {'id': nid, 'pos': [0, 0], 'npc': '', 'choices': []}, None
            understood, group = True, None
            if nid in seen:
                warnings.append('line %d: second %s ignored' % (num, nid))
            else:
                seen.add(nid)
                d['nodes'].append(node)
            continue
        key, colon, value = line.partition(':')
        key, value = key.strip(), value.strip()
        if group is not None and colon and key in ('title', 'color', 'collapsed', 'member'):
            if key == 'title':
                group['title'] = unquote(value)
            elif key == 'color':
                if re.fullmatch('#[0-9a-fA-F]{6}', value):
                    group['color'] = value.lower()
                else:
                    warnings.append('line %d: bad color' % num)
            elif key == 'collapsed':
                group['collapsed'] = value == 'yes'
            else:
                group['nodes'].append(value)
        elif node is None and group is None and colon and key in ('dialogue', 'npc_name', 'start'):
            understood = True
            if key == 'start':
                d['start'] = '' if value == 'NONE' else value
            else:
                d['title' if key == 'dialogue' else key] = unquote(value)
        elif node is not None and key == 'pos':
            try:
                x, y = value.split(',')
                node['pos'] = [round(float(x)), round(float(y))]
            except (ValueError, OverflowError):
                warnings.append('line %d: bad pos' % num)
        elif node is not None and key == 'npc':
            node['npc'] = unquote(value)
        elif node is not None and key == 'choice':
            choice = {'text': unquote(value), 'condition': '', 'dumb': False, 'end': False, 'target': ''}
            node['choices'].append(choice)
        elif choice is not None and key == 'condition':
            choice['condition'] = unquote(value)
        elif choice is not None and key == 'dumb':
            choice['dumb'] = value == 'yes'
        elif choice is not None and key == 'goto':
            choice['end'] = value == 'END'
            choice['target'] = '' if value in ('END', 'NONE') else value
        else:
            warnings.append('line %d not understood' % num)
    if not understood:
        raise ValueError('not a dialogue script')
    for n in d['nodes']:
        for c in n['choices']:
            if c['target'] and c['target'] not in seen:
                warnings.append('%s: goto %s does not exist' % (n['id'], c['target']))
                c['target'] = ''
    taken = set()
    for g in d['groups']:
        for nid in g['nodes'][:]:
            if nid not in seen or nid in taken:
                warnings.append('group %s: %s ignored' % (g['title'], nid))
                g['nodes'].remove(nid)
            taken.add(nid)
    if d['nodes'] and d['start'] not in seen:
        warnings.append('start node missing, using ' + d['nodes'][0]['id'])
        d['start'] = d['nodes'][0]['id']
    for g in d['groups']:
        if d['start'] in g['nodes']:
            warnings.append('START taken out of group ' + g['title'])
            g['nodes'].remove(d['start'])
    d['groups'] = [g for g in d['groups'] if g['nodes']]
    return d, warnings
