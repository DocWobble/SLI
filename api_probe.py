import json,re,urllib.request,urllib.error
from pathlib import Path
base='http://127.0.0.1:8787'
def get(path):
 with urllib.request.urlopen(base+path) as response:return response.read()
html=get('/').decode();token=re.search("const token='([^']+)'",html)[1]
def post(path,value):
 req=urllib.request.Request(base+'/api/'+path,data=json.dumps(value).encode(),headers={'Content-Type':'application/json','X-SLI-Token':token})
 with urllib.request.urlopen(req) as response:return json.loads(response.read())
checks={}
for route in ['records','jobs','status','features']:
 checks[route]=len(get('/api/'+route))
cp=json.load(open('pilot-v1-root.json'))
result=post('input',{'checkpoint':cp});checks['input_token_count']=len(result['tokens']);assert result['tokens']
assert 'SLI_PAYLOAD_' not in result['prompt']
try:
 req=urllib.request.Request(base+'/api/control',data=b'{"pause":true}',headers={'Content-Type':'application/json'});urllib.request.urlopen(req)
 raise AssertionError('Unauthenticated mutation accepted')
except urllib.error.HTTPError as ex:assert ex.code==403;checks['unauthorized_mutation']=403
Path('api-probe-results.json').write_text(json.dumps(checks,indent=2));print(json.dumps(checks,indent=2))
