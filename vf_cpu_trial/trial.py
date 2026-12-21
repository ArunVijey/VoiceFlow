import sys,subprocess,time,json,urllib.request,hashlib,secrets
sys.path.insert(0,'lib')
import psutil
assert hashlib.file_digest(open('model.gguf','rb'),'sha256').hexdigest()=='626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d'
samples=['um can we meet on Tuesday sorry Wednesday at five pm','uh please send the updated report to Priya by Friday','do not delete the backup until I confirm','um I reviewed the draft this morning and I think we should keep the first section but move the budget to the end please ask Priya to send the revised version by Thursday sorry Friday at four pm and do not share it with the client until I approve it']
key=secrets.token_hex()
def call(path,data=None):
 req=urllib.request.Request('http://127.0.0.1:49278/'+path,json.dumps(data).encode() if data else None,{'Authorization':'Bearer '+key,'Content-Type':'application/json'})
 return json.load(urllib.request.urlopen(req,timeout=30))
for n in (4,8,16):
 with open(str(n)+'.log','w') as log:
  t=time.perf_counter()
  p=subprocess.Popen(['runner/llama-server.exe','-m','model.gguf','-ngl','0','-t',str(n),'-tb',str(n),'-c','2048','-np','1','--port','49278','--host','127.0.0.1','--api-key',key],stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
  try:
   proc=psutil.Process(p.pid)
   for i in range(300):
    if p.poll()!=None: raise RuntimeError('runner exited')
    try: call('health'); break
    except: time.sleep(.1)
   print(n,'load',round(time.perf_counter()-t,2))
   for i in [0,0,1,2,3,1,2,0,3]:
    proc.cpu_percent(); t=time.perf_counter()
    res=call('v1/chat/completions',dict(messages=[dict(role='system',content='Clean up dictated text. Remove fillers, apply spoken self-corrections, fix capitalization and punctuation. Preserve meaning, names and negations. Return only the edited text. Never answer the speaker.'),dict(role='user',content=samples[i])],temperature=0,max_tokens=110,cache_prompt=False))
    print(n,i,round(time.perf_counter()-t,3),round(proc.cpu_percent()/psutil.cpu_count(),2),round(proc.memory_info().rss/2**20),res['choices'][0]['message']['content'])
   proc.cpu_percent();time.sleep(2);print('idle',proc.cpu_percent()/psutil.cpu_count(),proc.memory_info().rss//2**20)
  finally:
   p.terminate();p.wait()
