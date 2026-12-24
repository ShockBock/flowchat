"""Node names, including the "Group node rename" rules in CLAUDE.md."""
import re
from collections import deque


def clean(name):
    """A name safe to use as a node id in the script: no spaces or punctuation."""
    name = re.sub(r'[\'"’‘“”]', '', name.strip())
    return re.sub(r'[^\w.-]+', '_', name).strip('_')


def letter(i):
    """a, b, ... z, aa, ab, ..."""
    return (letter(i // 26 - 1) if i >= 26 else '') + chr(97 + i % 26)


def group_names(title, nodes):
    """{id: new name} for one group's nodes, which should be in reading order.

        one response        Greeting_1    -> Greeting_2
                            Greeting_2a   -> Greeting_2a_1
        several responses   Greeting_1    -> Greeting_2a, Greeting_2b
                            Greeting_3b   -> Greeting_3b_4a, Greeting_3b_4b

    Only responses that lead to a node count, for both the rule and the letter. A node that can be
    reached several ways is named by the shortest. Links that leave the group
    count, but the nodes they lead to are not renamed.
    """
    by_id = {n['id']: n for n in nodes}
    after = {n['id']: [c['target'] for c in n['choices'] if c['target'] and not c['end']] for n in nodes}
    led_to = {t for nid, targets in after.items() for t in targets if t != nid}
    entries = [nid for nid in by_id if nid not in led_to]
    places = {}                             # id: (path before it, number, letter)
    # The first node opens the group even if something loops back to it.
    for root in list(by_id)[:1] + entries + list(by_id):
        if root in places:
            continue
        number = 1 + max((n for path, n, _ in places.values() if not path), default=0)
        places[root] = (), number, ''
        queue = deque([root])
        while queue:
            nid = queue.popleft()
            path, number, fork = places[nid]
            forks = len(after[nid]) > 1
            if fork:
                path += ('%d%s' % (number, fork),)
                number = number if forks else 0
            for i, target in enumerate(after[nid]):
                if target in by_id and target not in places:
                    places[target] = path, number + 1, letter(i) if forks else ''
                    queue.append(target)
    return {nid: '_'.join((title,) + path + ('%d%s' % (n, fork),)) if title else ''
            for nid, (path, n, fork) in places.items()}
