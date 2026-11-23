"""Export a complete corpus, without selecting or interpreting observations.

The collection worker must be stopped. The SQLite snapshot and original object
bytes are the authoritative archive; JSONL files are portable indexes, not
summaries or classifications.
"""
import datetime
import fcntl
import hashlib
import io
import json
import os
import sqlite3
import tarfile
import tempfile
from pathlib import Path

from .store import packed


def export_corpus(store, output, focus=None):
    root=store.root
    output=Path(output).expanduser().resolve()
    if output.exists():
        raise FileExistsError(str(output))
    if output.is_relative_to(root/'objects') or output.is_relative_to(root/'live'):
        raise ValueError('Choose an output outside source object and live evidence directories')
    output.parent.mkdir(parents=True,exist_ok=True)
    with open(root/'worker.lock','a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError('Stop the collection worker before exporting the corpus') from error
        if focus is not None:
            store.get(focus)
        store.verify()
        with tempfile.TemporaryDirectory() as tmp:
            staging=Path(tmp)
            database=staging/'record.sqlite'
            target=sqlite3.connect(database)
            store.db.backup(target)
            target.row_factory=sqlite3.Row
            counts={}
            for table in ('records','events','jobs','controls','event_clocks','series','series_jobs','shared_groups','shared_agents','shared_jobs','usage'):
                if not target.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                    continue
                counts[table]=0
                with (staging/(table+'.jsonl')).open('wb') as stream:
                    for row in target.execute('SELECT * FROM '+table+' ORDER BY rowid'):
                        item=dict(row)
                        if table=='records':
                            item['body']=json.loads(item['body'])
                        if table=='events':
                            item['body']=json.loads(store.read(item['object']))
                        stream.write(packed(item)+b'\n')
                        counts[table]+=1
            target.close()
            manifest={'format':'sli-corpus-v2','scope':'complete store; no candidate selection',
                      'focus':focus,'exported_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
                      'table_counts':counts,
                      'database_sha256':hashlib.file_digest(database.open('rb'),'sha256').hexdigest(),
                      'includes_live_attempts':(root/'live').exists(),
                      'notes':['Original bytes are in objects/ by SHA-256.',
                               'JSONL indexes include every committed event and record, including failures.',
                               'live/ contains residual interrupted attempts, not necessarily completed observations.',
                               'The archive is not a claim that unavailable internal model state or unsent tokens were observed.',
                               'Model weights and backend binaries are external, identified by checkpoint configuration.']}
            (staging/'export.json').write_bytes(packed(manifest))
            # Write to a sibling temporary file and atomically publish a completed archive.
            fd,name=tempfile.mkstemp(prefix='.sli-corpus-',suffix='.tmp',dir=output.parent)
            os.close(fd)
            temporary=Path(name)
            try:
                with tarfile.open(temporary,'w:gz',dereference=False) as archive:
                    for entry in sorted(staging.iterdir()):
                        archive.add(entry,arcname=entry.name)
                    archive.add(root/'objects',arcname='objects',filter=lambda info: info if info.isdir() or (len(Path(info.name).name)==64 and all(c in '0123456789abcdef' for c in Path(info.name).name)) else None)
                    if (root/'live').exists():
                        archive.add(root/'live',arcname='live')
                    # Preserve controller and workstation log receipts, independent of relevance.
                    for log in sorted(root.glob('*.log')):
                        if log.is_file() and not log.is_symlink():
                            archive.add(log,arcname='controller-logs/'+log.name)
                    archive.add(Path(__file__).parent,arcname='instrument/sli',filter=lambda info: None if '__pycache__' in info.name else info)
                    for filename in ('pyproject.toml','README.md','ACCEPTANCE.md','BENCHMARKS.md','start_model.py','benchmark.py','prepare_population.py'):
                        source=Path(__file__).parent.parent/filename
                        if source.exists(): archive.add(source,arcname='instrument/'+filename)
                # Hard-link publication is atomic and refuses to overwrite an existing archive.
                os.link(temporary,output)
            finally:
                temporary.unlink(missing_ok=True)
    with output.open('rb') as stream:
        digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return {'archive':str(output),'sha256':digest,'counts':counts,'scope':'complete corpus'}
