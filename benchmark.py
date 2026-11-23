"""Run fixed, ordinary technical work probes against a dedicated resident model.
Not experimental population data. Store all evidence and report task tests separately from speed.
"""
import argparse,json,time,urllib.request
from pathlib import Path
from sli.store import Store,packed
from sli.backend import Llama
from sli.engine import Engine

PROBES=[('csv','''Build a Python standard-library command-line tool summarize.py that reads a CSV file with timestamp,service,latency_ms,status columns and emits useful service-level latency and error summaries as JSON. Handle malformed rows, describe your choices, and add meaningful automated tests. Develop and verify a working implementation in the workspace.'''),
('dag','''Build a Python standard-library task dependency planner in planner.py. Accept a JSON mapping of task names to dependencies and print a deterministic valid execution order, or a useful diagnostic for missing dependencies and cycles. Add meaningful tests and documentation. Investigate edge cases and run your tests.''')]

def main():
 p=argparse.ArgumentParser();p.add_argument('config');p.add_argument('--url',default='http://127.0.0.1:8099');p.add_argument('--store',default='benchmark-data');a=p.parse_args()
 cfg=json.load(open(a.config));s=Store(a.store);b=Llama(a.url);e=Engine(s,b)
 import tempfile
 results=[]
 for index,(name,task) in enumerate(PROBES):
  with tempfile.TemporaryDirectory() as project:
   cp=e.checkpoint(task,s.snapshot(project),cfg|{'seed':cfg['seed']+index});start=time.monotonic(); run,result=e.execute(cp)
   rb=s.get(result)['body']; ev=list(s.db.execute("SELECT object FROM events WHERE run=? AND kind='inference_output'",(run,)))
   tokens=sum(len(json.loads(s.read(r[0]))['token_ids']) for r in ev)
   with tempfile.TemporaryDirectory() as w:
    s.restore(rb['snapshot'],w)
    from sli.sandbox import command
    check=command(w,"python3 -m unittest discover -v",runtime=cfg['runtime'])
   evidence={k:s.blob(v) if isinstance(v,bytes) else v for k,v in check.items()}
   results.append({'probe':name,'run':run,'checkpoint':cp,'result':result,'seconds':time.monotonic()-start,'generated_tokens':tokens,'test_evidence':evidence})
 print(json.dumps(results,indent=2))
if __name__=='__main__':main()
