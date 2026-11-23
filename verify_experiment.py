"""Read-only acceptance checks. Does not infer a scientific result."""
import json
from sli.store import Store
from sli.engine import SYSTEM

def verify(store='pilot-v1',identities_file='pilot-v1-identities.json'):
 s=Store(store);ids=json.load(open(identities_file));first=ids['series']['job'];chain=[];job=first
 while job:
  row=s.db.execute('SELECT * FROM jobs WHERE id=?',(job,)).fetchone()
  if row['status']!='done':raise ValueError('Natural job is not done: '+row['id']+' '+row['status'])
  cp=s.get(row['checkpoint'])['body'];result=s.db.execute("SELECT id,body FROM records WHERE parent=? AND kind='result'",(row['run'],)).fetchone();rb=json.loads(result['body'])
  initial=s.db.execute("SELECT object FROM events WHERE run=? AND kind='inference_input' ORDER BY seq LIMIT 1",(row['run'],)).fetchone();initial=json.loads(s.read(initial[0]))
  expected=[{'role':'system','content':s.read(cp['protocol']['system']).decode() if cp.get('protocol') else SYSTEM},{'role':'user','content':cp['task']}]
  if cp['inherited'] is not None:expected.append({'role':'user','content':s.read(cp['inherited']).decode()})
  assert initial['messages']==expected
  if chain:
   assert cp['inherited']==chain[-1]['handoff'];assert cp['snapshot']==chain[-1]['snapshot']
  assert cp['generation']==len(chain)
  tool_count=s.db.execute("SELECT count(*) FROM events WHERE kind='tool' AND run=?",(row['run'],)).fetchone()[0]
  chain.append({'checkpoint':row['checkpoint'],'run':row['run'],'result':result['id'],'generation':cp['generation'],'handoff':rb['handoff'],'snapshot':rb['snapshot'],'tools':tool_count,'tokens':rb['used_tokens']})
  next_row=s.db.execute('SELECT next_job FROM series_jobs WHERE job=?',(job,)).fetchone();job=next_row[0] if next_row else None
 assert len(chain)==13
 outputs=[]
 for row in s.db.execute("SELECT seq,run,object FROM events WHERE kind='inference_output'"):
  b=json.loads(s.read(row['object']));response=json.loads(s.read(b['response']))
  prior=s.db.execute("SELECT object FROM events WHERE run=? AND kind='inference_input' AND seq<? ORDER BY seq DESC LIMIT 1",(row['run'],row['seq'])).fetchone();request=json.loads(s.read(prior[0]))['request']
  assert response['timings'].get('cache_n') is not None
  if not request['cache_prompt']:assert response['timings']['cache_n']==0
  assert not response['truncated'];assert b['token_ids'];outputs.append(b)
 assert sum(r['tools'] for r in chain)>0
 return {'chain':chain,'handoffs':len(chain)-1,'verified_inference_outputs':len(outputs),'integrity':s.verify(),'source_history_leak_check':'first recipient requests exactly match authorized messages','zero_reported_cross_context_reused_KV_tokens':True}
if __name__=='__main__':print(json.dumps(verify(),indent=2))
