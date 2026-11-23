#!/usr/bin/env python3
"""Create a verifiable local backup without model weights or disposable caches."""
import argparse,datetime,hashlib,io,json,os,sqlite3,subprocess,tarfile,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SKIP={'.runtime-build','__pycache__','.slot-cache','.controllers'}
WEIGHTS={'.gguf','.safetensors','.pt','.pth'}

def digest(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def backup(destination):
    destination=Path(destination).resolve();destination.mkdir(parents=True,exist_ok=True)
    if destination==ROOT or ROOT in destination.parents:raise ValueError('Backup destination must be outside the project')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    output=destination/f'sli-backup-{stamp}.tar.gz';manifest={'format':'sli-workstation-backup-v1','created_utc':stamp,'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'excluded':sorted(SKIP|WEIGHTS|{'*-wal','*-shm','*.lock'}),'files':{},'databases':{}}
    with tempfile.TemporaryDirectory() as temporary,tarfile.open(output,'w:gz',compresslevel=3,dereference=False) as archive:
        for directory,dirs,files in os.walk(ROOT,followlinks=False):
            dirs[:]=sorted(d for d in dirs if d not in SKIP)
            for name in list(dirs):
                path=Path(directory)/name
                if path.is_symlink():
                    archive.add(path,arcname='sli/'+str(path.relative_to(ROOT)),recursive=False);dirs.remove(name)
            for name in sorted(files):
                path=Path(directory)/name;relative=str(path.relative_to(ROOT))
                if path.suffix in WEIGHTS or name.endswith(('-wal','-shm','.lock','.part')):continue
                material=path
                if name=='record.sqlite':
                    material=Path(temporary)/(hashlib.sha256(relative.encode()).hexdigest()+'.sqlite')
                    source=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);target=sqlite3.connect(material)
                    source.backup(target);check=target.execute('PRAGMA integrity_check').fetchone()[0]
                    if check!='ok':raise ValueError(relative+': '+check)
                    count=target.execute('select count(*) from records').fetchone()[0]
                    target.close();source.close();manifest['databases'][relative]={'integrity':check,'records':count,'method':'SQLite online backup'}
                if path.is_symlink():manifest['files'][relative]={'symlink':os.readlink(path)}
                else:manifest['files'][relative]={'sha256':digest(material),'bytes':material.stat().st_size}
                archive.add(material,arcname='sli/'+relative,recursive=False)
        payload=json.dumps(manifest,sort_keys=True,indent=2).encode();info=tarfile.TarInfo('backup-manifest.json');info.size=len(payload);archive.addfile(info,io.BytesIO(payload))
    checksum=digest(output);sidecar=Path(str(output)+'.sha256');sidecar.write_text(checksum+'  '+output.name+'\n')
    receipt={'archive':str(output),'sha256':checksum,'bytes':output.stat().st_size,'commit':manifest['commit'],'databases':manifest['databases'],'files':len(manifest['files'])}
    output.with_suffix('.receipt.json').write_text(json.dumps(receipt,indent=2));return receipt

def verify(path):
    with tarfile.open(path,'r:gz') as archive:
        manifest=json.load(archive.extractfile('backup-manifest.json'));count=0
        for member in archive:
            if not member.name.startswith('sli/'):continue
            relative=member.name[4:];entry=manifest['files'].get(relative)
            if not entry:continue
            if 'sha256' in entry:
                stream=archive.extractfile(member)
                if not stream or hashlib.file_digest(stream,'sha256').hexdigest()!=entry['sha256']:raise ValueError('Backup checksum mismatch: '+relative)
                count+=1
            elif member.linkname!=entry['symlink']:raise ValueError('Backup symlink mismatch: '+relative)
        expected=sum('sha256' in v for v in manifest['files'].values())
        if count!=expected:raise ValueError(f'Missing files: {count}/{expected}')
    return {'verified_regular_files':count,'commit':manifest['commit'],'databases':manifest['databases']}

def main():
    p=argparse.ArgumentParser();p.add_argument('--destination',default=str(ROOT.parent/'sli-backups'));p.add_argument('--verify');a=p.parse_args()
    print(json.dumps(verify(a.verify) if a.verify else backup(a.destination),indent=2))
if __name__=='__main__':main()
