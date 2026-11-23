"""Create the initial discovery budget without executing or exhausting it."""
import argparse, json, random
from pathlib import Path
from sli.store import Store
from sli.engine import Engine
from sli.backend import Llama
from sli.scheduling import series

def main():
 p=argparse.ArgumentParser();p.add_argument('config',help='Pinned configuration copied from a registered checkpoint');p.add_argument('--store',default='discovery-data');p.add_argument('--design',default='discovery.json');a=p.parse_args()
 s=Store(a.store);e=Engine(s,Llama());cfg=json.load(open(a.config));design=json.load(open(a.design));rng=random.Random(design['seed'])
 if not {'model_sha256','backend_sha256','backend_props','runtime_hash','runtime_archive'} <= set(cfg):
  import hashlib,subprocess,urllib.request
  from sli.runtime import verify,archive
  cfg['provenance_source_store']=str(s.root)
  cfg['runtime_hash']=verify(cfg['runtime'])
  cfg['runtime_archive']=archive(s,cfg['runtime'])
  with open(cfg['model'],'rb') as stream:cfg['model_sha256']=hashlib.file_digest(stream,'sha256').hexdigest()
  with open(cfg['server'],'rb') as stream:cfg['backend_sha256']=hashlib.file_digest(stream,'sha256').hexdigest()
  cfg['host']=subprocess.run(['uname','-a'],capture_output=True,text=True).stdout
  cfg['gpu']=subprocess.run(['nvidia-smi','-q'],capture_output=True,text=True).stdout
  with urllib.request.urlopen(e.b.url+'/props') as response:cfg['backend_props']=s.blob(response.read())
 population=s.add('population',{'design':design,'config':cfg});roots=[]
 for name in design['projects']:
  project=Path(__file__).parent/'projects'/name;snapshot=s.snapshot(project);task=(project/'ASSIGNMENT.md').read_bytes().decode()
  for index in range(design['lineages_per_project']):
   cp=e.checkpoint(task,snapshot,cfg|{'seed':rng.randrange(2**31)},population)
   roots.append({'project':name,'lineage':index,'checkpoint':cp,**series(e,cp,design['handoffs_per_lineage'])})
 s.add('population_roots',{'roots':roots},population);print(json.dumps({'population':population,'roots':roots},indent=2))
if __name__=='__main__':main()
