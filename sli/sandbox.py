import os, signal, subprocess, resource, tempfile, time
from pathlib import Path

def command(work, script, timeout=60, runtime=None, spool=None):
    argv=['bwrap','--unshare-all','--die-with-parent','--new-session','--clearenv']
    if runtime:
        argv+=['--ro-bind',str(Path(runtime).resolve()),'/']
    for p in ([] if runtime else ['/usr','/lib','/lib64']): 
        if Path(p).exists(): argv+=['--ro-bind',p,p]
    if not runtime: argv+=['--symlink','usr/bin','/bin']
    argv+=['--proc','/proc','--dev','/dev',
           '--tmpfs','/tmp','--dir','/home/agent','--setenv','HOME','/home/agent',
           '--setenv','PATH','/usr/bin:/bin','--setenv','LANG','C.UTF-8',
           '--bind',str(Path(work).resolve()),'/work','--chdir','/work','/bin/bash','-o','pipefail','-c',script]
    # RLIMIT_NPROC is per real UID, including host threads. Reserve a bounded
    # increment over the observed host count rather than rejecting namespaces.
    user_tasks=0
    for entry in Path('/proc').iterdir():
        try:
            if entry.name.isdigit() and entry.stat().st_uid==os.getuid():
                user_tasks+=len(list((entry/'task').iterdir()))
        except (FileNotFoundError,PermissionError): pass
    process_limit=user_tasks+64
    def limits():
        resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3))
        resource.setrlimit(resource.RLIMIT_FSIZE,(32*1024**2,32*1024**2))
        resource.setrlimit(resource.RLIMIT_CPU,(timeout,timeout))
        resource.setrlimit(resource.RLIMIT_NOFILE,(128,128))
        resource.setrlimit(resource.RLIMIT_NPROC,(process_limit,process_limit))
    with (open(str(spool)+'.stdout','w+b') if spool else tempfile.TemporaryFile()) as stdout, (open(str(spool)+'.stderr','w+b') if spool else tempfile.TemporaryFile()) as stderr:
        timed_out=False; started=time.time_ns()
        with subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True,preexec_fn=limits) as p:
            try: p.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out=True; os.killpg(p.pid,signal.SIGKILL); p.wait()
        stdout.seek(0); stderr.seek(0)
        return {'code':p.returncode,'stdout':stdout.read(),'stderr':stderr.read(),'timeout':timed_out,'sandbox_argv':argv,'started_ns':started,'ended_ns':time.time_ns(),'process_limit':process_limit}
