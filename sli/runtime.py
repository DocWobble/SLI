"""Construct a small frozen offline userspace from installed OS tools and their ELF dependencies."""
import hashlib, json, os, platform, re, shutil, subprocess, sys
from pathlib import Path

def build(destination, test_packages=None):
    root=Path(destination).resolve(); root.mkdir(parents=True,exist_ok=True)
    paths=set()
    for name in ['sh','dash','bash','python3','ls','cat','mkdir','rm','cp','mv','chmod','find','sort','uniq','wc','head','tail','grep','sed','awk','diff','timeout','env','printf','touch','date','sleep','true','false','sha256sum','cut','tr','tee','xargs','tar','gzip','readlink','stat']:
        p=shutil.which(name)
        if p: paths.add(Path(p).resolve())
    for p in list(paths):
        result=subprocess.run(['ldd',str(p)],capture_output=True,text=True)
        for dependency in re.findall(r'(/[^\s()]+)',result.stdout):
            if Path(dependency).is_file(): paths.add(Path(dependency))
    stdlib=Path('/usr/lib')/('python'+str(sys.version_info.major)+'.'+str(sys.version_info.minor))
    for p in paths:
        target=root/str(p).lstrip('/'); target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,target)
    if stdlib.exists(): shutil.copytree(stdlib,root/str(stdlib).lstrip('/'),dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
    for name in ['bin','sbin']:
        p=root/name
        if not p.exists(): p.symlink_to('usr/'+name)
    # Preserve command aliases after dereferencing the selected executable.
    for name in ['sh','python3','awk']:
        p=shutil.which(name)
        if p:
            target=root/'usr/bin'/name
            if not target.exists(): target.symlink_to(str(Path(p).resolve()).removeprefix('/usr/bin/'))
    (root/'usr/bin/python').symlink_to('python3')
    if test_packages:
        source=Path(test_packages)
        target=root/'usr/lib/python3/dist-packages'; target.mkdir(parents=True,exist_ok=True)
        for item in source.iterdir():
            if item.name in ('pytest','_pytest','pluggy','packaging','iniconfig','pygments','py.py') or item.name.startswith(('pytest-','pluggy-','packaging-','iniconfig-','pygments-')):
                if item.is_dir(): shutil.copytree(item,target/item.name,ignore=shutil.ignore_patterns('__pycache__'))
                else: shutil.copy2(item,target/item.name)
    for name in ['work','tmp','proc','dev','home/agent','etc']: (root/name).mkdir(parents=True,exist_ok=True)
    (root/'etc/passwd').write_text('agent:x:1000:1000:Agent:/home/agent:/bin/sh\n')
    manifest={}
    for p in sorted(root.rglob('*')):
        if p.is_file(): manifest[str(p.relative_to(root))]=hashlib.sha256(p.read_bytes()).hexdigest()
        elif p.is_symlink(): manifest[str(p.relative_to(root))]={'symlink':os.readlink(p)}
    (root/'runtime-manifest.json').write_text(json.dumps({'files':manifest,'platform':platform.platform()},sort_keys=True))
    return hashlib.sha256((root/'runtime-manifest.json').read_bytes()).hexdigest()

def verify(root):
    root=Path(root); raw=(root/'runtime-manifest.json').read_bytes(); manifest=json.loads(raw)
    for name,value in manifest['files'].items():
        p=root/name
        if isinstance(value,dict):
            if not p.is_symlink() or os.readlink(p)!=value['symlink']: raise ValueError('Runtime symlink drift: '+name)
        elif hashlib.sha256(p.read_bytes()).hexdigest()!=value: raise ValueError('Runtime drift: '+name)
    return hashlib.sha256(raw).hexdigest()

def archive(store,root):
    import io, tarfile
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as tar: tar.add(root,arcname='runtime')
    return store.blob(stream.getvalue())
