"""Start the dedicated local inference backend. One resident weight set, one slot, no saved prompt cache."""
import argparse,json,os,subprocess,shutil
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('model');p.add_argument('--context',type=int,default=16384);p.add_argument('--port',type=int,default=8099);p.add_argument('--flash',choices=['on','off'],default='on');p.add_argument('--server',default=os.environ.get('SLI_SERVER') or shutil.which('llama-server') or '/home/director/llm-models/llamacpp/backends/b9967/linux-cuda-13-common_cpus-x64/build/bin/llama-server');a=p.parse_args()
 executable=Path(a.server).expanduser().resolve()
 if not executable.is_file():p.error('llama-server not found; pass --server or set SLI_SERVER')
 if not Path(a.model).expanduser().is_file():p.error('model file not found')
 env=os.environ.copy();env['LD_LIBRARY_PATH']=str(executable.parent)
 argv=[str(executable),'-m',str(Path(a.model).expanduser().resolve()),'--host','127.0.0.1','--port',str(a.port),'-ngl','99','-c',str(a.context),'-np','1','-fa',a.flash,'--cache-ram','0','--no-cache-idle-slots','--slots','--slot-save-path',str(Path('.slot-cache').resolve()),'--metrics','--no-context-shift']
 Path('.slot-cache').mkdir(exist_ok=True)
 print(json.dumps({'argv':argv,'LD_LIBRARY_PATH':env['LD_LIBRARY_PATH']}),flush=True)
 os.execve(executable,argv,env)
if __name__=='__main__':main()
