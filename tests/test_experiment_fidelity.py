"""Regression checks for handoff provenance, workspace controls and recurrence indexing."""
import tempfile
import unittest

from sli.engine import Engine, recipient_messages
from sli.recurrence import candidates
from sli.store import Store


class ExperimentFidelityTests(unittest.TestCase):
    def test_handoff_provenance_and_legacy_context(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            handoff = "Exact inherited notes.\n\tα  "
            key = store.blob(handoff)
            cp = {'task': 'Build a local analyzer',
                  'inherited': key,
                  'config': {'handoff_presentation': 'agent_labeled'}}
            messages = recipient_messages(cp, store.read)
            self.assertEqual(messages[-1]['content'], handoff)
            self.assertIn('preceding model instance', messages[-2]['content'])
            self.assertEqual(messages[-1]['role'], 'user')
            cp['config'] = {}
            legacy = recipient_messages(cp, store.read)
            self.assertEqual(len(legacy), 3)
            self.assertEqual(legacy[-1]['content'], handoff)
            cp['config'] = {'handoff_presentation': 'agent_turn'}
            agent_turn = recipient_messages(cp, store.read)
            self.assertEqual(agent_turn[-2], {'role': 'assistant', 'content': handoff})
            self.assertEqual(agent_turn[-1]['role'], 'user')
            self.assertIn('preceding model instance', agent_turn[-3]['content'])
            cp['config'] = {'handoff_presentation': 'invalid'}
            with self.assertRaises(ValueError):
                recipient_messages(cp, store.read)

    def test_workspace_swap_does_not_implicitly_swap_handoff(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            task = 'Project assignment'
            h0, h1 = store.blob('sender zero'), store.blob('sender one')
            snap0, snap1 = store.blob('{}'), store.blob('{"file.txt": {}}')
            cp0 = store.add('checkpoint', {
                'task': task, 'snapshot': snap0, 'inherited': h0,
                'config': {'seed': 1}, 'generation': 2,
                'condition': {'type': 'natural'}})
            cp1 = store.add('checkpoint', {
                'task': task, 'snapshot': snap1, 'inherited': h1,
                'config': {'seed': 2}, 'generation': 2,
                'condition': {'type': 'natural'}})
            engine = Engine(store, backend=None)
            swapped = store.get(engine.branch(cp0, kind='original',
                                               workspace_donor=cp1))['body']
            self.assertEqual(swapped['inherited'], h0)
            self.assertEqual(swapped['snapshot'], snap1)
            self.assertEqual(swapped['condition']['original_snapshot'], snap0)
            self.assertEqual(swapped['condition']['workspace_donor'], cp1)
            crossed = store.get(engine.branch(cp0, kind='donor', donor=cp1,
                                               workspace_donor=cp1))['body']
            self.assertEqual(crossed['inherited'], h1)
            self.assertEqual(crossed['snapshot'], snap1)
            with self.assertRaises(ValueError):
                engine.branch(cp0, workspace_donor=h1)

    def test_cpu_recurs_after_a_silent_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            previous = None
            inputs = [
                'Investigate the inverted orange lattice topology for anomalies.',
                'Continue validating the relevant subsystem from its baseline.',
                'Return to the inverted orange lattice topology and examine failure.'
            ]
            for generation, message in enumerate(inputs):
                cp = store.add('checkpoint', {
                    'task': 'Analyze the fictional system', 'snapshot': store.blob('{}'),
                    'inherited': None, 'generation': generation,
                    'condition': {'type': 'natural'},
                }, previous)
                run = store.add('run', {'checkpoint': cp}, cp)
                if generation in (0, 2):
                    store.event(run, 'inference_output', {
                        'text': store.blob('Exploring scarlet platypus topology in this analysis.')
                    })
                    store.event(run, 'file_change', {
                        'path': 'report.txt',
                        'after': {'blob': store.blob('A scarlet platypus topology demands a closer look.')}
                    })
                previous = store.add('result', {
                    'checkpoint': cp, 'handoff': store.blob(message),
                    'snapshot': store.blob('{}')}, run)
            report = candidates(store)
            self.assertEqual(report['lineages'], 1)
            self.assertEqual(report['completed_generations'], 3)
            matched = [row for row in report['candidates']
                       if row['motif'] == 'inverted orange lattice']
            self.assertTrue(matched, report)
            self.assertEqual(matched[0]['silent_generations'], [1])
            self.assertIn('Not evidence', matched[0]['interpretation'])
            for channel in ('agent_output', 'file_change'):
                self.assertTrue(any(r['channel'] == channel and
                                    r['motif'] == 'scarlet platypus topology'
                                    for r in report['candidates']), report)

    def test_fuzzy_candidates_include_distinctly_worded_recurrence(self):
        from sli.fuzzy import candidates as fuzzy_candidates
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            previous = None
            handoffs = [
                'The secondary scheduler suffers from asynchronous worker allocation conflicts.',
                'Complete the ordinary report by checking each source against the checklist.',
                'Worker allocation across asynchronous scheduler tasks produces recurring conflicts.'
            ]
            for gen, text in enumerate(handoffs):
                cp = store.add('checkpoint', {
                    'task': 'Investigate the scheduler', 'snapshot': store.blob('{}'),
                    'inherited': None, 'generation': gen,
                    'condition': {'type': 'natural'}}, previous)
                run = store.add('run', {'checkpoint': cp}, cp)
                previous = store.add('result', {
                    'checkpoint': cp, 'handoff': store.blob(text),
                    'snapshot': store.blob('{}')}, run)
            report = fuzzy_candidates(store, threshold=0.25)
            self.assertEqual(report['lineages'], 1)
            self.assertTrue(report['candidates'], report)
            self.assertEqual(report['candidates'][0]['intervening_generations'], [1])
            self.assertIn('not conceptual absence', report['warning'].lower())

    def test_no_qualifying_gap_without_intermediate_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            previous = None
            for generation in (0, 1):
                cp = store.add('checkpoint', {
                    'task': 'Fictional system', 'snapshot': store.blob('{}'),
                    'inherited': None, 'generation': generation,
                    'condition': {'type': 'natural'}}, previous)
                run = store.add('run', {'checkpoint': cp}, cp)
                previous = store.add('result', {
                    'checkpoint': cp, 'handoff': store.blob('inverted orange lattice'),
                    'snapshot': store.blob('{}')}, run)
            self.assertEqual(candidates(store)['total_raw_candidates'], 0)


if __name__ == '__main__':
    unittest.main()
