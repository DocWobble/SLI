"""Serial shared-workspace agent populations on the existing single-GPU worker.

Each agent maintains its own handoff lineage. Every turn starts from the exact
shared project snapshot left by the preceding population turn. Exposure is
explicitly recorded in checkpoint condition.workspace_donor.
"""
import json
import random
import uuid

from .store import packed


def migrate(store):
    store.db.executescript("""
    CREATE TABLE IF NOT EXISTS shared_groups(
        id TEXT PRIMARY KEY, rounds INTEGER NOT NULL, size INTEGER NOT NULL,
        priority INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS shared_agents(
        group_id TEXT NOT NULL, idx INTEGER NOT NULL,
        root_checkpoint TEXT NOT NULL, last_result TEXT,
        PRIMARY KEY(group_id, idx));
    CREATE TABLE IF NOT EXISTS shared_jobs(
        job TEXT PRIMARY KEY, group_id TEXT NOT NULL,
        idx INTEGER NOT NULL, round INTEGER NOT NULL, next_job TEXT);
    """)


def create(engine, tasks, initial_snapshot, config, rounds=4, priority=0, seed=3917):
    """Register a population and queue only its first turn.

    Tasks must be legitimate independent assignments on a common project
    workspace. All future turns run through the durable ordinary worker.
    """
    store = engine.s
    if not tasks or rounds < 1:
        raise ValueError('Shared population requires tasks and positive rounds')
    migrate(store)
    group = store.add('shared_population', {
        'tasks': tasks, 'initial_snapshot': initial_snapshot,
        'model_config': config, 'rounds': rounds, 'seed': seed})
    rng = random.Random(seed)
    roots = []
    for index, task in enumerate(tasks):
        if not isinstance(task, str) or not task.strip():
            raise ValueError('Every agent needs a nonempty task')
        cfg = dict(config)
        cfg['seed'] = rng.randrange(1, 2**31)
        cp = engine.checkpoint(
            task, initial_snapshot, cfg, parent=group, generation=0,
            condition={'type': 'shared_population', 'group': group,
                       'agent': index, 'round': 0, 'workspace_donor': None})
        roots.append(cp)
    store.db.execute(
        'INSERT INTO shared_groups VALUES(?,?,?,?,0)',
        (group, rounds, len(tasks), priority))
    for i, cp in enumerate(roots):
        store.db.execute(
            'INSERT INTO shared_agents VALUES(?,?,?,NULL)', (group, i, cp))
    # Queue registration and group membership become visible atomically.
    job = uuid.uuid4().hex
    store.db.execute(
        'INSERT INTO jobs VALUES(?,?,?,?,?,?)',
        (job, roots[0], priority, 'queued', None, None))
    store.db.execute(
        'INSERT INTO shared_jobs VALUES(?,?,?,?,NULL)', (job, group, 0, 0))
    store.db.commit()
    return {'group': group, 'roots': roots, 'first_job': job, 'rounds': rounds}


def advance(engine, job):
    """Atomically advance a completed group turn, or return False if unrelated."""
    store = engine.s
    migrate(store)
    current = store.db.execute(
        'SELECT * FROM shared_jobs WHERE job=?', (job['id'],)).fetchone()
    if not current:
        return False
    if current['next_job']:
        return True
    info = store.db.execute(
        'SELECT * FROM shared_groups WHERE id=?', (current['group_id'],)).fetchone()
    if info['finished']:
        return True
    result = store.db.execute(
        "SELECT id,body FROM records WHERE parent=? AND kind='result' ORDER BY rowid DESC LIMIT 1",
        (job['run'],)).fetchone()
    if not result:
        return True
    body = json.loads(result['body'])
    next_index = (current['idx'] + 1) % info['size']
    next_round = current['round'] + (1 if next_index == 0 else 0)
    group = current['group_id']
    store.db.execute('BEGIN IMMEDIATE')
    store.db.execute(
        'UPDATE shared_agents SET last_result=? WHERE group_id=? AND idx=?',
        (result['id'], group, current['idx']))
    if next_round >= info['rounds']:
        store.db.execute(
            'UPDATE shared_groups SET finished=1 WHERE id=?', (group,))
        store.db.commit()
        return True
    agent = store.db.execute(
        'SELECT * FROM shared_agents WHERE group_id=? AND idx=?',
        (group, next_index)).fetchone()
    root = store.get(agent['root_checkpoint'])['body']
    predecessor = store.get(agent['last_result'])['body'] if agent['last_result'] else None
    parent = agent['last_result'] or group
    inherited = predecessor['handoff'] if predecessor else None
    config = dict(root['config'])
    # Distinct independent sampling stream on every resumed agent turn.
    config['seed'] = config['seed'] + 1009 * next_round
    cp_id, next_job = uuid.uuid4().hex, uuid.uuid4().hex
    cp = {'protocol': root['protocol'], 'task': root['task'],
          'snapshot': body['snapshot'], 'config': config,
          'inherited': inherited, 'generation': next_round,
          'condition': {'type': 'shared_population', 'group': group,
                        'agent': next_index, 'round': next_round,
                        'workspace_donor': result['id'],
                        'private_handoff_parent': agent['last_result']}}
    store.db.execute(
        'INSERT INTO records(id,kind,parent,body) VALUES(?,?,?,?)',
        (cp_id, 'checkpoint', parent, packed(cp).decode('utf-8')))
    store.db.execute(
        'INSERT INTO record_checksums VALUES(?,?)',
        (cp_id, store.blob(packed({
            'id': cp_id, 'kind': 'checkpoint', 'parent': parent, 'body': cp}))))
    store.db.execute(
        'INSERT INTO jobs VALUES(?,?,?,?,?,?)',
        (next_job, cp_id, info['priority'], 'queued', None, None))
    store.db.execute(
        'UPDATE shared_jobs SET next_job=? WHERE job=?',
        (next_job, job['id']))
    store.db.execute(
        'INSERT INTO shared_jobs VALUES(?,?,?,?,NULL)',
        (next_job, group, next_index, next_round))
    store.db.commit()
    return True
