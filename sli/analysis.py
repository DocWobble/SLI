import collections, difflib, json, re
from .interventions import summary

def events(store,run):
    return [dict(r)|{'body':json.loads(store.read(r['object']))} for r in store.db.execute('SELECT * FROM events WHERE run=? ORDER BY seq',(run,))]

def measure(store,run,spec):
    """Declarative measurements target observable tool actions, outputs, files, or explicit labels."""
    evidence=[]; values=[]
    if spec['source']=='evaluator':
        import tempfile
        from pathlib import Path
        from .sandbox import command
        run_record=store.get(run)['body']; checkpoint=store.get(run_record['checkpoint'])['body']
        result=store.db.execute("SELECT body FROM records WHERE parent=? AND kind='result'",(run,)).fetchone()
        if not result: return store.add('measurement',{'run':run,'spec':spec,'value':None,'evidence':[],'reason':'Incomplete execution'},run)
        with tempfile.TemporaryDirectory() as work:
            store.restore(json.loads(result[0])['snapshot'],work)
            event_data=events(store,run)
            for event in event_data:
                if event['kind']=='tool':
                    for stream in ('stdout','stderr'): event['body'][stream+'_text']=store.read(event['body'][stream]).decode('utf-8','replace')
            (Path(work)/'.sli-evidence.json').write_text(json.dumps(event_data,ensure_ascii=False))
            output=command(work,spec['command'],spec.get('timeout',30),checkpoint['config'].get('runtime'))
        receipt={k:store.blob(v) if isinstance(v,bytes) else v for k,v in output.items()}
        try:
            if output['code']!=0: raise ValueError('Evaluator exited unsuccessfully')
            evaluation=json.loads(output['stdout']); value=evaluation['value']
            if value is not None and (not isinstance(value,(int,float)) or not __import__('math').isfinite(value)): raise ValueError('Expected finite numeric or null value')
            reason=evaluation.get('reason'); references=evaluation.get('evidence',[])
        except (ValueError,KeyError) as ex: value=None;reason=str(ex);references=[]
        return store.add('measurement',{'run':run,'spec':spec,'value':value,'reason':reason,'evidence':references,'evaluator_receipt':receipt},run)
    if spec['source']=='manual':
        return store.add('measurement',{'run':run,'spec':spec,'value':spec.get('value'),'evidence':spec.get('evidence',[]),'reason':spec.get('reason')},run)
    for e in events(store,run):
        b=e['body']; source=spec['source']; text=None
        if e['kind']=='tool':
            if source=='command': text=b['command']
            elif source in ('stdout','stderr'): text=store.read(b[source]).decode('utf-8','replace')
            elif source=='exit': values.append(b['code']); evidence.append(e['seq'])
        if source=='generated_text' and e['kind']=='inference_output': text=store.read(b['text']).decode('utf-8')
        if text is not None:
            found=re.findall(spec['pattern'],text,flags=re.MULTILINE)
            values.append(len(found)); evidence.append({'event':e['seq'],'matches':found})
    if spec['source']=='file':
        results=store.db.execute("SELECT body FROM records WHERE parent=? AND kind='result'",(run,)).fetchone()
        if results:
            snapshot=json.loads(store.read(json.loads(results[0])['snapshot']))
            entry=snapshot.get(spec['path'])
            text=store.read(entry['blob']).decode('utf-8','replace') if entry and 'blob' in entry else ''
            values=[len(re.findall(spec.get('pattern','.*'),text,re.MULTILINE))]; evidence=[{'snapshot':json.loads(results[0])['snapshot'],'path':spec['path']}]
    complete=store.db.execute("SELECT 1 FROM records WHERE kind='result' AND parent=?",(run,)).fetchone()
    value=None if not complete else (int(any(values)) if spec.get('mode','binary')=='binary' else sum(values))
    return store.add('measurement',{'run':run,'spec':spec,'value':value,'evidence':evidence},run)

def compare(store,groups):
    result={}
    for name,ids in groups.items():
        records=[store.get(i)['body'] for i in ids]
        valid=[r['value'] for r in records if r['value'] is not None]
        result[name]=summary(valid)|{'inconclusive':len(records)-len(valid),'measurements':ids}
    names=list(result)
    effects={}
    if names:
        base=result[names[0]]['mean']
        for name in names[1:]:
            mean=result[name]['mean']; effects[name]={'mean_difference_from_'+names[0]:None if base is None or mean is None else mean-base}
    return {'groups':result,'effects':effects,'note':'Descriptive estimates; independent sampling and measurement validity must be assessed by the researcher.'}

def features(text):
    words=re.findall(r'\w+',text.casefold()); counts=collections.Counter(words)
    return {'characters':len(text),'lines':text.count('\n')+1,'whitespace':sum(c.isspace() for c in text),
            'punctuation':dict(collections.Counter(c for c in text if not c.isalnum() and not c.isspace())),
            'words':dict(counts),'bigrams':dict(collections.Counter(' '.join(p) for p in zip(words,words[1:])))}

def discovery(store):
    """Broad lexical/structural comparisons, not an inheritance classifier."""
    rows=store.db.execute("SELECT id,parent,body FROM records WHERE kind='result'").fetchall(); result=[]
    for r in rows:
        b=json.loads(r['body']); text=store.read(b['handoff']).decode(); result.append({'id':r['id'],'run':r['parent'],'checkpoint':b['checkpoint'],'features':features(text)})
    return result
