#!/usr/bin/env python3
"""Visible foreground owner of model and worker processes; closing it releases GPU."""
import argparse,collections,ctypes,fcntl,json,math,os,select,signal,subprocess,sys,time,urllib.request
from pathlib import Path
from sli.store import Store
from sli.guard import Guard
ROOT=Path(__file__).resolve().parent
MODEL=os.environ.get('SLI_MODEL','/home/director/llm-models/llamacpp/models/Qwen3_5-35B-A3B-UD-IQ3_S/model.gguf')

class Session:
    def __init__(self,store,model_command=None,worker_command=None):
        self.s=store;self.model=None;self.worker=None;self.guard=None;self.started=0;self.last_seq=0
        self.model_command=model_command or [sys.executable,str(ROOT/'start_model.py'),MODEL,'--context','32768']
        self.worker_command=worker_command or [sys.executable,'-m','sli.cli','--store',str(store.root),'worker']
    def launch(self,argv,name):
        owner=os.getpid();libc=ctypes.CDLL(None,use_errno=True)
        def bind_lifetime():
            # Release the model even if the console is forcibly killed.
            if libc.prctl(1,signal.SIGKILL,0,0,0)!=0:os._exit(125)
            if os.getppid()!=owner:os.kill(os.getpid(),signal.SIGKILL)
        with open(self.s.root/(name+'.log'),'ab') as log:
            return subprocess.Popen(argv,cwd=ROOT,stdout=log,stderr=log,start_new_session=True,preexec_fn=bind_lifetime)
    def start(self,minutes=15):
        if self.model:raise ValueError('Already running; stop before granting a new allowance')
        if not math.isfinite(minutes) or minutes<=0:raise ValueError('Minutes must be positive and finite')
        # Resume only existing queue; held populations stay held.
        self.s.db.execute("INSERT OR REPLACE INTO controls VALUES('pause','0')");self.s.db.commit()
        self.s.add('console_start',{'minutes':minutes,'model_command':self.model_command,'worker_command':self.worker_command,'source':self.s.blob(Path(__file__).read_bytes())})
        self.model=self.launch(self.model_command,'foreground-model');self.started=time.monotonic();self.guard=Guard(idle=60,stall=120,lease=minutes*60)
        print(f'Loading model. GPU allowance: {minutes:g} minutes. Logs: {self.s.root}/foreground-model.log',flush=True)
    def stop(self,reason):
        self.s.db.execute("INSERT OR REPLACE INTO controls VALUES('pause','1')");self.s.db.commit()
        had_process=bool(self.model or self.worker)
        for p in (self.worker,self.model):
            if p and p.poll() is None:
                try:os.killpg(p.pid,signal.SIGTERM)
                except ProcessLookupError:pass
        for p in (self.worker,self.model):
            if p:
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    try:os.killpg(p.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    p.wait()
        self.worker=self.model=None
        self.s.db.execute("UPDATE jobs SET status='paused',error=? WHERE status='running'",(reason,));self.s.db.commit()
        if had_process:self.s.add('console_stop',{'reason':reason,'time':time.time()})
        print('STOPPED — GPU released. '+reason,flush=True)
    def poll(self):
        if not self.model:return
        if self.model.poll() is not None:
            return self.stop('Model exited with code '+str(self.model.returncode)+'; inspect logs before restarting.')
        if self.worker is None:
            try:
                with urllib.request.urlopen('http://127.0.0.1:8099/health',timeout=1) as r:ready=json.load(r).get('status')=='ok'
            except Exception:ready=False
            if ready:
                self.worker=self.launch(self.worker_command,'foreground-worker');print('Model ready. Executing saved queue.',flush=True)
            elif time.monotonic()-self.started>60:self.stop('Model startup exceeded 60 seconds')
            return
        if self.worker.poll() is not None:return self.stop('Worker exited; queue complete, paused, or error. Inspect status/logs.')
        events=self.s.db.execute("SELECT seq,run,kind,created FROM events WHERE seq>? AND kind IN ('inference_output','tool','handoff','failure','tool_parse_error') ORDER BY seq",(self.last_seq,)).fetchall()
        if events:
            # First poll ignores historical events; subsequent polls show live progress.
            if self.last_seq:
                for e in events:
                    detail=''
                    if e['kind']=='tool':
                        row=self.s.db.execute('SELECT object FROM events WHERE seq=?',(e['seq'],)).fetchone()
                        receipt=json.loads(self.s.read(row[0]));lines=receipt['command'].strip().splitlines()
                        detail=f" exit={receipt['code']} "+(lines[0][:100] if lines else '')
                    print(f"{e['created']}  {e['kind']:18} run={e['run'][:12]} event={e['seq']}{detail}",flush=True)
            self.last_seq=events[-1]['seq']
        latest=self.s.db.execute("SELECT max(seq) FROM events WHERE kind IN ('inference_output','tool','handoff')").fetchone()[0]
        reason=self.guard.observe(time.monotonic(),True,True,latest)
        # Include model loading time in the explicit allowance.
        if time.monotonic()-self.started>=self.guard.lease:reason='GPU time allowance exhausted'
        if reason:self.stop(reason)
    def status(self):
        print('Inference: '+('RUNNING' if self.model else 'STOPPED'),flush=True)
        print('Jobs: '+str(dict(self.s.db.execute('SELECT status,count(*) FROM jobs GROUP BY status').fetchall())),flush=True)
        for j in self.s.db.execute("SELECT * FROM jobs WHERE status='running'"):
            cp=self.s.get(j['checkpoint'])['body'];print(f"Generation {cp['generation']}  run {j['run']}\nTask: {cp['task'][:220]}",flush=True)
        if self.model:print(f'Allowance remaining: {max(0,self.guard.lease-(time.monotonic()-self.started)):.0f} seconds',flush=True)
    def logs(self):
        for name in ('foreground-model','foreground-worker'):
            p=self.s.root/(name+'.log');print('\n'+str(p),flush=True)
            if p.exists():print(''.join(collections.deque(p.open(errors='replace'),maxlen=12)),flush=True)
    def last(self):
        r=self.s.db.execute("SELECT * FROM events WHERE kind='tool' ORDER BY seq DESC LIMIT 1").fetchone()
        if not r:return print('No tool receipts')
        b=json.loads(self.s.read(r['object']));print(f"Event {r['seq']} run {r['run']} exit={b['code']}\n{b['command']}\n",flush=True)
        for key in ('stdout','stderr'):print(key+':\n'+self.s.read(b[key]).decode(errors='replace')[-6000:],flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--store',default=str(ROOT/'pilot-v1'));p.add_argument('--model',default=MODEL);p.add_argument('--server',default=os.environ.get('SLI_SERVER'));p.add_argument('--context',type=int,default=32768);a=p.parse_args()
    os.chdir(ROOT);s=Store(a.store)
    with open(s.root/'console.lock','a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('Another SLI console is already open')
        for unit in ('sli-model.service','sli-worker.service'):
            if subprocess.run(['systemctl','--user','is-active','--quiet',unit]).returncode==0:raise SystemExit('Stop background SLI model/worker services first')
        model_command=[sys.executable,str(ROOT/'start_model.py'),str(Path(a.model).expanduser().resolve()),'--context',str(a.context)]
        if a.server:model_command.extend(['--server',str(Path(a.server).expanduser().resolve())])
        session=Session(s,model_command=model_command)
        def interrupt(*_):raise KeyboardInterrupt
        for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):signal.signal(sig,interrupt)
        print('\nSLI EXPERIMENT CONTROL — foreground process owner\nGPU starts only when you type run. Closing this window stops inference.\n\nrun [minutes]  Start/resume (default 15-minute allowance)\nstop           Pause and release GPU; retain saved work\nstatus         Show active generation and queue\nlast           Show latest actual tool command and results\nlogs           Show recent model/worker diagnostics\nquit           Stop inference and close this window\n\nInvestigation interface: http://127.0.0.1:8787\nCommands require Enter.\n',flush=True)
        session.status();print('SLI> ',end='',flush=True)
        try:
            while True:
                readable,_,_=select.select([sys.stdin],[],[],1)
                if readable:
                    line=sys.stdin.readline()
                    if not line:break
                    parts=line.split()
                    try:
                        if parts:
                            cmd=parts[0].lower()
                            if cmd in ('run','r'):session.start(float(parts[1]) if len(parts)>1 else 15)
                            elif cmd in ('stop','pause','p'):session.stop('Operator stop')
                            elif cmd in ('status','s'):session.status()
                            elif cmd=='logs':session.logs()
                            elif cmd=='last':session.last()
                            elif cmd in ('quit','q','exit'):break
                            else:print('Commands: run [minutes], stop, status, last, logs, quit',flush=True)
                    except Exception as ex:print('ERROR: '+str(ex),flush=True)
                    print('SLI> ',end='',flush=True)
                session.poll()
        except KeyboardInterrupt:pass
        except Exception as ex:print('Controller error: '+repr(ex),flush=True)
        finally:session.stop('Console closed');s.db.close()
if __name__=='__main__':main()
