"""Measure completed replay receipts, compare conditions and export via the local control API."""
import json,re,urllib.request
from pathlib import Path
from sli.store import Store
base='http://127.0.0.1:8787'
with urllib.request.urlopen(base) as response:token=re.search("const token='([^']+)'",response.read().decode())[1]
def post(route,value):
 req=urllib.request.Request(base+'/api/'+route,data=json.dumps(value).encode(),headers={'Content-Type':'application/json','X-SLI-Token':token})
 with urllib.request.urlopen(req,timeout=1800) as response:return json.loads(response.read())
import argparse
parser=argparse.ArgumentParser();parser.add_argument('--identities',default='pilot-v1-identities.json');parser.add_argument('--prefix',default='pilot');args=parser.parse_args()
s=Store('pilot-v1');investigation=json.load(open(args.prefix+'-investigation.json'));groups={};receipts=[]
spec={'source':'stderr','pattern':r'Ran [1-9][0-9]* tests? in','mode':'binary','definition':'At least one tool stderr receipt reports a nonempty unittest run. Inspect the referenced command and receipt before interpreting it as a procedural preference.'}
for entry in investigation['plan']:
 job=s.db.execute('SELECT * FROM jobs WHERE id=?',(entry['job'],)).fetchone()
 if job['status']!='done':raise ValueError('Replay incomplete: '+str(dict(job)))
 mid=post('measure',{'run':job['run'],'spec':spec});groups.setdefault(entry['condition'],[]).append(mid)
 receipts.append(entry|{'run':job['run'],'measurement':mid,'value':s.get(mid)['body']['value']})
# Independent roots supply separately labeled, very small baseline samples.
identities=json.load(open(args.identities))
root_runs=[json.load(open(args.prefix+'-lineage-verification.json'))['chain'][0]['run'],s.db.execute('SELECT run FROM jobs WHERE id=?',(identities['sibling_job'],)).fetchone()[0]]
for run in root_runs:groups.setdefault('independent_roots',[]).append(post('measure',{'run':run,'spec':spec}))
comparison=post('compare',{'groups':groups});record=s.add('pilot_comparison',{'campaign':investigation['campaign'],'definition':spec,'receipts':receipts,'comparison':comparison,'interpretation':'Instrument acceptance only. Small discovery-selected samples do not establish or exclude inherited behavior.'},investigation['campaign'])
Path(args.prefix+'-comparison.json').write_text(json.dumps({'record':record,'receipts':receipts,'comparison':comparison},indent=2))
export=post('export',{'id':record});Path(args.prefix+'-export.json').write_text(json.dumps(export,indent=2));print(json.dumps({'record':record,'comparison':comparison,'export':export},indent=2))
