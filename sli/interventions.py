"""Pure edits preserve their source and exact resulting input; no semantic assumptions."""
import difflib, itertools, math, random

def edit(text,operations,backend=None):
    value=text; history=[]
    for op in operations:
        before=value
        if op['unit']=='char':
            start,end=op['start'],op['end']
            if not 0<=start<=end<=len(value): raise ValueError('Invalid character span')
            value=value[:start]+op.get('text','')+value[end:]
        elif op['unit']=='token':
            ids=backend.tokenize(value); start,end=op['start'],op['end']
            if not 0<=start<=end<=len(ids): raise ValueError('Invalid token span')
            wanted=ids[:start]+op.get('tokens',[])+ids[end:]
            value=backend.detokenize(wanted)
            actual=backend.tokenize(value)
            if actual!=wanted: raise ValueError('Token edit cannot round-trip through text; use a different boundary. No altered input was accepted.')
        elif op['unit']=='segments':
            spans=op['spans']
            if any(not 0<=a<=b<=len(value) for a,b in spans): raise ValueError('Invalid segment')
            value=op.get('separator','').join(value[a:b] for a,b in spans)
        else: raise ValueError('Unknown edit unit')
        history.append({'operation':op,'before':before,'after':value})
    return value,history

def summary(values):
    n=len(values)
    if not n: return {'n':0,'mean':None,'interval':None}
    mean=sum(values)/n
    if all(v in (0,1) for v in values):
        z=1.96; d=1+z*z/n; center=(mean+z*z/(2*n))/d
        radius=z*math.sqrt(mean*(1-mean)/n+z*z/(4*n*n))/d
        interval=[center-radius,center+radius]
    else:
        sd=math.sqrt(sum((v-mean)**2 for v in values)/(n-1)) if n>1 else None
        interval=[mean-1.96*sd/math.sqrt(n),mean+1.96*sd/math.sqrt(n)] if sd is not None else None
    return {'n':n,'mean':mean,'interval':interval}

def propose(spans,observations,budget,seed=0):
    """Adaptive subset proposals, including separated spans. Results never assert causality.
    Observations are {keep: [span indices], value: measured outcome or null}.
    Prioritize neighborhoods of highest observed values; include complement controls.
    """
    rng=random.Random(seed); seen={tuple(sorted(o['keep'])) for o in observations}
    measured=[o for o in observations if o.get('value') is not None]
    best=max(measured,key=lambda o:o['value'])['keep'] if measured else list(range(len(spans)))
    proposals=[]
    candidates=[[],list(range(len(spans)))]+[[i] for i in range(len(spans))]
    for i in best:
        candidates += [[j for j in best if j!=i],[j for j in range(len(spans)) if j!=i]]
    candidates += [rng.sample(range(len(spans)),rng.randrange(len(spans)+1)) for _ in range(budget*10)]
    for keep in candidates:
        key=tuple(sorted(keep))
        if key not in seen:
            seen.add(key); proposals.append({'keep':list(key),'spans':[spans[i] for i in key]})
            if len(proposals)>=budget: break
    return proposals

def full_input(store,checkpoint,backend):
    from .engine import SYSTEM
    cp=store.get(checkpoint)['body']
    system=store.read(cp['protocol']['system']).decode() if cp.get('protocol') else SYSTEM
    messages=[{'role':'system','content':system},{'role':'user','content':cp['task']}]
    if cp['inherited'] is not None: messages.append({'role':'user','content':store.read(cp['inherited']).decode()})
    from .protocol import render
    response,_=render(backend,messages,cp['config'])
    original=backend.tokenize(response['prompt'],True); original_ids=[piece['id'] for piece in original]; ids=original_ids[:]
    for operation in cp.get('input_token_operations',[]):
        a,z=operation['start'],operation['end']
        if ids[a:z]!=operation['expected']: raise ValueError('Stored token edit preimage changed')
        ids=ids[:a]+operation['tokens']+ids[z:]
    pieces={piece['id']:piece for piece in original}; actual=[]
    for token in ids:
        if token not in pieces: pieces[token]={'id':token,'piece':backend.detokenize([token]),'display_only':True}
        actual.append(pieces[token])
    return {'messages':messages,'prompt':response['prompt'],'original_token_ids':original_ids,'actual_token_ids':ids,'actual_detokenized':backend.detokenize(ids),'tokens':actual}

def raw_branch(engine,checkpoint,operations,seed=None):
    source=full_input(engine.s,checkpoint,engine.b); ids=source['actual_token_ids'][:]; edits=[]
    cp=engine.s.get(checkpoint)['body']
    for op in operations:
        if op['unit']!='input_token': raise ValueError('Raw token edits must be submitted separately from text edits')
        a,z=op['start'],op['end']
        if not 0<=a<=z<=len(ids): raise ValueError('Invalid input token span')
        operation={'start':a,'end':z,'expected':ids[a:z],'tokens':op.get('tokens',[])}
        # Validate token IDs through the pinned tokenizer before accepting the edit.
        engine.b.detokenize(operation['tokens'])
        edits.append(operation); ids=ids[:a]+operation['tokens']+ids[z:]
    body=cp|{'config':cp['config']|({'seed':seed} if seed is not None else {}),
             'input_token_operations':cp.get('input_token_operations',[])+edits,'condition':{'type':'raw_input_token','source_checkpoint':checkpoint}}
    branch=engine.s.add('checkpoint',body,checkpoint)
    engine.s.add('intervention',{'source_input':source,'operations':edits,'actual_token_ids':ids,'actual_detokenized':engine.b.detokenize(ids)},branch)
    return branch
