"""Acceptance driver: only existing controller operations; no experiment logic modifications."""
import json,sys
from pathlib import Path
from sli.store import Store
from sli.backend import Llama
from sli.engine import Engine
from sli.scheduling import series
s=Store('pilot-v1');e=Engine(s,Llama());root=json.load(open('pilot-v1-root.json'));cp=s.get(root)['body']
pinned=cp['config'];Path('pinned-primary.json').write_text(json.dumps(pinned,indent=2))
sibling=e.checkpoint(cp['task'],cp['snapshot'],pinned|{'seed':pinned['seed']+100000},condition={'type':'independent_sibling'})
sibling_job=e.enqueue(sibling,20);natural=series(e,root,12,10)
s.add('acceptance_driver',{'source':s.blob(Path(__file__).read_bytes()),'root':root,'sibling':sibling,'series':natural},root)
Path('pilot-v1-identities.json').write_text(json.dumps({'root':root,'sibling':sibling,'sibling_job':sibling_job,'series':natural},indent=2))
e.worker()
print('Natural series complete or paused; inspect jobs for failures.',flush=True)
