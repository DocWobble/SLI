import json, re
from .analysis import events

def semantic(store,query,limit=30):
    """CPU-only latent lexical retrieval. No model judge or scientific labels."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.decomposition import TruncatedSVD
    from sklearn.preprocessing import normalize
    rows=store.db.execute("SELECT rowid,run,kind,text FROM search WHERE kind IN ('inference_output','tool','handoff','file_change')").fetchall()
    if not rows: return []
    vectorizer=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True,max_features=40000)
    matrix=vectorizer.fit_transform([r['text'] for r in rows]+[query]); components=min(64,matrix.shape[0]-1,matrix.shape[1]-1)
    if components>=2:
        reduced=TruncatedSVD(n_components=components,random_state=0).fit_transform(matrix); reduced=normalize(reduced)
        scores=reduced[:-1]@reduced[-1]
    else: scores=(matrix[:-1]@matrix[-1].T).toarray().ravel()
    order=sorted(range(len(rows)),key=lambda i:float(scores[i]),reverse=True)[:limit]
    return [dict(rows[i])|{'score':float(scores[i]),'method':'TF-IDF latent cooccurrence; not semantic proof'} for i in order]

def token_search(store,sequence):
    matches=[]
    for row in store.db.execute("SELECT * FROM events WHERE kind IN ('inference_input','inference_output') ORDER BY seq"):
        body=json.loads(store.read(row['object']));tokens=body.get('token_ids',[])
        positions=[i for i in range(len(tokens)-len(sequence)+1) if tokens[i:i+len(sequence)]==sequence]
        if positions: matches.append({'run':row['run'],'event':row['seq'],'kind':row['kind'],'positions':positions})
    return matches

def pattern_history(store,checkpoint,pattern):
    """Report literal/regex expression along the exact ancestral chain, including non-matches.
    Non-match means only absence of this expression in that source, never absence of an idea.
    """
    chain=[]; current=checkpoint; visited=set()
    while current:
        if current in visited: raise ValueError('Ancestry cycle')
        visited.add(current);record=store.get(current); b=record['body']
        if record['kind']=='checkpoint':
            text=store.read(b['inherited']).decode() if b.get('inherited') else ''
            chain.append({'checkpoint':current,'generation':b['generation'],'condition':b['condition'],'handoff_matches':[{'start':m.start(),'end':m.end(),'text':m.group()} for m in re.finditer(pattern,text)],'inherited':b.get('inherited'),'snapshot':b['snapshot']})
        current=record['parent']
    return list(reversed(chain))

def exact(store,text):
    """Literal UTF-8 source-byte search; no case, whitespace or Unicode normalization."""
    needle=text.encode('utf-8')
    if not needle:raise ValueError('An exact query must not be empty')
    result=[]
    for row in store.db.execute('SELECT * FROM events ORDER BY seq'):
        body=json.loads(store.read(row['object']));references=[]
        for field in {'inference_input':['prompt_utf8','actual_prompt_detokenized'],'inference_output':['text'],'handoff':['message'],'tool':['stdout','stderr']}.get(row['kind'],[]):
            if body.get(field):references.append((field,body[field]))
        if row['kind']=='file_change' and (body.get('after') or {}).get('blob'):references.append(('file',body['after']['blob']))
        for field,h in references:
            data=store.read(h);positions=[];start=0
            while (position:=data.find(needle,start))>=0:positions.append(position);start=position+1
            if positions:result.append({'run':row['run'],'event':row['seq'],'kind':row['kind'],'field':field,'blob':h,'byte_offsets':positions})
    return result
