import json,re
TOOLS=[{'type':'function','function':{'name':'shell','description':'Execute a shell script in the offline project workspace /work. Returns exit status, stdout and stderr. Use this tool to inspect materials, write files, run programs and verify results. Each call starts a new shell; use project files for persistent work.','parameters':{'type':'object','properties':{'command':{'type':'string','description':'Actual executable shell script.'}},'required':['command'],'additionalProperties':False}}}]

def template_request(messages,config):
    request={'messages':messages,'chat_template_kwargs':{'enable_thinking':config.get('thinking',False)}}
    request['tools']=TOOLS
    return request

def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result: raise ValueError('Duplicate JSON key: '+key)
        result[key]=value
    return result

def parse_actions(response,allow_legacy=True):
    clean=response.split('</think>')[-1].strip(); matches=list(re.finditer(r'<tool_call>\s*(.*?)\s*</tool_call>',clean,re.DOTALL))
    calls=[]
    for index,match in enumerate(matches):
        if match[1].lstrip().startswith('<function='):
            function=re.fullmatch(r'<function=([^>]+)>\s*<parameter=command>([\s\S]*?)</parameter>\s*</function>',match[1].strip())
            if not function or function[1]!='shell': raise ValueError('Invalid native XML shell call')
            obj={'name':'shell','arguments':{'command':function[2]}}
        else: obj=json.loads(match[1],object_pairs_hook=unique)
        if obj.get('name')!='shell': raise ValueError('Unknown tool')
        args=obj.get('arguments',{})
        if isinstance(args,str): args=json.loads(args,object_pairs_hook=unique)
        if not isinstance(args.get('command'),str): raise ValueError('Missing shell command')
        calls.append({'id':'call_'+str(index),'type':'function','function':{'name':'shell','arguments':json.dumps(args,ensure_ascii=False)}})
    if calls:
        text=re.sub(r'<tool_call>.*?</tool_call>','',clean,flags=re.DOTALL).strip()
        return {'role':'assistant','content':text,'tool_calls':calls},[{'command':json.loads(c['function']['arguments'])['command'],'id':c['id']} for c in calls],False
    if not allow_legacy:
        return {'role':'assistant','content':response},[],('<milestone>' in clean)
    # Compatibility with plain shell output; all accepted scripts execute in their original order.
    blocks=re.findall(r'```(?:sh|bash|shell)\n(.*?)\n```',clean,re.DOTALL)
    if not blocks: blocks=[m[1] for m in re.findall(r'<(sh|shell|bash)>\s*([\s\S]*?)</\1>',clean)]
    if blocks: return {'role':'assistant','content':response},[{'command':'\n'.join(blocks)}],False
    try:
        obj=json.loads(clean,object_pairs_hook=unique)
        if isinstance(obj,dict) and isinstance(obj.get('command'),str):return {'role':'assistant','content':response},[{'command':obj['command']}],False
    except ValueError: pass
    return {'role':'assistant','content':response},[],('<milestone>' in clean)

def render(backend,messages,config):
    """Protect exact payload bytes from chat-template trim/normalization operations."""
    import copy,hashlib
    request=template_request(copy.deepcopy(messages),config); substitutions=[]
    all_text=''.join(str(m.get('content','')) for m in messages)
    for index,message in enumerate(request['messages']):
        content=message.get('content')
        if not isinstance(content,str) or not content: continue
        marker='SLI_PAYLOAD_'+str(index)+'_'+hashlib.sha256(content.encode()).hexdigest()+'_END'
        while marker in all_text: marker+='X'
        message['content']=marker;substitutions.append((marker,content))
    response,raw=backend.post('/apply-template',request);prompt=response['prompt']
    for marker,content in substitutions:
        if prompt.count(marker)!=1:raise ValueError('Template did not preserve a message payload placeholder exactly once')
        prompt=prompt.replace(marker,content)
    return {'prompt':prompt},raw
