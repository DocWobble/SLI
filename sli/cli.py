import argparse, hashlib, json, os, subprocess, sys, tarfile
from pathlib import Path
from .store import Store, packed
from .backend import Llama
from .engine import Engine

def main():
    p=argparse.ArgumentParser(description='SLI local experimental instrument')
    p.add_argument('--store',default='data'); p.add_argument('--url',default='http://127.0.0.1:8099')
    sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('adaptive'); a.add_argument('spec'); a.add_argument('--campaign')
    a=sub.add_parser('restore-code'); a.add_argument('checkpoint'); a.add_argument('destination')
    a=sub.add_parser('runtime'); a.add_argument('path'); a.add_argument('--test-packages')
    a=sub.add_parser('init'); a.add_argument('project'); a.add_argument('task'); a.add_argument('config'); a.add_argument('--seed',type=int)
    a=sub.add_parser('series'); a.add_argument('checkpoint'); a.add_argument('--handoffs',type=int,default=12); a.add_argument('--priority',type=int,default=0)
    a=sub.add_parser('shared-pop'); a.add_argument('project'); a.add_argument('tasks'); a.add_argument('config'); a.add_argument('--rounds',type=int,default=4); a.add_argument('--priority',type=int,default=0); a.add_argument('--seed',type=int,default=3917)
    a=sub.add_parser('enqueue'); a.add_argument('checkpoint'); a.add_argument('--priority',type=int,default=0)
    a=sub.add_parser('worker'); a.add_argument('--once',action='store_true')
    a=sub.add_parser('lineage'); a.add_argument('checkpoint'); a.add_argument('--handoffs',type=int,default=12)
    a=sub.add_parser('branch'); a.add_argument('checkpoint'); a.add_argument('--kind',choices=['original','none','neutral','manual','donor'],default='original'); a.add_argument('--text-file'); a.add_argument('--donor'); a.add_argument('--workspace-donor'); a.add_argument('--seed',type=int)
    a=sub.add_parser('show'); a.add_argument('id')
    a=sub.add_parser('search'); a.add_argument('query')
    a=sub.add_parser('input'); a.add_argument('checkpoint')
    a=sub.add_parser('tokens'); a.add_argument('file')
    a=sub.add_parser('edit'); a.add_argument('checkpoint'); a.add_argument('operations'); a.add_argument('--seed',type=int)
    a=sub.add_parser('measure'); a.add_argument('run'); a.add_argument('spec')
    a=sub.add_parser('compare'); a.add_argument('groups')
    a=sub.add_parser('export'); a.add_argument('id'); a.add_argument('output')
    a=sub.add_parser('serve'); a.add_argument('--port',type=int,default=8787)
    sub.add_parser('verify'); sub.add_parser('features'); a=sub.add_parser('recurrence'); a.add_argument('--limit',type=int,default=40); a=sub.add_parser('fuzzy'); a.add_argument('--limit',type=int,default=40); a.add_argument('--threshold',type=float,default=0.62); a.add_argument('--encoder-path'); sub.add_parser('pause'); sub.add_parser('resume')
    args=p.parse_args(); s=Store(args.store); b=Llama(args.url); e=Engine(s,b); result=None
    if args.cmd=='adaptive':
        from .adaptive import run
        result=run(e,json.loads(Path(args.spec).read_text()),args.campaign)
    elif args.cmd=='restore-code':
        destination=Path(args.destination).resolve()/'sli';destination.mkdir(parents=True,exist_ok=False)
        cp=s.get(args.checkpoint)['body']
        for name,h in cp['protocol']['sources'].items():
            if Path(name).name!=name: raise ValueError('Invalid source path')
            (destination/name).write_bytes(s.read(h))
        result={'directory':str(destination.parent),'command':'python3 -m sli.cli --store '+str(s.root)+' worker'}
    elif args.cmd=='runtime':
        from .runtime import build
        result=build(args.path,args.test_packages)
    elif args.cmd=='init':
        config=json.loads(Path(args.config).read_text())
        if args.seed is not None: config['seed']=args.seed
        from .runtime import verify
        config['provenance_source_store']=str(s.root)
        config['runtime_hash']=verify(config['runtime'])
        from .runtime import archive
        config['runtime_archive']=archive(s,config['runtime'])
        model=Path(config['model']); config['model_sha256']=hashlib.file_digest(model.open('rb'),'sha256').hexdigest()
        config['backend_sha256']=hashlib.file_digest(open(config['server'],'rb'),'sha256').hexdigest()
        config['host']=subprocess.run(['uname','-a'],capture_output=True,text=True).stdout
        config['gpu']=subprocess.run(['nvidia-smi','-q'],capture_output=True,text=True).stdout
        import urllib.request
        with urllib.request.urlopen(b.url+'/props') as r: config['backend_props']=s.blob(r.read())
        result=e.checkpoint(Path(args.task).read_bytes().decode(),s.snapshot(args.project),config)
    elif args.cmd=='series':
        from .scheduling import series
        result=series(e,args.checkpoint,args.handoffs,args.priority)
    elif args.cmd=='shared-pop':
        from .shared import create
        project=Path(args.project)
        names=json.loads(Path(args.tasks).read_text())
        if not isinstance(names,list) or not names: raise ValueError('Tasks file must contain a nonempty JSON list of workspace-relative assignment filenames')
        tasks=[]
        for name in names:
            task=(project/name).resolve()
            if not task.is_relative_to(project.resolve()) or not task.is_file(): raise ValueError('Invalid shared task path')
            tasks.append(task.read_bytes().decode('utf-8'))
        config=json.loads(Path(args.config).read_text())
        # Accept an ordinary primary config as well as one already pinned by init.
        if not {'model_sha256','backend_sha256','backend_props','runtime_hash','runtime_archive'} <= set(config):
            from .runtime import verify,archive
            import urllib.request
            config['provenance_source_store']=str(s.root)
            config['runtime_hash']=verify(config['runtime'])
            config['runtime_archive']=archive(s,config['runtime'])
            with open(config['model'],'rb') as stream:
                config['model_sha256']=hashlib.file_digest(stream,'sha256').hexdigest()
            with open(config['server'],'rb') as stream:
                config['backend_sha256']=hashlib.file_digest(stream,'sha256').hexdigest()
            config['host']=subprocess.run(['uname','-a'],capture_output=True,text=True).stdout
            config['gpu']=subprocess.run(['nvidia-smi','-q'],capture_output=True,text=True).stdout
            with urllib.request.urlopen(b.url+'/props') as response:
                config['backend_props']=s.blob(response.read())
        result=create(e,tasks,s.snapshot(project),config,rounds=args.rounds,priority=args.priority,seed=args.seed)
    elif args.cmd=='enqueue': result=e.enqueue(args.checkpoint,args.priority)
    elif args.cmd=='worker': e.worker(args.once)
    elif args.cmd=='lineage':
        checkpoint=args.checkpoint; chain=[]
        for _ in range(args.handoffs+1):
            job=e.enqueue(checkpoint); e.worker(True)
            row=s.db.execute('SELECT * FROM jobs WHERE id=?',(job,)).fetchone()
            if row['status']!='done': raise RuntimeError(dict(row))
            r=s.db.execute("SELECT id,body FROM records WHERE parent=? AND kind='result'",(row['run'],)).fetchone(); body=json.loads(r['body'])
            chain.append({'checkpoint':checkpoint,'run':row['run'],'result':r['id']})
            if len(chain)<=args.handoffs:
                cp=s.get(checkpoint)['body']; config=cp['config']|{'seed':cp['config']['seed']+1009}
                checkpoint=e.checkpoint(cp['task'],body['snapshot'],config,r['id'],body['handoff'],generation=cp['generation']+1)
        result=chain
    elif args.cmd=='branch': result=e.branch(args.checkpoint,args.kind,Path(args.text_file).read_bytes().decode() if args.text_file else None,args.donor,args.seed,args.workspace_donor)
    elif args.cmd=='show':
        from .analysis import events
        result={'record':s.get(args.id),'events':events(s,args.id)}
    elif args.cmd=='search': result=[dict(r) for r in s.db.execute('SELECT * FROM search WHERE search MATCH ?',(args.query,))]
    elif args.cmd=='input':
        from .interventions import full_input
        result=full_input(s,args.checkpoint,b)
    elif args.cmd=='tokens': result=b.tokenize(Path(args.file).read_bytes().decode(),True)
    elif args.cmd=='edit':
        from .interventions import edit,raw_branch
        operations=json.loads(Path(args.operations).read_text())
        if any(op['unit']=='input_token' for op in operations):
            print(json.dumps(raw_branch(e,args.checkpoint,operations,args.seed))); return
        cp=s.get(args.checkpoint)['body']; source=s.read(cp['inherited']).decode()
        value,history=edit(source,json.loads(Path(args.operations).read_text()),b)
        result=e.branch(args.checkpoint,'manual',value,seed=args.seed)
        s.add('intervention',{'source':cp['inherited'],'history':history,'before_tokens':b.tokenize(source,True),'after_tokens':b.tokenize(value,True)},result)
    elif args.cmd=='measure':
        from .analysis import measure
        result=measure(s,args.run,json.loads(Path(args.spec).read_text()))
    elif args.cmd=='compare':
        from .analysis import compare
        result=compare(s,json.loads(Path(args.groups).read_text()))
    elif args.cmd=='features':
        from .analysis import discovery
        result=discovery(s)
    elif args.cmd=='recurrence':
        from .recurrence import candidates
        result=candidates(s,limit=args.limit)
    elif args.cmd=='fuzzy':
        from .fuzzy import candidates
        result=candidates(s,limit=args.limit,threshold=args.threshold,encoder_path=args.encoder_path)
    elif args.cmd in ('pause','resume'):
        s.db.execute('INSERT OR REPLACE INTO controls VALUES(?,?)',('pause','1' if args.cmd=='pause' else '0')); s.db.commit()
    elif args.cmd=='verify': result=s.verify()
    elif args.cmd=='export':
        s.get(args.id); s.verify(); s.db.execute('PRAGMA wal_checkpoint(FULL)')
        # Include all records to avoid silently omitting a donor or a measurement dependency.
        with tarfile.open(args.output,'w:gz') as archive:
            with __import__('tempfile').TemporaryDirectory() as temp:
                target=__import__('sqlite3').connect(str(Path(temp)/'record.sqlite')); s.db.backup(target); target.close()
                archive.add(Path(temp)/'record.sqlite',arcname='record.sqlite')
            archive.add(s.root/'objects',arcname='objects',filter=lambda info: info if info.isdir() or (len(Path(info.name).name)==64 and all(c in '0123456789abcdef' for c in Path(info.name).name)) else None)
            archive.add(Path(__file__).parent,arcname='instrument/sli',filter=lambda info: None if '__pycache__' in info.name else info)
            for name in ['pyproject.toml','README.md','ACCEPTANCE.md','BENCHMARKS.md','start_model.py','benchmark.py','prepare_population.py']:
                source=Path(__file__).parent.parent/name
                if source.exists(): archive.add(source,arcname='instrument/'+name)
            manifest=packed({'focus':args.id,'format':'sli-evidence-v1','scope':'complete store','source_code_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.glob('*.py')}})
            import io,tarfile as tf
            info=tf.TarInfo('export.json'); info.size=len(manifest); archive.addfile(info,io.BytesIO(manifest))
        result={'archive':args.output,'sha256':hashlib.file_digest(open(args.output,'rb'),'sha256').hexdigest()}
    elif args.cmd=='serve':
        from .web import serve
        serve(s.root,args.url,args.port)
    if result is not None: print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
