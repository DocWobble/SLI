import json,tempfile,unittest
from sli.backend import Llama
from sli.store import Store

class ProtocolBackend(Llama):
    def __init__(self): self.requests=[];self.cache_n=0
    def post(self,path,body):
        self.requests.append((path,body))
        if path=='/apply-template':value={'prompt':'|'.join(m.get('content','') for m in body['messages'])}
        elif path=='/tokenize':value={'tokens':[1,2,3]}
        elif path=='/detokenize':value={'content':'decoded'}
        elif path.startswith('/slots/'):value={'id_slot':0,'n_erased':10}
        else:value={'content':'answer\n\tα  ','tokens':[4,5,6],'timings':{'cache_n':self.cache_n},'truncated':False}
        raw=json.dumps(value,ensure_ascii=False).encode();return value,raw

class BackendTests(unittest.TestCase):
    def test_exact_request_and_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp);b=ProtocolBackend();config={'context':100,'max_tokens':40,'seed':9,'input_token_operations':[{'start':1,'end':2,'expected':[2],'tokens':[99,100]}]}
            text,tokens=b.infer([{'role':'user','content':'task'}],config,s,'run')
            self.assertEqual(text,'answer\n\tα  ');self.assertEqual(tokens,7)
            request=[body for path,body in b.requests if path=='/completion'][0]
            self.assertEqual(request['prompt'],[1,99,100,3]);self.assertFalse(request['cache_prompt'])
            e=json.loads(s.read(s.db.execute("SELECT object FROM events WHERE kind='inference_output'").fetchone()[0]));self.assertEqual(s.read(e['text']),text.encode());self.assertEqual(e['token_ids'],[4,5,6])
    def test_no_hidden_cache_and_context_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp);b=ProtocolBackend();cfg={'context':100,'max_tokens':40,'seed':9};b.cache_n=1
            with self.assertRaises(ValueError):b.infer([],cfg,s,'run')
            b.cache_n=0
            with self.assertRaises(ValueError):b.infer([],cfg|{'context':10},s,'run')
            with self.assertRaises(ValueError):b.infer([],cfg|{'input_token_operations':[{'start':0,'end':1,'expected':[999],'tokens':[]}]},s,'run')

class CacheBoundaryTests(unittest.TestCase):
    def test_cache_is_owned_by_one_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp);b=ProtocolBackend();cfg={'context':100,'max_tokens':40,'seed':1,'cache_within_generation':True}
            b.infer([],cfg,s,'generation-a');b.cache_n=2;b.infer([],cfg,s,'generation-a')
            requests=[body for path,body in b.requests if path=='/completion']
            self.assertFalse(requests[0]['cache_prompt']);self.assertTrue(requests[1]['cache_prompt'])
            with self.assertRaises(ValueError):b.infer([],cfg,s,'generation-b')
            b.cache_n=0;b.infer([],cfg,s,'generation-b')
            self.assertFalse([body for path,body in b.requests if path=='/completion'][-1]['cache_prompt'])
