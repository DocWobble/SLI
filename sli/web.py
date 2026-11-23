import difflib, json, secrets, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .store import Store
from .backend import Llama
from .engine import Engine
from .analysis import events, measure, compare, discovery
from .interventions import edit, propose

def serve(root,url,port):
    secret=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def send(self,value,status=200,kind='application/json'):
            data=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
            self.send_response(status); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(data)))
            self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            if self.headers.get('Host') not in (f'127.0.0.1:{port}',f'localhost:{port}'): return self.send({'error':'Invalid host'},403)
            try:
                path=urllib.parse.urlsplit(self.path); q=urllib.parse.parse_qs(path.query); s=Store(root)
                if path.path=='/': return self.send((Path(__file__).with_name('index.html').read_text().replace('__TOKEN__',secret)).encode(),kind='text/html; charset=utf-8')
                if path.path=='/api/records': return self.send([dict(r)|{'body':json.loads(r['body'])} for r in s.db.execute('SELECT * FROM records ORDER BY rowid')])
                if path.path=='/api/status':
                    import subprocess
                    exists=s.db.execute("SELECT 1 FROM sqlite_master WHERE name='usage'").fetchone()
                    return self.send({'gpu':subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,power.draw,temperature.gpu','--format=csv,noheader'],capture_output=True,text=True).stdout,'usage':[dict(r) for r in s.db.execute('SELECT * FROM usage')] if exists else [],'controls':[dict(r) for r in s.db.execute('SELECT * FROM controls')], 'shared_groups':[dict(r) for r in s.db.execute('SELECT * FROM shared_groups')] if s.db.execute("SELECT 1 FROM sqlite_master WHERE name='shared_groups'").fetchone() else []})
                if path.path=='/api/jobs': return self.send([dict(r) for r in s.db.execute('SELECT * FROM jobs ORDER BY priority DESC,rowid')])
                if path.path=='/api/events': return self.send(events(s,q['run'][0]))
                if path.path=='/api/blob': return self.send(s.read(q['id'][0]),kind='application/octet-stream')
                if path.path=='/api/search': return self.send([dict(r) for r in s.db.execute('SELECT * FROM search WHERE search MATCH ?',(q['q'][0],))])
                if path.path=='/api/exact':
                    from .search import exact
                    return self.send(exact(s,q['q'][0]))
                if path.path=='/api/semantic':
                    from .search import semantic
                    return self.send(semantic(s,q['q'][0]))
                if path.path=='/api/token-search':
                    from .search import token_search
                    return self.send(token_search(s,json.loads(q['q'][0])))
                if path.path=='/api/history':
                    from .search import pattern_history
                    return self.send(pattern_history(s,q['checkpoint'][0],q['q'][0]))
                if path.path=='/api/features': return self.send(discovery(s))
                if path.path=='/api/recurrence':
                    from .recurrence import candidates
                    return self.send(candidates(s,limit=max(1,min(100,int(q.get('limit',['40'])[0])))))
                if path.path=='/api/fuzzy':
                    from .fuzzy import candidates
                    return self.send(candidates(s,limit=max(1,min(100,int(q.get('limit',['40'])[0]))),
                               threshold=float(q.get('threshold',['0.62'])[0])))
                self.send({'error':'not found'},404)
            except Exception as e: self.send({'error':str(e)},400)
        def do_POST(self):
            try:
                if self.headers.get('X-SLI-Token')!=secret: return self.send({'error':'Invalid control token'},403)
                if self.headers.get('Origin') not in (None,f'http://127.0.0.1:{port}',f'http://localhost:{port}'): return self.send({'error':'Invalid origin'},403)
                n=int(self.headers.get('Content-Length','0'))
                if n>2**20: raise ValueError('Request too large')
                data=json.loads(self.rfile.read(n)); s=Store(root); b=Llama(url); e=Engine(s,b)
                if self.path=='/api/branch': result=e.branch(**data)
                elif self.path=='/api/enqueue': result=e.enqueue(**data)
                elif self.path=='/api/series':
                    from .scheduling import series
                    result=series(e,**data)
                elif self.path=='/api/start':
                    import subprocess,sys
                    log=open(s.root/'worker.log','ab')
                    process=subprocess.Popen([sys.executable,'-m','sli.cli','--store',str(s.root),'--url',url,'worker'],stdout=log,stderr=log,start_new_session=True)
                    log.close(); result={'pid':process.pid}
                elif self.path=='/api/export':
                    import subprocess,sys,uuid
                    out=s.root/('export-'+uuid.uuid4().hex+'.tar.gz')
                    done=subprocess.run([sys.executable,'-m','sli.cli','--store',str(s.root),'export',data['id'],str(out)],capture_output=True,text=True,check=True)
                    result=json.loads(done.stdout)
                elif self.path=='/api/adaptive':
                    import subprocess,sys,uuid
                    spec=s.root/('adaptive-'+uuid.uuid4().hex+'.json');spec.write_text(json.dumps(data))
                    log=open(s.root/'adaptive.log','ab')
                    process=subprocess.Popen([sys.executable,'-m','sli.cli','--store',str(s.root),'--url',url,'adaptive',str(spec)],stdout=log,stderr=log,start_new_session=True)
                    log.close();result={'pid':process.pid,'spec':str(spec)}
                elif self.path=='/api/input':
                    from .interventions import full_input
                    result=full_input(s,data['checkpoint'],b)
                elif self.path=='/api/tokens': result=b.tokenize(data['text'],True)
                elif self.path=='/api/edit':
                    if any(op['unit']=='input_token' for op in data['operations']):
                        from .interventions import raw_branch
                        return self.send(raw_branch(e,data['checkpoint'],data['operations'],data.get('seed')))
                    cp=s.get(data['checkpoint'])['body']; source=s.read(cp['inherited']).decode()
                    value,history=edit(source,data['operations'],b)
                    result=e.branch(data['checkpoint'],'manual',value,seed=data.get('seed'))
                    s.add('intervention',{'source':cp['inherited'],'history':history,'before_tokens':b.tokenize(source,True),'after_tokens':b.tokenize(value,True)},result)
                elif self.path=='/api/measure': result=measure(s,**data)
                elif self.path=='/api/compare': result=compare(s,data['groups'])
                elif self.path=='/api/propose': result=propose(**data)
                elif self.path=='/api/priority':
                    s.db.execute('UPDATE jobs SET priority=? WHERE id=?',(int(data['priority']),data['id'])); s.db.commit(); result=True
                elif self.path=='/api/retry':
                    s.db.execute("UPDATE jobs SET status='queued',error=NULL WHERE id=? AND status='failed'",(data['id'],)); s.db.commit(); result=True
                elif self.path=='/api/control':
                    s.db.execute('INSERT OR REPLACE INTO controls VALUES(?,?)',('pause','1' if data['pause'] else '0')); s.db.commit(); result=True
                elif self.path=='/api/compare-records':
                    def material(identity):
                        record=s.get(identity);body=record['body'];parts=[]
                        if record['kind']=='run':
                            for event in events(s,identity):
                                if event['kind']=='inference_output':parts.append(s.read(event['body']['text']).decode())
                        for key in ('inherited','handoff'):
                            if body.get(key):parts.append(s.read(body[key]).decode())
                        files=json.loads(s.read(body['snapshot'])) if body.get('snapshot') else {}
                        return record,'\n'.join(parts),files
                    a,at,af=material(data['a']);b_record,bt,bf=material(data['b'])
                    result={'a':a,'b':b_record,'text_diff':''.join(difflib.unified_diff(at.splitlines(True),bt.splitlines(True),fromfile=data['a'],tofile=data['b'])),
                        'files_changed':{name:{'a':af.get(name),'b':bf.get(name)} for name in sorted(set(af)|set(bf)) if af.get(name)!=bf.get(name)}}
                elif self.path=='/api/diff': result=''.join(difflib.unified_diff(data['a'].splitlines(True),data['b'].splitlines(True)))
                else: raise ValueError('Unknown operation')
                self.send(result)
            except Exception as ex: self.send({'error':str(ex)},400)
        def log_message(self,*args): pass
    print(f'SLI investigation UI: http://127.0.0.1:{port}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
