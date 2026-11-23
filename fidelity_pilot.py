"""Repeat instrument acceptance with the final filesystem recorder; preserve prior validation data."""
import json
from pathlib import Path
from sli.store import Store
from sli.engine import Engine
from sli.backend import Llama
from sli.scheduling import series
s=Store('pilot-v1');e=Engine(s,Llama());config=json.load(open('pinned-primary.json'))|{'budget_group':'acceptance-fidelity','experiment_token_budget':3000000}
project=Path('projects/planner');snapshot=s.snapshot(project);task=(project/'ASSIGNMENT.md').read_bytes().decode()
root=e.checkpoint(task,snapshot,config,condition={'type':'natural','setup':'filesystem-fidelity acceptance'})
sibling=e.checkpoint(task,snapshot,config|{'seed':config['seed']+100000},condition={'type':'independent_sibling'})
sibling_job=e.enqueue(sibling,3000);natural=series(e,root,12,2000)
identities={'root':root,'sibling':sibling,'sibling_job':sibling_job,'series':natural}
Path('pilot-fidelity-identities.json').write_text(json.dumps(identities,indent=2));s.add('acceptance_driver',{'source':s.blob(Path(__file__).read_bytes()),'identities':identities,'previous_validation':json.load(open('acceptance-receipt-final.json'))['record']},root)
s.db.execute("INSERT OR REPLACE INTO controls VALUES('pause','0')");s.db.commit()
for _ in range(14):
 e.worker(once=True)
 failures=s.db.execute("SELECT id,error FROM jobs WHERE status='failed'").fetchall()
 if failures:raise RuntimeError([dict(r) for r in failures])
print('Final-recorder lineage and sibling completed',flush=True)
