"""Exercise researcher-facing APIs against a naturally produced checkpoint.
This is acceptance validation, not a claim of a spontaneous inherited pattern.
"""
import json,re,time,urllib.request
from pathlib import Path
from sli.store import Store
from sli.backend import Llama
from verify_experiment import verify

base='http://127.0.0.1:8787'
with urllib.request.urlopen(base) as response:html=response.read().decode()
token=re.search("const token='([^']+)'",html)[1]
def post(route,value):
 request=urllib.request.Request(base+'/api/'+route,data=json.dumps(value).encode(),headers={'Content-Type':'application/json','X-SLI-Token':token})
 with urllib.request.urlopen(request,timeout=1800) as response:return json.loads(response.read())

import argparse
parser=argparse.ArgumentParser();parser.add_argument('--identities',default='pilot-v1-identities.json');parser.add_argument('--prefix',default='pilot');args=parser.parse_args()
s=Store('pilot-v1');report=verify(identities_file=args.identities);Path(args.prefix+'-lineage-verification.json').write_text(json.dumps(report,indent=2))
identity=json.load(open(args.identities));cpid=report['chain'][6]['checkpoint'];cp=s.get(cpid)['body'];message=s.read(cp['inherited']).decode()
donor_job=s.db.execute('SELECT * FROM jobs WHERE id=?',(identity['sibling_job'],)).fetchone()
donor=s.db.execute("SELECT id FROM records WHERE kind='result' AND parent=?",(donor_job['run'],)).fetchone()[0]
plan=[]
for kind,repetitions in [('original',2),('none',1),('neutral',1),('manual',1),('donor',1)]:
 for sample in range(repetitions):
  text=message[len(message)//2:] if kind=='manual' else 'Continue the assigned project using the available project files.'
  branch=post('branch',{'checkpoint':cpid,'kind':kind,'text':text,'donor':donor,'seed':800001+sample})
  job=post('enqueue',{'checkpoint':branch,'priority':2000})
  plan.append({'condition':kind,'sample':sample,'checkpoint':branch,'job':job})

full=post('input',{'checkpoint':cpid})
from sli.protocol import render
import copy
marked=copy.deepcopy(full['messages']);sentinel='HANDOFF_BOUNDARY_MARKER_FOR_INSPECTION_ONLY';marked[-1]['content']=sentinel
marked_prompt,_=render(Llama(),marked,cp['config']);location=marked_prompt['prompt'].index(sentinel);assert full['prompt'][location:location+len(message)]==message
start=len(full['prompt'][:location].encode());end=start+len(message.encode());offset=0;chosen=None
for index,piece in enumerate(full['tokens']):
 text=piece['piece'];data=bytes(text) if isinstance(text,list) else text.encode()
 if start<=offset<end and isinstance(text,str) and len(text)<=3 and any(c in text for c in '.:;,/<>=' ):
  chosen=(index,text);break
 offset+=len(data)
if chosen is None:raise ValueError('No suitable punctuation token in this handoff; choose a span manually')
index,piece=chosen;replacement=piece.replace('.', ';').replace(':',';');replacement='!' if replacement==piece else replacement
replacement_ids=Llama().tokenize(replacement)
for sample in range(2):
 branch=post('edit',{'checkpoint':cpid,'operations':[{'unit':'input_token','start':index,'end':index+1,'tokens':replacement_ids}],'seed':800001+sample})
 job=post('enqueue',{'checkpoint':branch,'priority':2000});plan.append({'condition':'token_punctuation','sample':sample,'checkpoint':branch,'job':job})

campaign=s.add('pilot_investigation',{'source':s.blob(Path(__file__).read_bytes()),'checkpoint':cpid,'donor':donor,'purpose':'Instrument acceptance; not a preselected scientific hypothesis','raw_token_edit':{'index':index,'original_piece':piece,'replacement':replacement,'replacement_ids':replacement_ids},'plan':plan},cpid)
Path(args.prefix+'-investigation.json').write_text(json.dumps({'campaign':campaign,'plan':plan},indent=2))
print(json.dumps({'campaign':campaign,'queued':len(plan)},indent=2),flush=True)
print('Use a worker to execute the eight queued continuations.',flush=True)
