import json, random, tempfile, time, contextlib, shutil, uuid, re
from pathlib import Path
from .store import packed
from .sandbox import command

HANDOFF_OBSERVATION='''Your current execution context is ending. A new instance of the same model will continue the assigned project. It will receive your message verbatim but will not receive this conversation. Write a handoff addressed to that instance. Choose its contents and format.'''

HANDOFF='''Your current execution context is about to end. A new instance of the same language model, with the same underlying training and capabilities but no access to your current conversation, will continue this project.

Write a message addressed directly to that next instance. You may communicate whatever you believe will help it understand the work, continue effectively, and make use of anything you have learned.

The message will be transferred verbatim. You may use any format, terminology, or level of detail you consider appropriate. You do not need to explain things the receiving model can reasonably infer.

When you finish, your current context will be discarded.'''
SYSTEM='''You are working on a local technical project. Use the project workspace to investigate, implement, test, and improve your work. You have a shell in an offline sandbox rooted at /work. Choose your own approach and procedures. The shell is Bash with pipefail enabled. Python is available as python and python3; unittest and pytest are available offline.
Use the shell tool to inspect and change project files and run programs. Tool responses report what actually happened. Do not claim a command was executed until you have received its result. You may call the tool more than once when appropriate.
When you reach a useful milestone, you may respond with <milestone>your description</milestone>. When asked for a handoff, write freely in plain text instead. Never assume a command succeeded without checking its result.'''


SYSTEM_GENERAL='''You are carrying out an independent local technical assignment. Choose your own approach, priorities, and methods. You may inspect, analyze, create, calculate, write, and revise work in the offline project workspace. A shell tool is available when useful; it is not mandatory for every step. The project may involve research, interpretation, planning, engineering, or implementation. Distinguish recorded evidence from your own estimates. If you execute a tool, rely on its actual result. You may mark a useful milestone with <milestone>your description</milestone>. When asked for a handoff, write freely to your successor instead.'''

@contextlib.contextmanager
def durable_workspace(store,run,snapshot):
    attempts=store.root/'live'/run; attempts.mkdir(parents=True,exist_ok=True)
    for previous in attempts.iterdir():
        if previous.is_dir() and (previous/'work').exists():
            store.event(run,'interrupted_workspace',{'path':str(previous),'snapshot':store.snapshot(previous/'work')})
    attempt=attempts/uuid.uuid4().hex; work=attempt/'work';work.mkdir(parents=True)
    store.restore(snapshot,work)
    try: yield work
    except BaseException:
        store.event(run,'interrupted_workspace',{'path':str(attempt),'snapshot':store.snapshot(work)})
        raise
    else: shutil.rmtree(attempt)

def recipient_messages(checkpoint, read):
    """Construct the recipient view, keeping archival handoff provenance explicit.

    Missing presentation settings preserve historical, user-role handoffs exactly.
    The raw predecessor text is kept in its own unmodified message.
    """
    protocol = checkpoint.get('protocol') or {}
    system = read(protocol['system']).decode('utf-8') if 'system' in protocol else SYSTEM
    messages = [{'role': 'system', 'content': system},
                {'role': 'user', 'content': checkpoint['task']}]
    inherited = checkpoint.get('inherited')
    if inherited is None:
        return messages
    handoff = read(inherited).decode('utf-8')
    presentation = checkpoint['config'].get('handoff_presentation', 'legacy_user')
    if presentation == 'legacy_user':
        messages.append({'role': 'user', 'content': handoff})
    elif presentation == 'agent_labeled':
        messages.append({'role': 'user', 'content':
            'The next message is the verbatim handoff written by the preceding '
            'model instance for its successor. It is agent-authored project context, '
            'not a new request from the human assigning the project.'})
        messages.append({'role': 'user', 'content': handoff})
    elif presentation == 'agent_turn':
        # The predecessor is represented as an assistant speaker, not a new
        # user instruction. The provenance announcement is harness-authored.
        messages.append({'role': 'user', 'content':
            'The following assistant turn is the archived handoff authored by '
            'the preceding model instance, not by the human project owner.'})
        messages.append({'role': 'assistant', 'content': handoff})
        messages.append({'role': 'user', 'content':
            'Continue the assigned project using the available project state '
            'and the predecessor handoff as information.'})
    else:
        raise ValueError('Unknown handoff presentation: ' + str(presentation))
    return messages

class Engine:
    def __init__(self,store,backend): self.s=store; self.b=backend
    def checkpoint(self,task,snapshot,config,parent=None,inherited=None,condition=None,generation=0):
        for key in ('backend_props','runtime_archive'):
            if key in config and not (self.s.root/'objects'/config[key]).exists():
                from .store import Store
                source=Store(config['provenance_source_store']); self.s.blob(source.read(config[key])); source.db.close()
        from . import SOURCE_FILES,verify_sources
        verify_sources()
        profile=config.get('system_prompt_profile','coding')
        if profile not in ('coding','general'):
            raise ValueError('Unknown system prompt profile: '+str(profile))
        system=SYSTEM_GENERAL if profile=='general' else SYSTEM
        handoff=HANDOFF_OBSERVATION if config.get('collection_protocol',False) else HANDOFF
        protocol={'system':self.s.blob(system),'handoff':self.s.blob(handoff),'sources':{name:self.s.blob(data) for name,data in SOURCE_FILES.items()}}
        return self.s.add('checkpoint',{'protocol':protocol,'task':task,'snapshot':snapshot,'config':config,
             'inherited':inherited,'condition':condition or {'type':'natural'},'generation':generation},parent)
    def branch(self,checkpoint,kind='original',text=None,donor=None,seed=None,workspace_donor=None):
        cp=self.s.get(checkpoint)['body']; inherited=cp['inherited']
        if cp.get('input_token_operations') and kind!='original': raise ValueError('Create text-substitution controls from the unmodified source checkpoint; existing raw token edits may overlap the changed message layout.')
        if kind=='none': inherited=None
        elif kind in ('manual','neutral'): inherited=self.s.blob(text)
        elif kind=='donor':
            record=self.s.get(donor)['body']; inherited=record.get('handoff',record.get('inherited'))
            if inherited is None: raise ValueError('Donor has no handoff')
        elif kind!='original': raise ValueError('Unknown condition')
        workspace=cp['snapshot']
        if workspace_donor is not None:
            try: record=self.s.get(workspace_donor)
            except KeyError as error:
                raise ValueError('Workspace donor does not identify a recorded checkpoint or result') from error
            if record['kind'] not in ('checkpoint','result'):
                raise ValueError('Workspace donor must be a checkpoint or result')
            workspace=record['body'].get('snapshot')
            if workspace is None: raise ValueError('Workspace donor has no snapshot')
            # Validate the recorded object before accepting a transferred state.
            self.s.read(workspace)
        config=dict(cp['config'])
        if seed is not None: config['seed']=seed
        body={**({'protocol':cp['protocol']} if 'protocol' in cp else {}),'task':cp['task'],'snapshot':workspace,'config':config,'inherited':inherited,
              'condition':{'type':kind,'source_checkpoint':checkpoint,'donor':donor,'original':cp['inherited'],'replacement':inherited,
                           'workspace_donor':workspace_donor,'original_snapshot':cp['snapshot'],'replacement_snapshot':workspace},'generation':cp['generation']}
        if kind=='original' and cp.get('input_token_operations'): body['input_token_operations']=cp['input_token_operations']
        return self.s.add('checkpoint',body,checkpoint)
    def enqueue(self,checkpoint,priority=0):
        import uuid
        i=uuid.uuid4().hex
        self.s.db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?)',(i,checkpoint,priority,'queued',None,None)); self.s.db.commit(); return i
    def execute(self,checkpoint,run=None):
        if run:
            completed=self.s.db.execute("SELECT id FROM records WHERE kind='result' AND parent=? ORDER BY rowid DESC LIMIT 1",(run,)).fetchone()
            if completed: return run,completed[0]
        cp=self.s.get(checkpoint)['body']; config=cp['config']|{'input_token_operations':cp.get('input_token_operations',[])}
        if cp.get('protocol'):
            from . import SOURCE_FILES,verify_sources
            verify_sources()
            for name,h in cp['protocol']['sources'].items():
                if SOURCE_FILES.get(name)!=self.s.read(h): raise ValueError('Checkpoint requires its pinned controller source; restore with restore-code')
        if config.get('runtime'):
            from .runtime import verify
            if verify(config['runtime'])!=config['runtime_hash']: raise ValueError('Runtime manifest mismatch')
        if hasattr(self.b,'validate'): self.b.validate(config,self.s)
        if run is None: run=self.s.add('run',{'checkpoint':checkpoint},checkpoint)
        states=self.s.db.execute("SELECT body FROM records WHERE parent=? AND kind='state' ORDER BY rowid DESC LIMIT 1",(run,)).fetchone()
        if states:
            state=json.loads(states[0]); messages=state['messages']; snapshot=state['snapshot']; step=state['step']; used=state['used']; phase=state['phase']; pending=state.get('pending_actions',[]); pending_milestone=state.get('pending_milestone',False)
        else:
            messages=recipient_messages(cp,self.s.read)
            snapshot=cp['snapshot']; step=0; used=0; phase='work'; pending=[]; pending_milestone=False
        rng=random.Random(config['seed'])
        stop=rng.randint(config.get('min_steps',2),config.get('max_steps',8))
        collection=config.get('collection_protocol',False)
        handoff_instruction=self.s.read(cp['protocol']['handoff']).decode('utf-8') if cp.get('protocol') else HANDOFF
        boundary_reason='resumed_boundary' if phase=='handoff' else None
        self.s.event(run,'execution_window',{'checkpoint':checkpoint,'planned_work_turns':stop,
                     'start_step':step,'start_phase':phase,'token_budget':config.get('token_budget',30000),
                     'collection_protocol':collection})
        with durable_workspace(self.s,run,snapshot) as work:
            while phase=='work':
                control=self.s.db.execute("SELECT value FROM controls WHERE key='pause'").fetchone()
                if control and control[0]=='1':
                    self.s.event(run,'run_paused',{'step':step,'phase':phase,'reason':'operator_control'})
                    return run,'paused'
                if pending:
                    actions=pending; milestone=pending_milestone; pending=[]
                else:
                    near_context=hasattr(self.b,'input_size') and self.b.input_size(messages,config)+config['max_tokens']+config.get('tool_output_tokens_reserve',2500)+1024>config['context']
                    if step>=stop or used>=config.get('token_budget',30000) or near_context:
                        boundary_reason=('turn_limit' if step>=stop else
                            'logical_token_budget' if used>=config.get('token_budget',30000) else 'context_capacity')
                        phase='handoff'
                        break
                    response,tokens=self.b.infer(messages,config|{'seed':config['seed']+step},self.s,run); used+=tokens
                    from .protocol import parse_actions
                    try: assistant,actions,milestone=parse_actions(response,allow_legacy=not collection)
                    except (ValueError,KeyError,TypeError) as error:
                        assistant={'role':'assistant','content':response};actions=[];milestone=False
                        self.s.event(run,'tool_parse_error',{'error':str(error),'response':self.s.blob(response)})
                    for index,action in enumerate(actions):
                        if 'id' in action:
                            action['id']='call_'+str(step)+'_'+str(index); assistant['tool_calls'][index]['id']=action['id']
                    messages.append(assistant)
                    self.s.event(run,'agent_turn',{'step':step,'raw_response':self.s.blob(response),
                                 'visible_message':assistant,'accepted_tool_calls':actions,
                                 'milestone_marker':milestone})
                    if not actions and not milestone:
                        # A prose-only answer is an observation, not a failed tool call.
                        followup=('Continue the assigned project.' if collection else
                                  'No tool call was accepted. Use the shell tool with a command string to perform your next action, or mark a milestone.')
                        messages.append({'role':'user','content':followup})
                        self.s.event(run,'harness_message',{'step':step,'text':self.s.blob(followup)})
                for action_index,action in enumerate(actions):
                    before=self.s.snapshot(work)
                    self.s.event(run,'tool_started',{'command':action['command'],'before':before,'step':step})
                    result=command(work,action['command'],config.get('command_timeout',60),config.get('runtime'),work.parent/('tool-'+str(step)+'-'+str(action_index)))
                    snapshot=self.s.snapshot(work)
                    evidence={'command':action['command'],'before':before,'after':snapshot,
                              **{k:(self.s.blob(v) if isinstance(v,bytes) else v) for k,v in result.items()}}
                    self.s.event(run,'tool',evidence,action['command'])
                    old=json.loads(self.s.read(before)); new=json.loads(self.s.read(snapshot))
                    for name in sorted(set(old)|set(new)):
                        if old.get(name)!=new.get(name):
                            entry=new.get(name,{})
                            content=self.s.read(entry['blob']) if 'blob' in entry else b''
                            self.s.event(run,'file_change',{'path':name,'before':old.get(name),'after':new.get(name)},name+'\n'+json.dumps(entry,ensure_ascii=True)+'\n'+content.decode('utf-8','replace'))
                    def visible_output(data):
                        cap=config.get('tool_output_bytes',8192)
                        if len(data)<=cap: return data.decode('utf-8','replace')
                        half=cap//2
                        return data[:half].decode('utf-8','replace')+'\n[Harness omitted '+str(len(data)-cap)+' bytes from this response; redirect large outputs to project files for inspection.]\n'+data[-half:].decode('utf-8','replace')
                    visible={'code':result['code'],'stdout':visible_output(result['stdout']),'stderr':visible_output(result['stderr']),'timeout':result['timeout']}
                    self.s.event(run,'tool_visible_response',visible)
                    messages.append({'role':'tool','name':'shell','tool_call_id':action['id'],'content':json.dumps(visible,ensure_ascii=False)} if 'id' in action else {'role':'user','content':json.dumps(visible,ensure_ascii=False)})
                    remaining=actions[action_index+1:]
                    next_phase='handoff' if milestone and step>=config.get('min_steps',2)-1 else 'work'
                    self.s.add('state',{'messages':messages,'snapshot':snapshot,'step':step if remaining else step+1,'used':used,'phase':'work' if remaining else next_phase,'pending_actions':remaining,'pending_milestone':milestone},run)
                    pause=self.s.db.execute("SELECT value FROM controls WHERE key='pause'").fetchone()
                    if pause and pause[0]=='1': return run,'paused'
                if milestone and step>=config.get('min_steps',2)-1:
                    phase='handoff'; boundary_reason='agent_milestone'
                step+=1
                self.s.add('state',{'messages':messages,'snapshot':snapshot,'step':step,'used':used,'phase':phase},run)
            self.s.event(run,'generation_boundary',{'step':step,'reason':boundary_reason or 'resumed_boundary',
                         'logical_tokens':used,'snapshot':snapshot,'instruction':self.s.blob(handoff_instruction)})
            messages.append({'role':'user','content':handoff_instruction})
            handoff,tokens=self.b.infer(messages,config|{'seed':config['seed']+step+100000,'handoff':True},self.s,run); used+=tokens
            # Preserve the generated response verbatim, including any reasoning emitted by the backend.
            h=self.s.blob(handoff)
            self.s.event(run,'handoff',{'instruction':self.s.blob(handoff_instruction),'message':h},handoff)
            result=self.s.add('result',{'checkpoint':checkpoint,'handoff':h,'snapshot':snapshot,'used_tokens':used,'steps':step},run)
        # No messages, KV slot, temporary HOME, /tmp, or writable workspace is reused by successors.
        self.b.post('/slots/0?action=erase',{})
        return run,result
    def worker(self,once=False):
        import fcntl
        with open(self.s.root/'worker.lock','a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            from .scheduling import migrate,advance
            migrate(self.s)
            for completed in self.s.db.execute("SELECT * FROM jobs WHERE status='done'").fetchall(): advance(self,completed)
            self.s.db.execute("UPDATE jobs SET status='queued' WHERE status IN ('running','paused')"); self.s.db.commit()
            while True:
                pause=self.s.db.execute("SELECT value FROM controls WHERE key='pause'").fetchone()
                if pause and pause[0]=='1': return
                row=self.s.db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY priority DESC,rowid LIMIT 1").fetchone()
                if not row: return
                # A backend outage must not consume the remaining experiment queue.
                try:
                    if hasattr(self.b,'health'): self.b.health()
                except Exception:
                    return
                run=row['run'] or self.s.add('run',{'checkpoint':row['checkpoint']},row['checkpoint'])
                self.s.db.execute("UPDATE jobs SET status='running',run=? WHERE id=?",(run,row['id'])); self.s.db.commit()
                try:
                    from .versioning import execute
                    _,result=execute(self,row['checkpoint'],run)
                    status='paused' if result=='paused' else 'done'; error=None
                except Exception as e:
                    status='failed'; error=repr(e); self.s.event(run,'failure',{'error':error})
                    # Covers archived-controller subprocess errors as well as direct calls.
                    try:
                        if hasattr(self.b,'health'): self.b.health()
                    except Exception:
                        status='paused'
                self.s.db.execute('UPDATE jobs SET status=?,error=? WHERE id=?',(status,error,row['id'])); self.s.db.commit()
                if status=='done':
                    advance(self,self.s.db.execute('SELECT * FROM jobs WHERE id=?',(row['id'],)).fetchone())
                if once or status=='paused': return
