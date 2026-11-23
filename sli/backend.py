import json, urllib.request, urllib.error, http.client, time, hashlib, uuid
from pathlib import Path
from .store import packed
from .protocol import template_request,render

class BackendResponseError(RuntimeError):
    """A failed backend response with whatever original bytes were received."""
    def __init__(self, message, raw=b''):
        super().__init__(message)
        self.raw=raw


class Llama:
    def __init__(self,url='http://127.0.0.1:8099'): self.url=url
    def health(self):
        with urllib.request.urlopen(self.url+'/health',timeout=5) as response:
            if json.load(response).get('status')!='ok': raise ConnectionError('Backend not ready')
    def post(self,path,body):
        request=urllib.request.Request(self.url+path,data=packed(body),headers={'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request,timeout=1800) as r: raw=r.read()
        except urllib.error.HTTPError as error:
            raise BackendResponseError('Backend HTTP status '+str(error.code),error.read()) from error
        except http.client.IncompleteRead as error:
            raise BackendResponseError('Incomplete backend HTTP response',error.partial) from error
        try: return json.loads(raw), raw
        except (ValueError,UnicodeError) as error:
            raise BackendResponseError('Backend response is not valid JSON',raw) from error
    def validate(self,config,store):
        # Dedicated, single-slot backend must expose the pinned model and server settings.
        with urllib.request.urlopen(self.url+'/props') as r: actual=json.loads(r.read())
        expected=json.loads(store.read(config['backend_props']))
        for key in ('model_path','default_generation_settings','chat_template','total_slots'):
            if actual.get(key)!=expected.get(key): raise ValueError('Backend configuration drift: '+key)
        if actual.get('total_slots',1)!=1: raise ValueError('A dedicated single-slot server is required')
        for path,key in [('server','backend_sha256'),('model','model_sha256')]:
            p=Path(config[path]); signature=(str(p),p.stat().st_size,p.stat().st_mtime_ns)
            cache=getattr(self,'_hash_cache',{})
            if signature not in cache:
                with p.open('rb') as f: cache[signature]=hashlib.file_digest(f,'sha256').hexdigest()
                self._hash_cache=cache
            if cache[signature]!=config[key]: raise ValueError('Pinned artifact drift: '+path)
    def tokenize(self,text,pieces=False):
        return self.post('/tokenize',{'content':text,'add_special':False,'parse_special':True,'with_pieces':pieces})[0]['tokens']
    def detokenize(self,tokens): return self.post('/detokenize',{'tokens':tokens})[0]['content']
    def input_size(self,messages,config):
        prompt,_=render(self,messages,config)
        return len(self.tokenize(prompt['prompt']))
    def infer(self,messages,config,store,run):
        from . import verify_sources
        verify_sources()
        prompt,template_raw=render(self,messages,config)
        ids=self.tokenize(prompt['prompt']); original_ids=ids[:]
        for operation in config.get('input_token_operations',[]):
            a,z=operation['start'],operation['end']
            if ids[a:z]!=operation['expected']: raise ValueError('Raw input token edit preimage changed')
            ids=ids[:a]+operation['tokens']+ids[z:]
        maximum=config['context']-len(ids) if config.get('handoff') else config['max_tokens']
        if maximum<32 or len(ids)+maximum>config['context']: raise ValueError('Context budget exceeded; refusing implicit truncation')
        reuse=bool(config.get('cache_within_generation',False)) and getattr(self,'_owner',None)==run
        if reuse: erased,erase_raw={'reused_within_run':run},packed({'reused_within_run':run})
        else: erased,erase_raw=self.post('/slots/0?action=erase',{})
        request={'prompt':ids,'n_predict':maximum,'seed':config['seed'],
                 'temperature':config.get('temperature',0.7),'top_p':config.get('top_p',0.9),
                 'cache_prompt':reuse,'return_tokens':True,'id_slot':0,'stream':False}
        attempt=uuid.uuid4().hex
        store.event(run,'inference_input',{'attempt':attempt,'messages':messages,'template_response':store.blob(template_raw),
                    'prompt_utf8':store.blob(prompt['prompt']),'token_ids':ids,'original_token_ids':original_ids,'actual_prompt_detokenized':store.blob(self.detokenize(ids)), 'request':request,
                    'erase_response':store.blob(erase_raw)},'\n'.join(m['content'] for m in messages))
        from .budgets import reserve,reconcile
        reservation=len(ids)+maximum; group=reserve(store,config,reservation)
        import subprocess
        try:
            telemetry=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,power.draw,temperature.gpu','--format=csv,noheader'],capture_output=True,timeout=5)
            gpu_sample=telemetry.stdout
            gpu_available=(telemetry.returncode==0)
        except (FileNotFoundError,subprocess.TimeoutExpired):
            gpu_sample=b''
            gpu_available=False
        store.event(run,'gpu',{'sample':store.blob(gpu_sample),'available':gpu_available,
                              'phase':'before_inference'})
        start=time.monotonic()
        try: result,raw=self.post('/completion',request)
        except BaseException as error:
            self._owner=None
            partial=getattr(error,'raw',None)
            store.event(run,'inference_attempt_failed',{'attempt':attempt,'error':repr(error),
                        'received_bytes':store.blob(partial) if partial is not None else None,
                        'seconds':time.monotonic()-start})
            raise
        # Commit the exact response before validating its structure, interpreting
        # a finish reason, checking cache isolation, or reconciling accounting.
        raw_hash=store.blob(raw)
        store.event(run,'inference_response_raw',{'attempt':attempt,'response':raw_hash,
                    'seconds':time.monotonic()-start})
        if not isinstance(result,dict) or not isinstance(result.get('content'),str):
            self._owner=None
            raise ValueError('Backend response has no textual content; raw response retained')
        output_ids=result.get('tokens') or []
        store.event(run,'inference_output',{'attempt':attempt,'response':raw_hash,'text':store.blob(result['content']),
                    'token_ids':result.get('tokens'),'seconds':time.monotonic()-start,
                    'backend_stop_reason':result.get('stop_type',result.get('finish_reason')),
                    'backend_truncated':result.get('truncated'),
                    'backend_timings':result.get('timings')},result['content'])
        reconcile(store,group,reservation,len(ids)+len(output_ids))
        if not result.get('tokens'): raise ValueError('Backend did not return generated token IDs')
        cache_n=result.get('timings',{}).get('cache_n')
        if cache_n is None or (not reuse and cache_n!=0):
            self._owner=None; raise ValueError('Backend did not establish zero cross-context reused KV tokens')
        self._owner=run
        if result.get('truncated'): raise ValueError('Backend truncated context')
        return result['content'],len(ids)+len(result['tokens'])
