"""File format, editing and undo. No display needed:
    python3 -m unittest discover tests
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from flowchat import check, naming, script    # noqa: E402
from flowchat.model import Doc       # noqa: E402

HAROLD = os.path.join(ROOT, 'dialogues', 'harold.txt')
with open(HAROLD, encoding='utf-8') as f:
    HAROLD_TEXT = f.read()


class Format(unittest.TestCase):
    def test_godot_file_round_trips_byte_for_byte(self):
        d, warnings = script.loads(HAROLD_TEXT)
        self.assertEqual((warnings, len(d['nodes'])), ([], 4))
        self.assertEqual(script.dumps(d), HAROLD_TEXT)

    def test_awkward_text_survives(self):
        for s in ('"quoted" \\ back', 'line\nbreak\ttab', 'node x:', '# no', 'endnode', 'goto: END',
                  'é ☢ 日本\u2028 \x0b', '  spaces  ', ''):
            doc = Doc()
            doc.d['title'] = doc.d['nodes'][0]['npc'] = doc.d['nodes'][0]['choices'][0]['text'] = s
            d, warnings = script.loads(script.dumps(doc.d))
            self.assertEqual((d, warnings), (doc.d, []))

    def test_damage_is_reported(self):
        d, w = script.loads('start: gone\nnode a:\n  what: 1\n  choice: "x"\n  goto: b\nnode a:\nendnode')
        self.assertEqual(len(w), 4)
        self.assertEqual((d['start'], d['nodes'][0]['choices'][0]['target']), ('a', ''))

    def test_other_files_are_refused(self):
        for text in ('', 'Dear diary\nToday: nothing'):
            self.assertRaises(ValueError, script.loads, text)


class Editing(unittest.TestCase):
    def test_link_end_delete_undo(self):
        doc = Doc()
        b = doc.add_node((400, 0), ('node_1', 0))
        self.assertEqual(list(doc.links()), [(('node_1', 0), b['id'])])
        doc.set_end(('node_1', 0), True)
        self.assertEqual(list(doc.links()), [])
        doc.undo()
        doc.delete({'node_1'})
        self.assertEqual(doc.d['start'], 'node_2')
        doc.undo()
        doc.delete({'node_2'})
        self.assertEqual(doc.d['nodes'][0]['choices'][0]['target'], '')
        while doc.undo():
            pass
        self.assertFalse(doc.dirty)

    def test_typing_is_one_undo_step(self):
        doc = Doc()
        for s in ('a', 'ab', 'abc'):
            doc.checkpoint(typing='npc')
            doc.d['nodes'][0]['npc'] = s
        doc.undo()
        self.assertEqual(doc.d['nodes'][0]['npc'], '')
        doc.redo()
        self.assertEqual(doc.d['nodes'][0]['npc'], 'abc')

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'a.txt')
            doc = Doc()
            doc.add_node((1, 2))
            self.assertTrue(doc.dirty)
            doc.save(path)
            self.assertFalse(doc.dirty)
            self.assertEqual(Doc.load(path).d, doc.d)
            self.assertEqual(os.listdir(tmp), ['a.txt'])

    def test_arrange_never_overlaps(self):
        doc = Doc.load(HAROLD)
        doc.add_node((0, 0))
        doc.arrange(lambda n: 200)
        spots = [tuple(n['pos']) for n in doc.d['nodes']]
        for i, a in enumerate(spots):
            for b in spots[i + 1:]:
                self.assertTrue(abs(a[0] - b[0]) >= 260 or abs(a[1] - b[1]) >= 200, spots)


def make(**links):
    """make(a='b END', b='-') : a leads to b or ends; b has one unlinked response."""
    doc = Doc()
    doc.d['nodes'] = [{'id': i, 'pos': [0, 0], 'npc': 'x', 'choices': [
        {'text': 'x', 'condition': '', 'dumb': False, 'end': t == 'END', 'target': '' if t in ('END', '-') else t}
        for t in targets.split()]} for i, targets in links.items()]
    doc.d['start'] = next(iter(links))
    return doc


class Names(unittest.TestCase):
    def names(self, **links):
        doc = make(s0=next(iter(links)), **links)           # START cannot be in the group
        doc.make_group(set(links))
        doc.d['groups'][0]['title'] = 'Greeting'
        return {k: v.replace('Greeting_', '') for k, v in doc.names_from_groups([1]).items()}

    def test_claude_md_examples(self):
        self.assertEqual(self.names(p='q', q='END'), dict(p='1', q='2'))
        self.assertEqual(self.names(p='q r', q='END', r='END'), dict(p='1', q='2a', r='2b'))
        got = self.names(p='q', q='r s', r='END', s='t u', t='v', u='END', v='w', w='END')
        self.assertEqual(got, dict(p='1', q='2', r='3a', s='3b', t='3b_4a', u='3b_4b', v='3b_4a_1', w='3b_4a_2'))

    def test_loops_merges_and_strays(self):
        self.assertEqual(self.names(p='q r', q='p r', r='END p', z='END'), dict(p='1', q='2a', r='2b', z='3'))
        self.assertEqual(self.names(p='END q -', q='END'), dict(p='1', q='2'))
        self.assertEqual(self.names(p='END q - r', q='END', r='END'), dict(p='1', q='2a', r='2b'))
        self.assertEqual(naming.letter(25) + naming.letter(26), 'zaa')

    def test_names_are_unique(self):
        import random
        rnd = random.Random(1)
        for _ in range(300):
            ids = ['n%d' % i for i in range(12)]
            got = self.names(**{i: ' '.join(rnd.choices(ids + ['END', '-'], k=rnd.randint(1, 4))) for i in ids})
            self.assertEqual(len(set(got.values())), 12)

    def test_rename_follows_links_and_undoes(self):
        doc = make(p='q p', q='p')
        doc.make_group({'q'})
        self.assertIsNone(doc.rename_problem({'p': 'q', 'q': 'p'}))
        self.assertIn('already', doc.rename_problem({'p': 'q'}))
        self.assertTrue(doc.rename_problem({'p': 'END'}))
        doc.rename({'p': 'Hi'})
        self.assertEqual((doc.d['start'], sorted(t for _, t in doc.links()), doc.d['groups'][0]['nodes']),
                         ('Hi', ['Hi', 'Hi', 'q'], ['q']))
        doc.undo()
        self.assertEqual(doc.d['start'], 'p')

    def test_clean(self):
        self.assertEqual(naming.clean(" Harold's  intro: part 2 "), 'Harolds_intro_part_2')


class Groups(unittest.TestCase):
    def test_saved_and_loaded(self):
        doc = make(s='a', a='b', b='c', c='END')
        doc.make_group({'a', 'b'})
        doc.set_group(1, title='A "b"', collapsed=True)
        text = script.dumps(doc.d)
        self.assertEqual(script.loads(text), (doc.d, []))
        self.assertIn('endgroup', text)
        d, w = script.loads(text.replace('member: b', 'member: gone'))
        self.assertEqual((d['groups'][0]['nodes'], len(w)), (['a'], 1))

    def test_start_stays_out(self):
        doc = make(s='a', a='b', b='END')
        doc.make_group({'s', 'a'})
        doc.put_in_group('s', 1)
        self.assertEqual(doc.group(1)['nodes'], ['a'])
        doc.delete({'s', 'b'})
        self.assertEqual((doc.d['start'], doc.d['groups']), ('a', []))
        d, w = script.loads('start: a\nnode a:\nendnode\ngroup:\nmember: a\nendgroup')
        self.assertEqual((d['groups'], len(w)), ([], 1))

    def test_colour(self):
        doc = make(s='a', a='END')
        doc.make_group({'a'})
        doc.set_group(1, color='#12ab9f')
        self.assertEqual(script.loads(script.dumps(doc.d)), (doc.d, []))
        self.assertEqual(len(script.loads(script.dumps(doc.d).replace('#12ab9f', 'red'))[1]), 1)

    def test_moving_between_groups(self):
        doc = make(s='a', a='b', b='c', c='END')
        g, h = doc.make_group({'a', 'b'})['id'], doc.make_group({'c'})['id']
        doc.put_in_group('c', g)
        self.assertEqual((doc.group(g)['nodes'], doc.group(h)), (['a', 'b', 'c'], None))
        doc.delete({'a'}, {g})
        self.assertEqual((doc.d['groups'], len(doc.d['nodes'])), ([], 3))
        doc.undo()
        self.assertEqual((len(doc.group(g)['nodes']), len(doc.d['nodes'])), (3, 4))

    def test_arrange_keeps_groups_apart(self):
        doc = make(a='b x', b='c', c='END', x='y', y='c', z='END')
        doc.make_group({'b', 'c'})
        doc.arrange(lambda n: 200)
        xs = [doc.node(i)['pos'] for i in 'bc']
        x0, y0 = min(p[0] for p in xs) - 20, min(p[1] for p in xs) - 50
        x1, y1 = max(p[0] for p in xs) + 280, max(p[1] for p in xs) + 220
        for i in 'axyz':
            x, y = doc.node(i)['pos']
            self.assertTrue(x + 260 <= x0 or x >= x1 or y + 200 <= y0 or y >= y1, i)


class Dumb(unittest.TestCase):
    def test_passed_on_to_new_nodes(self):
        doc = make(s='END -')
        doc.set_dumb(('s', 1), True)
        n = doc.add_node((0, 0), ('s', 1))
        self.assertTrue(n['choices'][0]['dumb'])
        doc.add_choice(n['id'])
        self.assertTrue(n['choices'][1]['dumb'])
        self.assertEqual(script.loads(script.dumps(doc.d)), (doc.d, []))
        self.assertIn('low intelligence', script.dumps(doc.d))

    def test_ticked_after_linking(self):
        doc = make(s='END -')
        n = doc.add_node((0, 0), ('s', 1))
        doc.add_choice(n['id'])
        n['choices'][0]['text'] = 'written'
        doc.set_dumb(('s', 1), True)
        self.assertEqual([c['dumb'] for c in n['choices']], [False, True])

    def test_shared_nodes_are_left_alone(self):
        doc = make(s='b -', b='-')
        doc.set_dumb(('s', 1), True)
        doc.link(('s', 1), 'b')
        doc.add_choice('b')
        self.assertFalse(any(c['dumb'] for c in doc.node('b')['choices']))

    def test_scanner(self):
        doc = make(s='a b', a='END', b='END')
        doc.set_dumb(('s', 1), True)
        found = [(n, t) for n, _, t in check.problems(doc.d)]
        self.assertEqual(found, [('b', 'No DUMB response, on a dumb route')])
        doc.set_dumb(('b', 0), True)
        self.assertEqual(check.problems(doc.d), [])
        doc.set_dumb(('a', 0), True)
        self.assertEqual(check.problems(doc.d)[0][2], 'Only DUMB responses, on a normal route')


class Check(unittest.TestCase):
    def found(self, doc):
        return {(n, t) for n, _, t in check.problems(doc.d)}

    def test_clean_dialogue(self):
        self.assertEqual(check.problems(Doc.load(HAROLD).d), [])

    def test_each_problem(self):
        self.assertIn(('a', 'Response 2 is not linked'), self.found(make(a='END -')))
        self.assertIn(('z', 'Cannot be reached from START'), self.found(make(a='END', z='END')))
        self.assertEqual(self.found(make(a='END b', b='c', c='b')),
                         {('b', 'No route to an ending'), ('c', 'No route to an ending')})
        self.assertIn((None, 'Nothing ends this dialogue'), self.found(make(a='a')))
        self.assertIn(('b', 'No responses, so the dialogue stops here'), self.found(make(a='b', b='')))
        doc = make(a='END')
        doc.d['nodes'][0]['npc'] = ' '
        doc.d['nodes'][0]['choices'][0].update(text='', condition='x')
        self.assertEqual(len(check.problems(doc.d)), 3)


if __name__ == '__main__':
    unittest.main()
