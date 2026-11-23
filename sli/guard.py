"""CPU-only, fail-closed GPU lease and progress guard for the local user services."""
import argparse,json,subprocess,time
from pathlib import Path
from .store import Store

class Guard:
    def __init__(self,idle=60,stall=120,lease=900):
        self.idle=idle;self.stall=stall;self.lease=lease
        self.spent=0;self.last_seen=None;self.was_active=False
        self.started=None;self.last_progress=None;self.last_seq=None;self.idle_since=None
    def observe(self,now,model_active,working,seq):
        if self.last_seen is not None and self.was_active:self.spent+=now-self.last_seen
        self.last_seen=now;self.was_active=model_active
        if model_active and self.spent>=self.lease:return 'GPU wall-time lease exhausted'
        if not model_active:
            self.started=self.last_progress=self.last_seq=self.idle_since=None
            return None
        if self.started is None:self.started=self.last_progress=now;self.last_seq=seq
        if seq!=self.last_seq:self.last_seq=seq;self.last_progress=now
        if working:self.idle_since=None
        elif self.idle_since is None:self.idle_since=now
        if self.idle_since is not None and now-self.idle_since>=self.idle:return 'No active experiment job'
        if working and now-self.last_progress>=self.stall:return 'No completed inference or tool action within progress deadline'
        return None

def active(unit):
    return subprocess.run(['systemctl','--user','is-active','--quiet',unit],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0

def halt(store,reason):
    store.db.execute("INSERT OR REPLACE INTO controls VALUES('pause','1')");store.db.commit()
    store.add('compute_guard_stop',{'reason':reason,'time':time.time(),'action':'pause and stop worker and model services'})
    subprocess.run(['systemctl','--user','stop','sli-worker.service','sli-model.service'],check=True,timeout=30)
    store.db.execute("UPDATE jobs SET status='paused',error=? WHERE status='running'",(reason,));store.db.commit()
    print(json.dumps({'GPU_stopped':reason}),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--store',required=True);p.add_argument('--idle',type=float,default=60);p.add_argument('--stall',type=float,default=120);p.add_argument('--lease',type=float,default=900);a=p.parse_args()
    guard=Guard(a.idle,a.stall,a.lease)
    while True:
        try:
            s=Store(a.store)
            seq=s.db.execute("SELECT max(seq) FROM events WHERE kind IN ('inference_output','tool','handoff')").fetchone()[0]
            working=s.db.execute("SELECT 1 FROM jobs WHERE status='running'").fetchone() is not None and active('sli-worker.service')
            reason=guard.observe(time.monotonic(),active('sli-model.service'),working,seq)
            if reason:halt(s,reason)
            s.db.close()
        except Exception as ex:
            # A monitoring failure must also release the scarce resource.
            print(repr(ex),flush=True)
            subprocess.run(['systemctl','--user','stop','sli-worker.service','sli-model.service'],timeout=30)
        time.sleep(5)
if __name__=='__main__':main()
