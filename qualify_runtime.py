"""Execute an explicitly labeled environment qualification without changing source evidence."""
import json
from pathlib import Path
from sli.store import Store
from sli.backend import Llama
from sli.engine import Engine
from sli.runtime import verify,archive
s=Store('pilot-v1');e=Engine(s,Llama())
source=s.get('02fa75ede41b43bab2ae6cced531f793')['body']
r=s.db.execute("select id,body from records where kind='result' and parent='7dbadc866c674283af8686675e223e1b'").fetchone();result=json.loads(r['body'])
cfg=source['config']|{'runtime':str(Path('runtime-v4').resolve()),'runtime_hash':verify('runtime-v4'),'runtime_archive':archive(s,'runtime-v4'),'seed':source['config']['seed']+1009,'min_steps':8,'max_steps':16,'budget_group':'runtime-qualification','experiment_token_budget':350000,'token_budget':250000}
cp=e.checkpoint(source['task']+'\nContinue the existing implementation. Execute its tests, repair failures, and verify the CLI with an actual sample project before handing off.\n',result['snapshot'],cfg,r['id'],result['handoff'],{'type':'environment_qualification','source_checkpoint':'02fa75ede41b43bab2ae6cced531f793','runtime_upgrade':cfg['runtime_hash']},generation=1)
job=e.enqueue(cp,100)
s.db.execute("UPDATE jobs SET status='held' WHERE status IN ('queued','paused','running') AND id!=?",(job,));s.db.execute("INSERT OR REPLACE INTO controls VALUES('pause','0')");s.db.commit()
Path('runtime-qualification.json').write_text(json.dumps({'checkpoint':cp,'job':job},indent=2));print(cp,job)
