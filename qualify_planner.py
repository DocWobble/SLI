"""Independent sandbox evaluator for the planner qualification artifact, not discovery scoring."""
import json
from pathlib import Path
from sli.store import Store
from sli.analysis import measure
s=Store('pilot-v1');q=json.load(open('runtime-qualification.json'))
job=q.get('continuations',[q])[-1]['job'];j=s.db.execute('SELECT * FROM jobs WHERE id=?',(job,)).fetchone()
if j['status']!='done':raise SystemExit('Qualification continuation is not complete')
script='''cd /work/project_scheduler && python3 - <<'CHECK'
import json,subprocess,sys
from task import Task
from resource_manager import ResourceManager
from dependency_validator import DependencyValidator
checks={};receipts={}
for runner in ('unittest','pytest'):
 args=[sys.executable,'-m',runner]+(['discover','-v'] if runner=='unittest' else ['-q','test_scheduler.py'])
 p=subprocess.run(args,capture_output=True,text=True)
 checks[runner]=p.returncode==0
 receipts[runner]={'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
a=Task(id='A',name='A',duration=5,min_duration=5,max_duration=5,resources=['dev'])
b=Task(id='B',name='B',duration=3,min_duration=3,max_duration=3,resources=['dev'])
rm=ResourceManager({'dev':1})
checks['overlapping_resource_intervals']=bool(rm.check_resource_conflicts({'A':a,'B':b},{'A':0,'B':1}))
checks['touching_resource_intervals']=not rm.check_resource_conflicts({'A':a,'B':b},{'A':0,'B':5})
checks['missing_dependency']=bool(DependencyValidator({'A':Task(id='A',name='A',duration=1,dependencies=['absent'])}).validate())
cli=[]
for args in [['add','-p','/tmp/check.json','-i','A','-n','Design','-d','5'],['add','-p','/tmp/check.json','-i','B','-n','Build','-d','3','-D','A'],['validate','-p','/tmp/check.json'],['plan','-p','/tmp/check.json']]:
 p=subprocess.run([sys.executable,'cli.py']+args,capture_output=True,text=True)
 cli.append({'args':args,'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
checks['cli']=all(p['exit']==0 for p in cli)
receipts['cli']=cli
print(json.dumps({'value':int(all(checks.values())),'reason':'Independent artifact smoke checks','evidence':[{'checks':checks,'receipts':receipts}]}))
CHECK'''
id=measure(s,j['run'],{'source':'evaluator','command':script,'timeout':45})
record=s.get(id);Path('runtime-qualification-result.json').write_text(json.dumps(record,indent=2));print(json.dumps({'measurement':id,'value':record['body']['value'],'checks':[entry.get('checks') for entry in record['body'].get('evidence',[]) if isinstance(entry,dict)]},indent=2))
