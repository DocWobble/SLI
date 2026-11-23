"""Read-only access to an exported corpus, independent of the inference engine.

This is an optional investigator-side utility, not part of collection.
It never opens the source collection database or schedules agent execution.
"""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path


class CorpusReader:
    def __init__(self, root):
        self.root=Path(root).expanduser().resolve()
        marker=self.root/'export.json'
        if not marker.is_file():
            raise ValueError('Point to an extracted evidence export, not a live collection store')
        self.manifest=json.loads(marker.read_text())
        if self.manifest.get('format') not in ('sli-corpus-v2','sli-evidence-v1'):
            raise ValueError('Unknown evidence archive format')
        database=self.root/'record.sqlite'
        if not database.is_file():
            raise ValueError('Missing archived database')
        expected=self.manifest.get('database_sha256')
        if expected:
            with database.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest()!=expected:
                    raise ValueError('Archived database hash mismatch')
        self.db=sqlite3.connect(database.as_uri()+'?mode=ro&immutable=1',uri=True)
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA query_only=ON')

    def read(self,key):
        if not isinstance(key,str) or len(key)!=64 or any(c not in '0123456789abcdef' for c in key):
            raise ValueError('Expected an original SHA-256 object ID')
        data=(self.root/'objects'/key).read_bytes()
        if hashlib.sha256(data).hexdigest()!=key:
            raise ValueError('Archived object hash mismatch: '+key)
        return data

    def get(self,identity):
        row=self.db.execute('SELECT * FROM records WHERE id=?',(identity,)).fetchone()
        if row is None: raise KeyError(identity)
        return dict(row)|{'body':json.loads(row['body'])}


def main():
    p=argparse.ArgumentParser(description='Optional read-only analysis of an extracted SLI evidence corpus')
    p.add_argument('--corpus',required=True)
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('show');a.add_argument('record')
    a=sub.add_parser('exact');a.add_argument('query')
    a=sub.add_parser('token-search');a.add_argument('sequence')
    a=sub.add_parser('semantic');a.add_argument('query')
    a=sub.add_parser('history');a.add_argument('checkpoint');a.add_argument('pattern')
    a=sub.add_parser('recurrence');a.add_argument('--limit',type=int,default=40)
    a=sub.add_parser('fuzzy');a.add_argument('--limit',type=int,default=40);a.add_argument('--threshold',type=float,default=0.62);a.add_argument('--encoder-path')
    sub.add_parser('features')
    args=p.parse_args()
    source=CorpusReader(args.corpus)
    try:
        if args.command=='show':
            from .analysis import events
            result={'record':source.get(args.record),'events':events(source,args.record)}
        elif args.command=='exact':
            from .search import exact
            result=exact(source,args.query)
        elif args.command=='token-search':
            from .search import token_search
            result=token_search(source,json.loads(args.sequence))
        elif args.command=='semantic':
            from .search import semantic
            result=semantic(source,args.query)
        elif args.command=='history':
            from .search import pattern_history
            result=pattern_history(source,args.checkpoint,args.pattern)
        elif args.command=='recurrence':
            from .recurrence import candidates
            result=candidates(source,limit=args.limit)
        elif args.command=='fuzzy':
            from .fuzzy import candidates
            result=candidates(source,limit=args.limit,threshold=args.threshold,encoder_path=args.encoder_path)
        else:
            from .analysis import discovery
            result=discovery(source)
        print(json.dumps(result,ensure_ascii=True,indent=2))
    finally:
        source.db.close()


if __name__=='__main__':
    main()
