import hashlib, json, subprocess, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
PY=ROOT/'backend'/'.venv'/'Scripts'/'python.exe'
outs=['reports/blackout/blind_forecasts.csv','reports/blackout/blind_dispatch_plans.json']
records=[]
for ix in range(2):
 start=time.perf_counter()
 proc=subprocess.run([str(PY),'-m','backend.blackout.run'],cwd=ROOT,capture_output=True,text=True)
 dur=time.perf_counter()-start
 hashes={}
 for name in outs:
  p=ROOT/name; h=hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
  hashes[name]=h
 records.append({'run':ix+1,'exit_code':proc.returncode,'duration_seconds':round(dur,3),'stdout_tail':proc.stdout[-1000:],'stderr_tail':proc.stderr[-1000:],'outputs':hashes})
 if proc.returncode: break
result={'command':'backend/.venv/Scripts/python.exe -m backend.blackout.run','runs':records,'both_passed':len(records)==2 and all(x['exit_code']==0 for x in records),'outputs_identical':len(records)==2 and all(records[0]['outputs'][p]==records[1]['outputs'][p] for p in outs)}
(ROOT/'audit/evaluation/BLACKOUT_REPRO_RUN.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
