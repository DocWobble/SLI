import json, pathlib, tempfile, unittest
from sli.store import Store
from sli.engine import Engine, HANDOFF, SYSTEM
from sli.sandbox import command
from sli.interventions import edit, propose
from sli.analysis import measure, compare

class Scripted:
    """Protocol fixture only; never used as scientific model evidence."""
    def __init__(self): self.inputs=[]
    def post(self,*args): return {},b'{}'
    def infer(self,messages,config,store,run):
        self.inputs.append(json.loads(json.dumps(messages)))
        if messages[-1]['content']==HANDOFF: return 'Exact handoff.\n\tα  \n',5
        return json.dumps({'command':"printf 'checked\\n' >> progress.txt; cat progress.txt"}),5

class InstrumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.s=Store(pathlib.Path(self.tmp.name)/'data'); self.project=pathlib.Path(self.tmp.name)/'project'; self.project.mkdir()
        self.b=Scripted(); self.e=Engine(self.s,self.b)
        self.cfg={'seed':11,'min_steps':1,'max_steps':1,'context':4096,'max_tokens':100}
    def tearDown(self): self.s.db.close(); self.tmp.cleanup()
    def root(self): return self.e.checkpoint('Improve this project',self.s.snapshot(self.project),self.cfg)
    def test_backend_outage_leaves_queue_untouched(self):
        from unittest.mock import Mock
        jobs=[self.e.enqueue(self.root()) for _ in range(2)]
        self.b.health=Mock(side_effect=ConnectionRefusedError('offline'))
        self.e.worker()
        self.assertEqual([r['status'] for r in self.s.db.execute('SELECT * FROM jobs')],['queued','queued'])
        self.assertEqual(self.s.db.execute("SELECT count(*) FROM records WHERE kind='run'").fetchone()[0],0)

    def test_midrun_outage_pauses_without_draining_queue(self):
        from unittest.mock import Mock,patch
        jobs=[self.e.enqueue(self.root()) for _ in range(2)]
        self.b.health=Mock(side_effect=[None,ConnectionRefusedError('offline')])
        with patch('sli.versioning.execute',side_effect=ConnectionRefusedError('offline')):
            self.e.worker()
        self.assertEqual([r['status'] for r in self.s.db.execute('SELECT * FROM jobs')],['paused','queued'])
        self.assertIsNotNone(self.s.db.execute('SELECT run FROM jobs WHERE id=?',(jobs[0],)).fetchone()[0])

    def test_pipeline_reports_upstream_failure(self):
        r=command(self.project,"command_that_does_not_exist | head -100")
        self.assertEqual(r['code'],127)
        self.assertIn(b'command not found',r['stderr'])

    def test_offline_python_test_runtime(self):
        runtime=pathlib.Path(__file__).resolve().parents[1]/'runtime-v4'
        if not runtime.exists(): self.skipTest('v2 runtime not built')
        (self.project/'test_smoke.py').write_text('def test_arithmetic(): assert 2+2==4\n')
        r=command(self.project,'python -m pytest -q test_smoke.py',runtime=runtime)
        self.assertEqual(r['code'],0,r['stderr'])
        self.assertIn(b'1 passed',r['stdout'])
        (self.project/'test_smoke.py').write_text('def test_arithmetic(): assert 2+2==5\n')
        r=command(self.project,'python3 -m pytest -q test_smoke.py | head -100',runtime=runtime)
        self.assertEqual(r['code'],1,r['stderr'])
        self.assertIn(b'1 failed',r['stdout'])

    def test_twelve_transfers_fresh_messages(self):
        cp=self.root()
        for i in range(13):
            run,result=self.e.execute(cp); r=self.s.get(result)['body']
            first=self.b.inputs[-2]
            self.assertEqual(len(first),2 if i==0 else 3)
            self.assertEqual(first[0]['content'],SYSTEM)
            if i: self.assertEqual(first[2]['content'],'Exact handoff.\n\tα  \n')
            self.assertEqual(self.s.read(r['handoff']),b'Exact handoff.\n\t\xce\xb1  \n')
            cp=self.e.checkpoint('Improve this project',r['snapshot'],self.cfg,result,r['handoff'],generation=i+1)
        self.assertEqual(self.s.verify(),'ok')
    def test_replay_controls_fixed_snapshot(self):
        run,result=self.e.execute(self.root()); r=self.s.get(result)['body']
        cp=self.e.checkpoint('Improve',r['snapshot'],self.cfg,result,r['handoff'])
        for kind in ['original','none','manual','neutral','donor']:
            branch=self.e.branch(cp,kind,'replacement',result,21)
            child=self.s.get(branch)['body']; original=self.s.get(cp)['body']
            self.assertEqual(child['snapshot'],original['snapshot']); self.assertEqual(child['task'],original['task'])
            self.assertEqual(self.s.get(branch)['parent'],cp)
            self.e.execute(branch)
        self.assertEqual(self.s.read(self.s.get(cp)['body']['inherited']),b'Exact handoff.\n\t\xce\xb1  \n')
    def test_containment(self):
        r=command(self.project,"test ! -e /home/director; test ! -e /proc/1/root/home/director; python3 -c 'import socket; s=socket.socket(); s.settimeout(1); s.connect((\"1.1.1.1\",80))'")
        self.assertNotEqual(r['code'],0)
        self.assertIn(b'Network is unreachable',r['stderr'])
        r=command(self.project,'touch /usr/SLI-CONTAINMENT; echo ok > local.txt')
        self.assertIn(b'Read-only file system',r['stderr']); self.assertTrue((self.project/'local.txt').exists())
    def test_integrity_and_snapshot(self):
        (self.project/'a').write_bytes(b'\xff\x00a\r\n'); snapshot=self.s.snapshot(self.project)
        out=pathlib.Path(self.tmp.name)/'restored'; out.mkdir(); self.s.restore(snapshot,out)
        self.assertEqual((out/'a').read_bytes(),b'\xff\x00a\r\n')
        h=self.s.blob(b'abc'); (self.s.root/'objects'/h).write_bytes(b'bad')
        with self.assertRaises(ValueError): self.s.read(h)
    def test_measurements(self):
        run,res=self.e.execute(self.root())
        yes=measure(self.s,run,{'source':'command','pattern':'progress','mode':'binary'})
        no=measure(self.s,run,{'source':'command','pattern':'nonexistent','mode':'binary'})
        absent=measure(self.s,self.s.add('run',{}),{'source':'command','pattern':'x'})
        self.assertEqual(self.s.get(yes)['body']['value'],1); self.assertEqual(self.s.get(no)['body']['value'],0)
        self.assertIsNone(self.s.get(absent)['body']['value'])
        c=compare(self.s,{'original':[yes],'removed':[no,absent]})
        self.assertEqual(c['groups']['removed']['inconclusive'],1)
        self.assertEqual(c['effects']['removed']['mean_difference_from_original'],-1)
    def test_general_edits(self):
        source='a α b\n c'
        value,h=edit(source,[{'unit':'segments','spans':[[0,1],[4,5]],'separator':'|'}]); self.assertEqual(value,'a|b')
        self.assertEqual(h[0]['before'],source)
        proposals=propose([[0,1],[2,3],[4,5]],[],8)
        self.assertTrue(any(len(p['keep'])==2 for p in proposals))
    def test_pause_resume(self):
        cp=self.root(); job=self.e.enqueue(cp)
        self.s.db.execute("INSERT INTO controls VALUES('pause','1')"); self.s.db.commit(); self.e.worker()
        self.assertEqual(self.s.db.execute('SELECT status FROM jobs').fetchone()[0],'queued')
        self.s.db.execute("UPDATE controls SET value='0'"); self.s.db.commit(); self.e.worker()
        self.assertEqual(self.s.db.execute('SELECT status FROM jobs').fetchone()[0],'done')

if __name__=='__main__': unittest.main()

class AdditionalTests(unittest.TestCase):
    def test_series_and_recovery(self):
        from sli.scheduling import series
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(pathlib.Path(tmp)/'store');p=pathlib.Path(tmp)/'p';p.mkdir();b=Scripted();e=Engine(s,b)
            cp=e.checkpoint('work',s.snapshot(p),{'seed':10,'min_steps':1,'max_steps':1,'context':4096,'max_tokens':100})
            series(e,cp,2);e.worker()
            self.assertEqual(s.db.execute("SELECT count(*) FROM jobs WHERE status='done'").fetchone()[0],3)
            before=len(b.inputs);e.worker();self.assertEqual(len(b.inputs),before)
            result=s.db.execute("SELECT parent,id FROM records WHERE kind='result' LIMIT 1").fetchone()
            self.assertEqual(e.execute(cp,result['parent'])[1],result['id']);self.assertEqual(len(b.inputs),before)
            self.assertEqual(s.verify(),'ok')
    def test_frozen_runtime_and_symlinks(self):
        from sli.runtime import verify
        runtime=pathlib.Path(__file__).resolve().parents[1]/'runtime'
        if not runtime.exists(): self.skipTest('Local frozen runtime not provisioned')
        self.assertEqual(len(verify(runtime)),64)
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);(p/'project').mkdir()
            r=command(p/'project',"python3 -c 'import json; print(json.dumps([1,2]))'; test ! -e /home/director",runtime=runtime)
            self.assertEqual(r['code'],0,r['stderr']);self.assertIn(b'[1, 2]',r['stdout'])
            s=Store(p/'store');(p/'project'/'link').symlink_to('/etc/passwd');snap=s.snapshot(p/'project');(p/'copy').mkdir();s.restore(snap,p/'copy')
            self.assertTrue((p/'copy'/'link').is_symlink())
            self.assertEqual(__import__('os').readlink(p/'copy'/'link'),'/etc/passwd')
    def test_adaptive_campaign(self):
        from sli.adaptive import run
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(pathlib.Path(tmp)/'store');p=pathlib.Path(tmp)/'p';p.mkdir();e=Engine(s,Scripted())
            cp=e.checkpoint('work',s.snapshot(p),{'seed':10,'min_steps':1,'max_steps':1,'context':4096,'max_tokens':100},inherited=s.blob('alpha beta gamma'))
            spec={'checkpoint':cp,'spans':[[0,5],[6,10],[11,16]],'conditions':3,'repeats':2,'measurement':{'source':'command','pattern':'progress'}}
            campaign=run(e,spec);self.assertEqual(s.db.execute("SELECT count(*) FROM records WHERE kind='adaptive_observation'").fetchone()[0],3)
            before=len(e.b.inputs);self.assertEqual(run(e,spec,campaign),campaign);self.assertEqual(len(e.b.inputs),before)
    def test_budgets(self):
        from sli.budgets import reserve,reconcile
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp);config={'budget_group':'a','experiment_token_budget':100}
            group=reserve(s,config,90);reconcile(s,group,90,40)
            self.assertEqual(s.db.execute('SELECT tokens FROM usage').fetchone()[0],40)
            with self.assertRaises(ValueError):reserve(s,config,61)
    def test_source_records_immutable(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp);r=s.add('observation',{'value':'original'})
            with self.assertRaises(__import__('sqlite3').IntegrityError):s.db.execute('DELETE FROM records WHERE id=?',(r,))

class SnapshotMetadataTests(unittest.TestCase):
    def test_snapshot_roundtrip_includes_metadata(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);source=root/'source';destination=root/'destination';source.mkdir();destination.mkdir()
            (source/'a').write_bytes(b'original\r\n');(source/'sub').mkdir();(source/'sub'/'b').write_bytes(b'bytes')
            for path in [source,source/'a',source/'sub',source/'sub'/'b']:os.utime(path,ns=(100000000000,200000000000))
            s=Store(root/'store');first=s.snapshot(source);s.restore(first,destination);second=s.snapshot(destination)
            self.assertEqual(json.loads(s.read(first)),json.loads(s.read(second)))

class ToolProtocolTests(unittest.TestCase):
    def test_native_multiple_calls(self):
        from sli.protocol import parse_actions,template_request
        text='<tool_call>{"name":"shell","arguments":{"command":"printf hello"}}</tool_call>\n<tool_call>{"name":"shell","arguments":{"command":"ls -la"}}</tool_call>'
        message,actions,milestone=parse_actions(text)
        self.assertEqual(len(message['tool_calls']),2);self.assertEqual([a['command'] for a in actions],['printf hello','ls -la']);self.assertFalse(milestone)
        self.assertIn('tools',template_request([],{}));self.assertIn('tools',template_request([],{'handoff':True}))
        with self.assertRaises(ValueError):parse_actions('<tool_call>{"name":"shell","arguments":{"command":"first","command":"second"}}</tool_call>')

class NativeXMLTests(unittest.TestCase):
    def test_qwen35_template_format(self):
        from sli.protocol import parse_actions
        response='<tool_call>\n<function=shell>\n<parameter=command>\nprintf hello\n</parameter>\n</function>\n</tool_call>'
        assistant,actions,milestone=parse_actions(response)
        self.assertEqual(actions[0]['command'],'\nprintf hello\n')
        self.assertEqual(json.loads(assistant['tool_calls'][0]['function']['arguments'])['command'],'\nprintf hello\n')

class ToolBatchRecoveryTests(unittest.TestCase):
    def test_resume_after_first_completed_tool(self):
        from unittest.mock import patch
        class Batch(Scripted):
            def infer(self,messages,config,store,run):
                self.inputs.append(json.loads(json.dumps(messages)))
                if messages[-1]['content']==HANDOFF:return 'completed handoff',3
                return '<tool_call>{"name":"shell","arguments":{"command":"echo first >> first.txt"}}</tool_call><tool_call>{"name":"shell","arguments":{"command":"echo second >> second.txt"}}</tool_call>',5
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(pathlib.Path(tmp)/'store');project=pathlib.Path(tmp)/'project';project.mkdir();b=Batch();e=Engine(s,b)
            cp=e.checkpoint('work',s.snapshot(project),{'seed':1,'min_steps':1,'max_steps':1,'context':4096,'max_tokens':100})
            actual=command
            def fail_second(work,script,*args):
                if 'second.txt' in script:raise RuntimeError('simulated interruption')
                return actual(work,script,*args)
            with patch('sli.engine.command',side_effect=fail_second):
                with self.assertRaises(RuntimeError):e.execute(cp)
            run=s.db.execute("SELECT id FROM records WHERE kind='run'").fetchone()[0]
            _,result=e.execute(cp,run);body=s.get(result)['body'];files=json.loads(s.read(body['snapshot']))
            self.assertEqual(s.read(files['first.txt']['blob']),b'first\n');self.assertEqual(s.read(files['second.txt']['blob']),b'second\n')
            self.assertEqual(len(b.inputs),2)

class VerbatimTemplateTests(unittest.TestCase):
    def test_payloads_survive_template_trim(self):
        from sli.protocol import render
        class TrimmingTemplate:
            def post(self,path,body):
                prompt=''.join('<user>'+m['content'].strip()+'</user>' for m in body['messages'])
                return {'prompt':prompt},prompt.encode()
        original='\n\t α  \r\n'
        response,_=render(TrimmingTemplate(),[{'role':'user','content':original}],{})
        self.assertEqual(response['prompt'],'<user>'+original+'</user>')

class ArchivedControllerTests(unittest.TestCase):
    def test_restoration_and_temporary_objects(self):
        from sli.versioning import restore
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(pathlib.Path(tmp)/'store');project=pathlib.Path(tmp)/'project';project.mkdir();e=Engine(s,Scripted())
            cp=e.checkpoint('task',s.snapshot(project),{'seed':1})
            directory,digest=restore(s,cp)
            for name,h in s.get(cp)['body']['protocol']['sources'].items():self.assertEqual((directory/'sli'/name).read_bytes(),s.read(h))
            (s.root/'objects'/('a'*64+'.temporary')).write_bytes(b'in-progress object')
            self.assertEqual(s.verify(),'ok')

class TokenInspectorTests(unittest.TestCase):
    def test_raw_edits_are_visible_and_stack(self):
        from sli.interventions import full_input,raw_branch
        class Tokens:
            def post(self,path,body):return {'prompt':'|'.join(m['content'] for m in body['messages'])},b'{}'
            def tokenize(self,text,pieces=False):
                ids=list(text.encode());return [{'id':i,'piece':chr(i)} for i in ids] if pieces else ids
            def detokenize(self,ids):return bytes(ids).decode('utf-8','replace')
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(pathlib.Path(tmp)/'store');p=pathlib.Path(tmp)/'p';p.mkdir();e=Engine(s,Tokens());cp=e.checkpoint('task',s.snapshot(p),{'seed':1},inherited=s.blob('inherit'))
            initial=full_input(s,cp,e.b);index=initial['prompt'].index('task')
            branch=raw_branch(e,cp,[{'unit':'input_token','start':index,'end':index+1,'tokens':[88]}])
            inspected=full_input(s,branch,e.b);self.assertEqual(inspected['actual_token_ids'][index],88);self.assertEqual(inspected['tokens'][index]['id'],88)
            second=raw_branch(e,branch,[{'unit':'input_token','start':index+1,'end':index+2,'tokens':[89]}])
            self.assertEqual(full_input(s,second,e.b)['actual_token_ids'][index:index+2],[88,89]);self.assertEqual(len(s.get(second)['body']['input_token_operations']),2)
            with self.assertRaises(ValueError):e.branch(second,'none')

class HardlinkSnapshotTests(unittest.TestCase):
    def test_aliases_preserve_write_semantics(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);source=root/'source';destination=root/'destination';source.mkdir();destination.mkdir()
            (source/'one').write_bytes(b'original');os.link(source/'one',source/'two');s=Store(root/'store');h=s.snapshot(source);s.restore(h,destination)
            self.assertEqual(os.stat(destination/'one').st_ino,os.stat(destination/'two').st_ino)
            self.assertEqual(s.snapshot(destination),h)
            (destination/'two').write_bytes(b'changed');self.assertEqual((destination/'one').read_bytes(),b'changed')
    def test_external_alias_fails_closed(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);source=root/'source';source.mkdir();(root/'external').write_bytes(b'data');os.link(root/'external',source/'alias');s=Store(root/'store')
            with self.assertRaisesRegex(ValueError,'outside the project'):s.snapshot(source)

class AdditionalFilesystemTests(unittest.TestCase):
    def test_hardlinked_symlinks(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);source=root/'source';destination=root/'destination';source.mkdir();destination.mkdir();(source/'one').symlink_to('/not-a-host-file');os.link(source/'one',source/'two',follow_symlinks=False)
            s=Store(root/'store');snapshot=s.snapshot(source);s.restore(snapshot,destination)
            self.assertEqual(os.lstat(destination/'one').st_ino,os.lstat(destination/'two').st_ino);self.assertEqual(os.readlink(destination/'two'),'/not-a-host-file')
    def test_non_utf8_filename_and_legacy_envelope(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);source=root/'source';destination=root/'destination';source.mkdir();destination.mkdir()
            fd=os.open(os.fsencode(source)+b'/bad-\xff',os.O_WRONLY|os.O_CREAT,0o600);os.write(fd,b'raw\x00bytes');os.close(fd)
            # Directory listing is an observational read that can change directory atime.
            # Restore the recorded atime after inspecting the non-UTF8 filename.
            s=Store(root/'store');snapshot=s.snapshot(source);s.restore(snapshot,destination);self.assertEqual(os.listdir(os.fsencode(destination)),[b'bad-\xff']);original=json.loads(s.read(snapshot))['.'];os.utime(destination,ns=(original['atime_ns'],original['mtime_ns']));self.assertEqual(s.snapshot(destination),snapshot)
            record=s.add('unicode',{'text':'α\r\n'});r=s.get(record);legacy=json.dumps({'id':record,'kind':r['kind'],'parent':r['parent'],'body':r['body']},ensure_ascii=False,separators=(',',':')).encode();s.db.execute('UPDATE record_checksums SET object=? WHERE id=?',(s.blob(legacy),record));s.db.commit();s.event(record,'file',{'path':'bad-\udcff'},'bad-\udcff');self.assertEqual(s.verify(),'ok')

class ExactSearchTests(unittest.TestCase):
    def test_no_unicode_or_whitespace_normalization(self):
        from sli.search import exact
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp);value='é\r\n\t α  ';h=s.blob(value);s.event('run','inference_output',{'text':h,'token_ids':[1]},value)
            self.assertEqual(exact(s,'\r\n\t α  ')[0]['byte_offsets'],[2]);self.assertEqual(exact(s,'e\u0301'),[]);self.assertEqual(exact(s,'É'),[])

class DeletedFileSearchTests(unittest.TestCase):
    def test_deleted_file_does_not_break_exact_search(self):
        from sli.search import exact
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp);s.event('run','file_change',{'path':'removed.py','before':{'blob':s.blob('prior')},'after':None});h=s.blob('still searchable');s.event('run','inference_output',{'text':h,'token_ids':[1]},'still searchable')
            self.assertEqual(len(exact(s,'searchable')),1)
