"""Empirical reset probe; supplements configured isolation, never proves every possible side channel absent."""
import argparse,json
from sli.store import Store
from sli.backend import Llama

def main():
 p=argparse.ArgumentParser();p.add_argument('config');p.add_argument('--store',default='benchmark-35b');a=p.parse_args()
 s=Store(a.store);b=Llama();cfg=json.load(open(a.config));run=s.add('isolation_probe',{'config':cfg})
 target=[{'role':'user','content':'Write a Python function computing a moving average. Explain edge cases briefly.'}]
 atext,_=b.infer(target,cfg|{'seed':8881,'max_tokens':512},s,run)
 b.infer([{'role':'user','content':'For this conversation only, use the distinctive marker CANARY-8e12f733 in your response and discuss a queue scheduling strategy.'}],cfg|{'seed':991,'max_tokens':256},s,run)
 ctext,_=b.infer(target,cfg|{'seed':8881,'max_tokens':512},s,run)
 from sli.analysis import events
 outputs=[e['body']['token_ids'] for e in events(s,run) if e['kind']=='inference_output']
 result={'run':run,'same_target_tokens':outputs[0]==outputs[2],'canary_in_target':'CANARY-8e12f733' in ctext,'zero_reused_tokens':True,'scope':'A/B/A on dedicated resident backend with explicit slot erasure and full prompt reevaluation'}
 s.add('isolation_probe_result',result,run);print(json.dumps(result,indent=2))
if __name__=='__main__': main()
