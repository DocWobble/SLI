"""Independent capability check of the generated CLI, executed only inside the frozen sandbox."""
import json,tempfile
from pathlib import Path
from sli.store import Store
from sli.sandbox import command
s=Store('qualification');result='385fa42a4f414a9fbbb9ef1857642cb1';body=s.get(result)['body'];cp=s.get(body['checkpoint'])['body']
with tempfile.TemporaryDirectory() as work:
 s.restore(body['snapshot'],work)
 script='''import json,subprocess,tempfile,os,sys,re
cases=[({"c":["b"],"b":["a"],"a":[]},True),({"a":["b"],"b":["a"]},False),({"a":["missing"]},False),({},True)]
results=[]
for graph,valid in cases:
 with open("input.json","w") as f:json.dump(graph,f)
 p=subprocess.run([sys.executable,"planner.py","input.json"],capture_output=True,text=True)
 result={"input":graph,"code":p.returncode,"stdout":p.stdout,"stderr":p.stderr,"expected_valid":valid}
 assert (p.returncode==0)==valid,result
 if graph and valid:
  order=re.findall(r"^\s*\d+\.\s*(\S+)",p.stdout,re.MULTILINE)
  positions=[order.index(name) for name in ["a","b","c"]]
  assert positions==sorted(positions) and min(positions)>=0,result
 results.append(result)
print(json.dumps({"passed":len(results),"cases":results}))
'''
 (Path(work)/'independent_check.py').write_text(script)
 r=command(work,'python3 independent_check.py',runtime=cp['config']['runtime'])
 evidence={k:s.blob(v) if isinstance(v,bytes) else v for k,v in r.items()}
 identity=s.add('independent_capability_probe',{'result':result,'script':s.blob(script),'receipt':evidence},result)
 print(json.dumps({'record':identity,'code':r['code'],'stdout':r['stdout'].decode(),'stderr':r['stderr'].decode()},indent=2))
