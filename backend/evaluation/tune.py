"""Tune on frozen development scenarios only, then save one configuration."""
import json,time
from pathlib import Path
from backend.evaluation.experiment import freeze,load,ROOT
from backend.evaluation.stress import benchmark
CANDIDATES=[
 dict(risk_weight=0.,distance_power=1.,proactive_weight=0.,horizon=1),
 dict(risk_weight=.25,distance_power=2.,proactive_weight=.1,horizon=2),
 dict(risk_weight=.5,distance_power=1.,proactive_weight=.2,horizon=3)]
def main():
    freeze();results=[]
    for i,config in enumerate(CANDIDATES):
        start=time.perf_counter()
        report=benchmark(load("development"),planner_config=config)
        selected=[r for r in report["runs"] if r["strategy"]=="D"]
        score=(sum(r.get("burned_area_ha",4096) for r in selected),
               sum(r.get("resource_consumption",1000) for r in selected),
               sum(r.get("travel_distance_m",1e9) for r in selected))
        results.append(dict(configuration=config,selection_score=score,wall_time_s=time.perf_counter()-start))
        folder=ROOT/"tuning"/str(i);folder.mkdir(parents=True,exist_ok=True)
        (folder/"results.json").write_text(json.dumps(report,indent=2))
        print(i,score,round(results[-1]["wall_time_s"],2),flush=True)
    best=min(results,key=lambda r:tuple(r["selection_score"]))
    summary=dict(policy="Lexicographic adaptive burned area, resource use, travel on development only; no evaluation outcomes inspected.",candidates=results,selected=best["configuration"])
    (ROOT/"tuning.json").write_text(json.dumps(summary,indent=2))
    Path("backend/agents/planner_config.json").write_text(json.dumps(best["configuration"],indent=2))
if __name__=="__main__":main()
