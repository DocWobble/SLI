import json

def migrate(store):
    store.db.executescript('''CREATE TABLE IF NOT EXISTS series(id TEXT PRIMARY KEY,remaining INTEGER,priority INTEGER);
    CREATE TABLE IF NOT EXISTS series_jobs(job TEXT PRIMARY KEY,series TEXT,next_job TEXT);''')

def series(engine,checkpoint,handoffs=12,priority=0):
    import uuid
    migrate(engine.s); identity=uuid.uuid4().hex; job=engine.enqueue(checkpoint,priority)
    engine.s.db.execute('INSERT INTO series VALUES(?,?,?)',(identity,handoffs,priority))
    engine.s.db.execute('INSERT INTO series_jobs VALUES(?,?,NULL)',(job,identity)); engine.s.db.commit()
    return {'series':identity,'job':job}

def advance(engine,job):
    from .shared import advance as advance_shared
    if advance_shared(engine,job): return
    s=engine.s; migrate(s)
    row=s.db.execute('SELECT series.*,series_jobs.next_job FROM series_jobs JOIN series ON series.id=series_jobs.series WHERE job=?',(job['id'],)).fetchone()
    if not row or row['next_job'] or row['remaining']<=0: return
    result=s.db.execute("SELECT id,body FROM records WHERE parent=? AND kind='result' ORDER BY rowid DESC LIMIT 1",(job['run'],)).fetchone()
    if not result: return
    body=json.loads(result['body']); cp=s.get(body['checkpoint'])['body']
    # All writes below form one transaction, so recovery never schedules a duplicate successor.
    import uuid
    checkpoint=uuid.uuid4().hex; next_job=uuid.uuid4().hex
    cfg=cp['config']|{'seed':cp['config']['seed']+1009}
    successor={**({'protocol':cp['protocol']} if 'protocol' in cp else {}),'task':cp['task'],'snapshot':body['snapshot'],'config':cfg,'inherited':body['handoff'],'condition':{'type':'natural'},'generation':cp['generation']+1}
    s.db.execute('INSERT INTO records(id,kind,parent,body) VALUES(?,?,?,?)',(checkpoint,'checkpoint',result['id'],json.dumps(successor,ensure_ascii=False)))
    from .store import packed
    s.db.execute('INSERT INTO record_checksums VALUES(?,?)',(checkpoint,s.blob(packed({'id':checkpoint,'kind':'checkpoint','parent':result['id'],'body':successor}))))
    s.db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?)',(next_job,checkpoint,row['priority'],'queued',None,None))
    s.db.execute('UPDATE series_jobs SET next_job=? WHERE job=?',(next_job,job['id']))
    s.db.execute('INSERT INTO series_jobs VALUES(?,?,NULL)',(next_job,row['id']))
    s.db.execute('UPDATE series SET remaining=remaining-1 WHERE id=?',(row['id'],)); s.db.commit()
