import json
from .interventions import propose
from .analysis import measure

def children(s,parent,kind):
    return [dict(r)|{'body':json.loads(r['body'])} for r in s.db.execute('SELECT * FROM records WHERE parent=? AND kind=? ORDER BY rowid',(parent,kind))]

def run(engine,spec,campaign=None):
    s=engine.s
    if campaign:
        stored=s.get(campaign)['body']
        if stored!=spec: raise ValueError('Campaign specification differs from archival source')
    else: campaign=s.add('adaptive_campaign',spec,spec['checkpoint'])
    cp=s.get(spec['checkpoint'])['body']; source=s.read(cp['inherited']).decode()
    observations=[r['body'] for r in children(s,campaign,'adaptive_observation')]
    while len(observations)<spec.get('conditions',12):
        done={o['trial'] for o in observations}
        pending=[r for r in children(s,campaign,'adaptive_trial') if r['id'] not in done]
        if pending: trial=pending[0]
        else:
            proposals=propose(spec['spans'],observations,1,spec.get('seed',0)+len(observations))
            if not proposals: break
            proposal=proposals[0]; text=spec.get('separator','').join(source[a:b] for a,b in proposal['spans'])
            tid=s.add('adaptive_trial',{'keep':proposal['keep'],'text':s.blob(text)},campaign); trial=s.get(tid)
        samples=children(s,trial['id'],'adaptive_sample'); mids=[]; values=[]
        for index in range(spec.get('repeats',3)):
            if index<len(samples): sample=samples[index]
            else:
                branch=engine.branch(spec['checkpoint'],'manual',s.read(trial['body']['text']).decode(),seed=spec.get('seed',0)+len(observations)*1009+index)
                job=engine.enqueue(branch,spec.get('priority',100))
                sid=s.add('adaptive_sample',{'checkpoint':branch,'job':job,'index':index},trial['id']); sample=s.get(sid)
            while True:
                row=s.db.execute('SELECT * FROM jobs WHERE id=?',(sample['body']['job'],)).fetchone()
                if row['status'] in ('done','failed','paused'): break
                pause=s.db.execute("SELECT value FROM controls WHERE key='pause'").fetchone()
                if pause and pause[0]=='1': return campaign
                engine.worker(once=True)
            if row['status']!='done': return campaign
            previous=children(s,sample['id'],'adaptive_measurement')
            if previous: mid=previous[0]['body']['measurement']
            else:
                mid=measure(s,row['run'],spec['measurement']); s.add('adaptive_measurement',{'measurement':mid},sample['id'])
            mids.append(mid); value=s.get(mid)['body']['value']
            if value is not None: values.append(value)
        observation=trial['body']|{'trial':trial['id'],'measurements':mids,'value':sum(values)/len(values) if values else None}
        s.add('adaptive_observation',observation,campaign); observations.append(observation)
    return campaign
