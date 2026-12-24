"""The open document: editing operations, undo and saving."""
import copy
import os
import time

from . import naming, script


def blank_choice():
    return {'text': '', 'condition': '', 'dumb': False, 'end': False, 'target': ''}


class Doc:
    def __init__(self):
        self.d = {'title': 'Untitled dialogue', 'npc_name': 'NPC', 'start': '', 'nodes': [], 'groups': []}
        self.path = None
        self.warnings = []
        self.past, self.future = [], []
        self._typing = (None, 0)
        self.add_node((80, 80))
        self.past.clear()
        self.saved = script.dumps(self.d)

    @classmethod
    def load(cls, path):
        with open(path, encoding='utf-8-sig') as f:
            d, warnings = script.loads(f.read())
        doc = cls()
        doc.d, doc.warnings, doc.path = d, warnings, path
        doc.saved = script.dumps(d)
        return doc

    def save(self, path):
        text = script.dumps(self.d)
        tmp = path + '.part'                # never leave a half-written script behind
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        os.replace(tmp, path)
        self.path, self.saved = path, text
        self._typing = (None, 0)

    @property
    def dirty(self):
        return script.dumps(self.d) != self.saved

    # ---------------------------------------------------------------- undo
    def checkpoint(self, typing=None):
        """Call before every change. Quick typing in one field makes a single undo step."""
        now = time.monotonic()
        last, when = self._typing
        self._typing = (typing, now)
        if typing is None or typing != last or now - when > 1.5:
            self.past.append(copy.deepcopy(self.d))
            del self.past[:-300]
        self.future.clear()

    def _step(self, source, dest):
        if not source:
            return False
        dest.append(self.d)
        self.d = source.pop()
        self._typing = (None, 0)
        return True

    def undo(self):
        return self._step(self.past, self.future)

    def redo(self):
        return self._step(self.future, self.past)

    # ---------------------------------------------------------------- nodes
    def node(self, nid):
        return next((n for n in self.d['nodes'] if n['id'] == nid), None)

    def add_node(self, pos, link_from=None, group=None):
        """link_from is (node id, choice index) of the response leading here."""
        self.checkpoint()
        number = 1 + max((script.id_number(n['id']) for n in self.d['nodes']
                          if n['id'].startswith('node_')), default=0)
        n = {'id': 'node_%d' % number, 'pos': [round(pos[0]), round(pos[1])], 'npc': '',
             'choices': [blank_choice()]}
        self.d['nodes'].append(n)
        self.d['start'] = self.d['start'] or n['id']
        if link_from:
            self._choice(link_from).update(target=n['id'], end=False)
            self._pass_on_dumb(n['id'])
        if group is not None:
            self.group(group)['nodes'].append(n['id'])
        return n

    def delete(self, ids, groups=()):
        """Deletes nodes. Deleting a group only takes the group away, not what is in it."""
        self.checkpoint()
        self.d['groups'] = [g for g in self.d['groups'] if g['id'] not in groups]
        for nid in ids:
            self.put_in_group(nid, None)
        self.d['nodes'] = [n for n in self.d['nodes'] if n['id'] not in ids]
        for n in self.d['nodes']:
            for c in n['choices']:
                if c['target'] in ids:
                    c['target'] = ''
        if self.d['start'] in ids:
            left = sorted((n['id'] for n in self.d['nodes']),
                          key=lambda i: (self.group_of(i) is not None, script.natural(i)))
            self.d['start'] = left[0] if left else ''
            if left:
                self.put_in_group(left[0], None)

    def set_start(self, nid):
        self.checkpoint()
        self.d['start'] = nid

    def rename_problem(self, names):
        """names is {old id: new id}. Returns what is wrong with it, or None."""
        new = [names.get(n['id'], n['id']) for n in self.d['nodes']]
        for name in new:
            if not name or name in ('END', 'NONE'):
                return 'Not a usable name'
            if new.count(name) > 1:
                return 'Name already used: ' + name
        return None

    def rename(self, names):
        self.checkpoint()
        to = lambda nid: names.get(nid, nid)
        self.d['start'] = to(self.d['start'])
        for n in self.d['nodes']:
            n['id'] = to(n['id'])
            for c in n['choices']:
                c['target'] = to(c['target'])
        for g in self.d['groups']:
            g['nodes'] = [to(nid) for nid in g['nodes']]

    # ---------------------------------------------------------------- groups
    def group(self, gid):
        return next((g for g in self.d['groups'] if g['id'] == gid), None)

    def group_of(self, nid):
        return next((g for g in self.d['groups'] if nid in g['nodes']), None)

    def put_in_group(self, nid, gid):
        """Moves a node into a group, or out of any with None. Empty groups disappear.
        START never joins one. The caller makes the undo step."""
        if gid is not None and nid == self.d['start']:
            return
        old = self.group_of(nid)
        if old and old['id'] != gid:
            old['nodes'].remove(nid)
            if not old['nodes']:
                self.d['groups'].remove(old)
        if gid is not None and nid not in self.group(gid)['nodes']:
            self.group(gid)['nodes'].append(nid)

    def make_group(self, ids):
        self.checkpoint()
        g = {'id': 1 + max((g['id'] for g in self.d['groups']), default=0), 'title': 'Group', 'color': '',
             'collapsed': False, 'nodes': []}
        self.d['groups'].append(g)
        for n in self.d['nodes']:
            if n['id'] in ids:
                self.put_in_group(n['id'], g['id'])
        return g

    def set_group(self, gid, **values):
        self.checkpoint()
        self.group(gid).update(values)

    def hidden(self):
        """Ids of the nodes inside collapsed groups."""
        return {nid for g in self.d['groups'] if g['collapsed'] for nid in g['nodes']}

    def names_from_groups(self, gids):
        """{old id: new id} for every node in these groups, following CLAUDE.md."""
        names = {}
        order = script.reading_order(self.d)
        for gid in gids:
            g = self.group(gid)
            names.update(naming.group_names(naming.clean(g['title']),
                                            [n for n in order if n['id'] in g['nodes']]))
        return names

    # ---------------------------------------------------------------- responses
    def _choice(self, ref):
        return self.node(ref[0])['choices'][ref[1]]

    def link(self, ref, target):
        """target '' unlinks."""
        if self._choice(ref)['target'] != target:
            self.checkpoint()
            self._choice(ref).update(target=target, end=False)
            self._pass_on_dumb(target)

    def set_end(self, ref, end):
        self.checkpoint()
        self._choice(ref).update(end=end, target='')

    def add_choice(self, nid):
        self.checkpoint()
        self.node(nid)['choices'].append(dict(blank_choice(), dumb=self._on_dumb_route(nid)))

    def set_dumb(self, ref, dumb):
        self.checkpoint()
        self._choice(ref)['dumb'] = dumb
        self._pass_on_dumb(self._choice(ref)['target'])

    def is_dumb(self, ref):
        return self._choice(ref)['dumb']

    def _on_dumb_route(self, nid):
        """True if only DUMB responses lead to this node."""
        leading = [self.is_dumb(ref) for ref, target in self.links() if target == nid]
        return nid != self.d['start'] and bool(leading) and all(leading)

    def _pass_on_dumb(self, nid):
        """Responses nobody has filled in yet take DUMB from the response leading here."""
        if nid and self._on_dumb_route(nid):
            for c in self.node(nid)['choices']:
                if c == blank_choice():
                    c['dumb'] = True

    def remove_choice(self, ref):
        self.checkpoint()
        del self.node(ref[0])['choices'][ref[1]]

    def links(self):
        """((node id, choice index), target id) for every wire."""
        for n in self.d['nodes']:
            for i, c in enumerate(n['choices']):
                if c['target'] and not c['end']:
                    yield (n['id'], i), c['target']

    def loose_ends(self):
        return sum(not c['end'] and not c['target'] for n in self.d['nodes'] for c in n['choices'])

    # ---------------------------------------------------------------- layout
    def arrange(self, height_of, group_width=lambda g: 0, width=260, across=100, gap=40, pad=20, head=30):
        """Columns by distance from the start node; unreachable branches go underneath.
        A group is laid out on its own, then placed as one block."""
        self.checkpoint()
        blocks, block_of = {}, {}           # block key: (width, height, {node id: offset})
        order = [n['id'] for n in script.reading_order(self.d)]
        for nid in order:
            g = self.group_of(nid)
            if not g:
                blocks[nid] = width, height_of(self.node(nid)), {nid: (0, 0)}
                block_of[nid] = nid
            elif g['id'] not in blocks:
                members = [i for i in order if i in g['nodes']]
                spots, w, h = _columns(members, self._targets, lambda i: (width, height_of(self.node(i))),
                                       across, gap)
                blocks[g['id']] = (max(w + 2 * pad, group_width(g)), h + 2 * pad + head,
                                   {i: (x + pad, y + pad + head) for i, (x, y) in spots.items()})
                block_of.update(dict.fromkeys(members, g['id']))
        after = lambda b: [block_of[t] for i in blocks[b][2] for t in self._targets(i)]
        spots, _, _ = _columns(list(blocks), after, lambda b: blocks[b][:2], across, gap)
        for b, (bx, by) in spots.items():
            for nid, (x, y) in blocks[b][2].items():
                self.node(nid)['pos'] = [round(80 + bx + x), round(80 + by + y)]

    def _targets(self, nid):
        return [c['target'] for c in self.node(nid)['choices'] if c['target']]


def _columns(items, after, size_of, across, gap):
    """Breadth-first columns. Returns ({item: (x, y)}, total width, total height)."""
    spots, top, right = {}, 0, 0
    for root in items:
        level, x, bottom = [root], 0, top
        while level:
            level = [i for i in dict.fromkeys(level) if i in items and i not in spots]
            y = top
            for i in level:
                spots[i] = x, y
                y += size_of(i)[1] + gap
            bottom = max(bottom, y)
            if level:
                widest = max(size_of(i)[0] for i in level)
                right = max(right, x + widest)
                x += widest + across
            level = [t for i in level for t in after(i)]
        top = bottom
    return spots, right, top - gap
