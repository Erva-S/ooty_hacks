"""Start a real local Uvicorn process, capture responses, then shut it down."""
import json,subprocess,sys,time
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import URLError
def main():
    out=Path("reports/api");out.mkdir(parents=True,exist_ok=True)
    process=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    def call(path,body=None):
        data=json.dumps(body).encode() if body is not None else None
        with urlopen(Request("http://127.0.0.1:8765"+path,data=data,headers={"Content-Type":"application/json"}),timeout=30) as response:return json.load(response)
    try:
        for _ in range(100):
            if process.poll() is not None:raise RuntimeError("Backend process exited; check port 8765 availability")
            try:
                health=call("/health");break
            except URLError:time.sleep(.1)
        else:raise RuntimeError("Backend startup timed out")
        start=call("/api/simulation/start",{"seed":2026})
        step=call("/api/simulation/step",{"steps":2,"expected_revision":start["revision"]})
        (out/"health.json").write_text(json.dumps(health,indent=2))
        (out/"snapshot.json").write_text(json.dumps(step,indent=2))
        (out/"openapi.json").write_text(json.dumps(call("/openapi.json"),indent=2))
        assert step["timestep"]==2 and len(step["grid"]["states"])==64
        catalog=call("/api/stress/scenarios")
        sid=catalog["scenarios"][0]["scenario_id"]
        call("/api/simulation/reset",{})
        loaded=call("/api/stress/scenarios/"+sid+"/load",{"strategy":"D"})
        assert loaded["timestep"]==0
        result=call("/api/stress/benchmarks",{"scenario_ids":[sid]})
        retrieved=call("/api/stress/benchmarks/"+result["local_benchmark_id"])
        assert len(retrieved["runs"])==4
        (out/"stress_benchmark.json").write_text(json.dumps(retrieved,indent=2))
        print("Live HTTP smoke passed; responses saved under reports/api/")
    finally:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait()
if __name__=="__main__":main()
