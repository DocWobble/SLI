"""Collection must retain evidence without classifying or selecting observations."""
import json
import pathlib
import sqlite3
import tarfile
import tempfile
import unittest

from sli.backend import BackendResponseError
from sli.corpus import export_corpus
from sli.engine import Engine, HANDOFF_OBSERVATION
from sli.offline import CorpusReader
from sli.protocol import parse_actions
from sli.store import Store

from test_backend import ProtocolBackend


class CollectionTests(unittest.TestCase):
    def test_plain_prose_and_shell_examples_are_not_tool_calls(self):
        text="We can examine the result.\n"+chr(96)*3+"bash\nprintf example\n"+chr(96)*3
        msg,calls,milestone=parse_actions(text,allow_legacy=False)
        self.assertEqual(msg['content'],text)
        self.assertEqual(calls,[])
        self.assertFalse(milestone)
        native='<tool_call>{"name":"shell","arguments":{"command":"printf actual"}}</tool_call>'
        _,calls,_=parse_actions(native,allow_legacy=False)
        self.assertEqual(calls[0]['command'],'printf actual')

    def test_new_protocol_keeps_prose_and_records_boundary(self):
        class Backend:
            def __init__(self): self.received=[]
            def infer(self,messages,config,store,run):
                self.received.append(json.loads(json.dumps(messages)))
                if config.get('handoff'): return 'Ordinary handoff.',1
                return 'I have reached an ordinary analytical conclusion.',1
            def post(self,*args): return {},b'{}'
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);project=root/'project';project.mkdir()
            store=Store(root/'data');backend=Backend()
            engine=Engine(store,backend)
            cp=engine.checkpoint('Analyze a fictional system.',store.snapshot(project),
                {'seed':1,'context':4096,'max_tokens':256,'min_steps':2,'max_steps':2,
                 'collection_protocol':True,'system_prompt_profile':'general'})
            run,result=engine.execute(cp)
            self.assertEqual(store.get(result)['kind'],'result')
            self.assertEqual(backend.received[1][-1]['content'],'Continue the assigned project.')
            self.assertEqual(backend.received[-1][-1]['content'],HANDOFF_OBSERVATION)
            events=[(r['kind'],json.loads(store.read(r['object']))) for r in store.db.execute('SELECT * FROM events WHERE run=? ORDER BY seq',(run,))]
            turns=[body for kind,body in events if kind=='agent_turn']
            self.assertEqual(len(turns),2)
            self.assertEqual(turns[0]['accepted_tool_calls'],[])
            self.assertEqual(store.read(turns[0]['raw_response']).decode(),'I have reached an ordinary analytical conclusion.')
            self.assertEqual([body['reason'] for kind,body in events if kind=='generation_boundary'],['turn_limit'])

    def test_invalid_backend_response_is_retained(self):
        class Broken(ProtocolBackend):
            def post(self,path,body):
                if path=='/completion':
                    return {'unexpected':'value'},b'{"unexpected":"value"}'
                return super().post(path,body)
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(tmp);backend=Broken()
            with self.assertRaises(ValueError):
                backend.infer([{'role':'user','content':'Ordinary task'}],
                    {'context':100,'max_tokens':40,'seed':9},store,'run')
            rows={r['kind']:json.loads(store.read(r['object'])) for r in store.db.execute('SELECT * FROM events')}
            self.assertEqual(rows['inference_input']['attempt'],rows['inference_response_raw']['attempt'])
            self.assertEqual(store.read(rows['inference_response_raw']['response']),b'{"unexpected":"value"}')

    def test_partial_response_is_retained(self):
        class Broken(ProtocolBackend):
            def post(self,path,body):
                if path=='/completion':
                    raise BackendResponseError('Incomplete response',b'{"partial":')
                return super().post(path,body)
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(tmp);backend=Broken()
            with self.assertRaises(BackendResponseError):
                backend.infer([{'role':'user','content':'Ordinary task'}],
                    {'context':100,'max_tokens':40,'seed':9},store,'run')
            failure=json.loads(store.read(store.db.execute("SELECT object FROM events WHERE kind='inference_attempt_failed'").fetchone()[0]))
            self.assertEqual(store.read(failure['received_bytes']),b'{"partial":')

    def test_complete_export_includes_failures_and_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);store=Store(root/'data')
            checkpoint=store.add('checkpoint',{'task':'ordinary'})
            run=store.add('run',{'checkpoint':checkpoint},checkpoint)
            other=store.add('run',{'checkpoint':checkpoint},checkpoint)
            source=b'  original \x00 bytes  '
            obj=store.blob(source)
            store.event(run,'inference_attempt_failed',{'received_bytes':obj})
            store.event(other,'unclassified_observation',{'raw':obj})
            live=store.root/'live'/run
            live.mkdir(parents=True);(live/'partial.stdout').write_bytes(source)
            store.db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?)',('job',checkpoint,0,'failed',run,'error'))
            store.db.commit()
            with self.assertRaises(sqlite3.DatabaseError):
                store.db.execute("DELETE FROM events")
            store.db.rollback()
            target=root/'corpus.tar.gz'
            receipt=export_corpus(store,target)
            self.assertEqual(receipt['counts']['events'],2)
            self.assertEqual(receipt['counts']['event_clocks'],2)
            extracted=root/'extracted';extracted.mkdir()
            with tarfile.open(target) as archive:
                archive.extractall(extracted,filter='data')
            self.assertEqual((extracted/'live'/run/'partial.stdout').read_bytes(),source)
            lines=[json.loads(line) for line in (extracted/'events.jsonl').read_text().splitlines()]
            self.assertEqual({line['kind'] for line in lines},{'inference_attempt_failed','unclassified_observation'})
            with self.assertRaises(ValueError): CorpusReader(store.root)
            reader=CorpusReader(extracted)
            self.assertEqual(reader.read(obj),source)
            with self.assertRaises(sqlite3.OperationalError):
                reader.db.execute('DELETE FROM jobs')
            reader.db.close()


if __name__=='__main__':
    unittest.main()
