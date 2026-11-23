"""Run saved procedures using their archived controller source without replacing the working checkout."""
import hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
from .store import packed

def restore(store,checkpoint):
    sources=store.get(checkpoint)['body']['protocol']['sources'];digest=hashlib.sha256(packed(sources)).hexdigest()
    base=store.root/'.controllers';base.mkdir(exist_ok=True);destination=base/digest
    if not destination.exists():
        with tempfile.TemporaryDirectory(dir=base) as temporary:
            package=Path(temporary)/'sli';package.mkdir()
            for name,h in sources.items():
                if Path(name).name!=name:raise ValueError('Unsafe controller source path')
                (package/name).write_bytes(store.read(h))
            try:os.rename(temporary,destination)
            except FileExistsError:pass
    for name,h in sources.items():
        if (destination/'sli'/name).read_bytes()!=store.read(h):raise ValueError('Archived controller cache integrity failure')
    return destination,digest

def execute(engine,checkpoint,run):
    from . import SOURCE_FILES
    cp=engine.s.get(checkpoint)['body'];sources=cp.get('protocol',{}).get('sources',{})
    if not sources or all(SOURCE_FILES.get(name)==engine.s.read(h) for name,h in sources.items()):return engine.execute(checkpoint,run)
    engine.b.validate(cp['config'],engine.s)
    validations=[(list(key),value) for key,value in getattr(engine.b,'_hash_cache',{}).items()]
    directory,digest=restore(engine.s,checkpoint)
    engine.s.event(run,'controller_dispatch',{'source_digest':digest,'checkpoint':checkpoint,'python':sys.version,'validated_artifacts':validations})
    script='import json,sys;from sli.store import Store;from sli.backend import Llama;from sli.engine import Engine;s=Store(sys.argv[1]);b=Llama(sys.argv[2]);b._hash_cache={tuple(k):v for k,v in json.loads(sys.argv[5])};print(json.dumps(Engine(s,b).execute(sys.argv[3],sys.argv[4])))'
    env=os.environ.copy();env['PYTHONPATH']=str(directory)
    result=subprocess.run([sys.executable,'-c',script,str(engine.s.root),engine.b.url,checkpoint,run,json.dumps(validations)],cwd=directory,env=env,capture_output=True,text=True)
    if result.returncode:raise RuntimeError('Pinned controller failed: '+result.stderr)
    return tuple(json.loads(result.stdout.splitlines()[-1]))
