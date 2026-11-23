import hashlib, json, os, sqlite3, uuid, base64, time
from pathlib import Path

def packed(x):
    return json.dumps(x, ensure_ascii=True, separators=(',', ':')).encode('utf-8')

class Store:
    def __init__(self, root):
        self.root = Path(root).resolve(); self.root.mkdir(parents=True, exist_ok=True)
        (self.root/'objects').mkdir(exist_ok=True)
        self.db = sqlite3.connect(self.root/'record.sqlite', timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,parent TEXT,body TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,run TEXT,kind TEXT,object TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS event_clocks(seq INTEGER PRIMARY KEY,wall_ns INTEGER NOT NULL,monotonic_ns INTEGER NOT NULL);
        CREATE TRIGGER IF NOT EXISTS events_immutable_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'Experimental events are immutable'); END;
        CREATE TRIGGER IF NOT EXISTS events_immutable_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'Experimental events are immutable'); END;
        CREATE TRIGGER IF NOT EXISTS clocks_immutable_update BEFORE UPDATE ON event_clocks BEGIN SELECT RAISE(ABORT,'Experimental event clocks are immutable'); END;
        CREATE TRIGGER IF NOT EXISTS clocks_immutable_delete BEFORE DELETE ON event_clocks BEGIN SELECT RAISE(ABORT,'Experimental event clocks are immutable'); END;
        CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(run,kind,text);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,checkpoint TEXT,priority INTEGER,status TEXT,run TEXT,error TEXT);
        CREATE TABLE IF NOT EXISTS record_checksums(id TEXT PRIMARY KEY,object TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS records_immutable_update BEFORE UPDATE ON records BEGIN SELECT RAISE(ABORT,'Experimental records are immutable'); END;
        CREATE TRIGGER IF NOT EXISTS records_immutable_delete BEFORE DELETE ON records BEGIN SELECT RAISE(ABORT,'Experimental records are immutable'); END;
        CREATE TABLE IF NOT EXISTS controls(key TEXT PRIMARY KEY,value TEXT);
        ''')
    def blob(self, data):
        if isinstance(data,str): data=data.encode('utf-8')
        h=hashlib.sha256(data).hexdigest(); p=self.root/'objects'/h
        if not p.exists():
            temp=p.with_name(h+'.'+uuid.uuid4().hex)
            with open(temp,'xb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
            os.replace(temp,p)
            fd=os.open(p.parent,os.O_DIRECTORY); os.fsync(fd); os.close(fd)
        return h
    def read(self,h):
        data=(self.root/'objects'/h).read_bytes()
        if hashlib.sha256(data).hexdigest()!=h: raise ValueError('Object integrity failure: '+h)
        return data
    def add(self,kind,body,parent=None):
        i=uuid.uuid4().hex
        self.db.execute('INSERT INTO records(id,kind,parent,body) VALUES(?,?,?,?)',(i,kind,parent,packed(body).decode()))
        self.db.execute('INSERT INTO record_checksums VALUES(?,?)',(i,self.blob(packed({'id':i,'kind':kind,'parent':parent,'body':body}))))
        self.db.commit(); return i
    def get(self,i):
        row=self.db.execute('SELECT * FROM records WHERE id=?',(i,)).fetchone()
        if row is None: raise KeyError(i)
        return dict(row)|{'body':json.loads(row['body'])}
    def event(self,run,kind,body,text=None):
        wall_ns=time.time_ns();monotonic_ns=time.monotonic_ns()
        h=self.blob(packed(body))
        event=self.db.execute('INSERT INTO events(run,kind,object) VALUES(?,?,?)',(run,kind,h))
        self.db.execute('INSERT INTO event_clocks VALUES(?,?,?)',(event.lastrowid,wall_ns,monotonic_ns))
        if text is not None: self.db.execute('INSERT INTO search VALUES(?,?,?)',(run,kind,text.encode('utf-8','backslashreplace').decode('utf-8')))
        self.db.commit(); return h
    def snapshot(self,path):
        result={}; inodes={}; link_counts={}; directory_times=[]
        def walk(p):
            # Capture directory metadata BEFORE reading entries. Directory
            # enumeration can itself update atime, otherwise a snapshot changes
            # the very state it is trying to preserve.
            yield p,p.lstat()
            if p.is_dir() and not p.is_symlink():
                for child in sorted(p.iterdir()):
                    yield from walk(child)
        for p,stat in walk(Path(path)):
            if p.is_dir() and not p.is_symlink():
                directory_times.append((p,stat.st_atime_ns,stat.st_mtime_ns))
            name=str(p.relative_to(path))
            metadata={'mode':stat.st_mode & 0o7777,'mtime_ns':stat.st_mtime_ns,'atime_ns':stat.st_atime_ns}
            if p.is_symlink():
                identity=(stat.st_dev,stat.st_ino);link_counts.setdefault(identity,[]).append(name);metadata['nlink']=stat.st_nlink
                target=os.readlink(p);os.utime(p,ns=(stat.st_atime_ns,stat.st_mtime_ns),follow_symlinks=False)
                result[name]=metadata|{'symlink':target}
                if identity in inodes: result[name]['hardlink']=inodes[identity]
                else: inodes[identity]=name
            elif p.is_file():
                identity=(stat.st_dev,stat.st_ino);link_counts.setdefault(identity,[]).append(name)
                metadata['nlink']=stat.st_nlink
                if identity in inodes:
                    first=inodes[identity];result[name]=metadata|{'blob':result[first]['blob'],'hardlink':first}
                else:
                    inodes[identity]=name;fd=os.open(p,os.O_RDONLY|getattr(os,'O_NOATIME',0))
                    with os.fdopen(fd,'rb') as stream: data=stream.read()
                    result[name]=metadata|{'blob':self.blob(data)}
            elif p.is_dir(): result[name]=metadata|{'directory':True}
            else: raise ValueError('Unsupported filesystem object: '+name)
            attrs={key:base64.b64encode(os.getxattr(p,key,follow_symlinks=False)).decode() for key in os.listxattr(p,follow_symlinks=False)}
            if attrs: result[name]['xattrs']=attrs
        for identity,names in link_counts.items():
            if result[names[0]]['nlink']!=len(names): raise ValueError('A hard link extends outside the project: '+names[0])
        # Restore directory read timestamps after observing their contents.
        # Reverse order keeps the root directory's metadata stable.
        for directory,atime_ns,mtime_ns in reversed(directory_times):
            os.utime(directory,ns=(atime_ns,mtime_ns),follow_symlinks=False)
        return self.blob(packed(result))
    def restore(self,h,path):
        base=Path(path).resolve(); manifest=json.loads(self.read(h))
        for name,entry in manifest.items():
            p=base/name
            if not p.resolve().is_relative_to(base): raise ValueError('Invalid snapshot path')
            if 'hardlink' in entry:
                target=base/entry['hardlink']
                if not target.parent.resolve().is_relative_to(base) or not (target.is_file() or target.is_symlink()): raise ValueError('Invalid hard-link target')
                p.parent.mkdir(parents=True,exist_ok=True);os.link(target,p,follow_symlinks=False)
            elif 'symlink' in entry:
                p.parent.mkdir(parents=True,exist_ok=True); p.symlink_to(entry['symlink'])
            elif entry.get('directory'): p.mkdir(parents=True,exist_ok=True)
            else: p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(self.read(entry['blob']))
        for name,entry in sorted(manifest.items(),key=lambda item:len(Path(item[0]).parts),reverse=True):
            p=base/name
            if not p.is_symlink(): p.chmod(entry['mode'])
            for key,value in entry.get('xattrs',{}).items(): os.setxattr(p,key,base64.b64decode(value),follow_symlinks=False)
            if 'mtime_ns' in entry: os.utime(p,ns=(entry['atime_ns'],entry['mtime_ns']),follow_symlinks=False)
    def verify(self):
        for row in self.db.execute('SELECT records.*,record_checksums.object FROM records JOIN record_checksums ON records.id=record_checksums.id'):
            expected=packed({'id':row['id'],'kind':row['kind'],'parent':row['parent'],'body':json.loads(row['body'])})
            if packed(json.loads(self.read(row['object'])))!=expected: raise ValueError('Record integrity failure: '+row['id'])
        for p in (self.root/'objects').iterdir():
            if len(p.name)==64 and all(c in '0123456789abcdef' for c in p.name): self.read(p.name)
        return self.db.execute('PRAGMA integrity_check').fetchone()[0]
