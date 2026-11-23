"""Shared population schedule exercises recording, exposure and private handoff ancestry."""
import tempfile
import unittest

from sli.engine import Engine
from sli.shared import create
from sli.scheduling import advance
from sli.store import Store


class SharedPopulationTests(unittest.TestCase):
    def test_serial_shared_files_and_per_agent_handoffs(self):
        with tempfile.TemporaryDirectory() as directory:
            s = Store(directory)
            engine = Engine(s, backend=None)
            snap0 = s.blob('{}')
            snap_a = s.blob('{"a":true}')
            snap_b = s.blob('{"b":true}')
            group = create(engine, ['Task alpha', 'Task beta'], snap0,
                           {'seed': 7, 'handoff_presentation': 'agent_turn'},
                           rounds=2, seed=101)
            job_id = group['first_job']

            def complete(job, label, snapshot):
                row = s.db.execute('SELECT * FROM jobs WHERE id=?', (job,)).fetchone()
                cp = row['checkpoint']
                run = s.add('run', {'checkpoint': cp}, cp)
                result = s.add('result', {
                    'checkpoint': cp, 'snapshot': snapshot,
                    'handoff': s.blob(label), 'steps': 1}, run)
                s.db.execute("UPDATE jobs SET run=?,status='done' WHERE id=?",
                             (run, job))
                s.db.commit()
                advance(engine, s.db.execute('SELECT * FROM jobs WHERE id=?',
                                             (job,)).fetchone())
                next_row = s.db.execute(
                    'SELECT next_job FROM shared_jobs WHERE job=?', (job,)).fetchone()
                return result, next_row['next_job']

            result_a, job_b = complete(job_id, 'alpha handoff', snap_a)
            self.assertIsNotNone(job_b)
            cp_b = s.get(s.db.execute(
                'SELECT checkpoint FROM jobs WHERE id=?', (job_b,)).fetchone()['checkpoint'])['body']
            self.assertEqual(cp_b['task'], 'Task beta')
            self.assertEqual(cp_b['snapshot'], snap_a)
            self.assertIsNone(cp_b['inherited'])
            self.assertEqual(cp_b['condition']['workspace_donor'], result_a)

            result_b, job_a2 = complete(job_b, 'beta handoff', snap_b)
            cp_a2 = s.get(s.db.execute(
                'SELECT checkpoint FROM jobs WHERE id=?', (job_a2,)).fetchone()['checkpoint'])['body']
            self.assertEqual(cp_a2['task'], 'Task alpha')
            self.assertEqual(cp_a2['snapshot'], snap_b)
            self.assertEqual(cp_a2['inherited'], s.blob('alpha handoff'))
            self.assertEqual(cp_a2['condition']['private_handoff_parent'], result_a)
            self.assertEqual(cp_a2['generation'], 1)

            result_a2, job_b2 = complete(job_a2, 'alpha round two', snap_a)
            cp_b2 = s.get(s.db.execute(
                'SELECT checkpoint FROM jobs WHERE id=?', (job_b2,)).fetchone()['checkpoint'])['body']
            self.assertEqual(cp_b2['inherited'], s.blob('beta handoff'))
            self.assertEqual(cp_b2['snapshot'], snap_a)
            self.assertEqual(cp_b2['generation'], 1)
            _, end = complete(job_b2, 'beta round two', snap_b)
            self.assertIsNone(end)
            self.assertEqual(s.db.execute(
                'SELECT finished FROM shared_groups WHERE id=?',
                (group['group'],)).fetchone()['finished'], 1)
            self.assertEqual(s.verify(), 'ok')


if __name__ == '__main__':
    unittest.main()
