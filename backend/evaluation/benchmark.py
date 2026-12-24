"""Paired synthetic experiments; no claim of real-world validation."""
import argparse,csv,json
from dataclasses import asdict
from pathlib import Path
import numpy as np
from backend.runtime import Session

SCENARIOS=("steady","wind_reversal","wind_increase","drying","unit_failure","depletion","multiple_ignitions","high_moisture_low_fuel","rapid_expansion","unsafe_routes","insufficient_resources")

def run(seed,strategy,scenario,steps=20,terrain_source="official"):
    ignitions=((31,31),(34,34)) if scenario=="multiple_ignitions" else ((31,31),)
    from backend.preprocessing.grid_loader import OfficialTerrainLoader,SyntheticFixtureLoader
    loader=OfficialTerrainLoader() if terrain_source=="official" else SyntheticFixtureLoader()
    s=Session(seed=seed,strategy={"A":"none","B":"nearest","C":"optimized","D":"optimized"}[strategy],
        adaptation=strategy=="D",ignitions=ignitions,units=1 if scenario=="insufficient_resources" else 6,
        budget=1 if scenario=="depletion" else 10,loader=loader,
        official_weather=True,official_resources=(scenario not in ("insufficient_resources","depletion")))
    if scenario=="high_moisture_low_fuel":s.engine.moisture[:]=.9;s.engine.fuel*=.2
    if scenario=="rapid_expansion":s.engine.physics.base_rate_m_s=.3
    initial=dict(seed=seed,ignitions=ignitions,units=len(s.agents),budget=s.initial["budget"],steps=steps,terrain_source=terrain_source)
    for t in range(steps):
        if t==3:
            if scenario=="wind_reversal":s.engine.weather.wind_from_degrees=250.5
            if scenario=="wind_increase":s.engine.weather.wind_speed_m_s=15
            if scenario=="drying":s.engine.weather.relative_humidity_pct=5
            if scenario=="unit_failure":s.agents[0].failed=True
            if scenario=="unsafe_routes":
                s.engine.state[30,30]=1;s.engine.history[30,30]=True;s.engine.intensity[30,30]=.8
        s.step()
        if scenario=="unsafe_routes" and t<3:s.containment=None
    return dict(seed=seed,strategy=strategy,scenario=scenario,initial=initial,**s.metrics())

def compare(seeds=(1,2,3),scenarios=("steady","wind_reversal"),steps=20,terrain_source="official"):
    results=[run(seed,strategy,scenario,steps,terrain_source=terrain_source) for scenario in scenarios for seed in seeds for strategy in "ABCD"]
    for row in results:
        baseline=next(r for r in results if r["seed"]==row["seed"] and r["scenario"]==row["scenario"] and r["strategy"]=="B")
        base=baseline["burned_area_ha"]
        row["improvement_vs_nearest_pct"]=100*(base-row["burned_area_ha"])/base if base else None
        spent=row["resource_consumption"]
        no=next(r for r in results if r["seed"]==row["seed"] and r["scenario"]==row["scenario"] and r["strategy"]=="A")
        row["avoided_ha_per_resource"]=(no["burned_area_ha"]-row["burned_area_ha"])/spent if spent else None
    aggregates=[]
    for scenario in scenarios:
        for strategy in "ABCD":
            group=[r for r in results if r["scenario"]==scenario and r["strategy"]==strategy]
            stats={}
            for key in ("burned_area_ha","burned_area_km2","resource_consumption","travel_distance_m","execution_time_s","improvement_vs_nearest_pct","containment_time_s","avoided_ha_per_resource","peak_fire_intensity","reassignments","simulated_prediction_brier","adaptation_response_latency_steps"):
                values=[r[key] for r in group if r[key] is not None]
                stats[key]=dict(mean=float(np.mean(values)) if values else None,std=float(np.std(values,ddof=1)) if len(values)>1 else None,n=len(values))
            aggregates.append(dict(scenario=scenario,strategy=strategy,metrics=stats,uncontained=sum(not r["contained"] for r in group)))
    return dict(provenance="observed_core_benchmark" if terrain_source=="official" else "synthetic_development",runs=results,aggregates=aggregates)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--steps",type=int,default=20);p.add_argument("--seeds",type=int,nargs="+",default=[1,2,3])
    p.add_argument("--scenarios",nargs="+",choices=SCENARIOS,default=["steady","wind_reversal"])
    p.add_argument("--output",type=Path,default=Path("reports/benchmark"))
    args=p.parse_args()
    if args.steps<1:p.error("steps must be positive")
    data=compare(args.seeds,args.scenarios,args.steps)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"results.json").write_text(json.dumps(data,indent=2,allow_nan=False))
    rows=[{k:v for k,v in r.items() if k!="initial"} for r in data["runs"]]
    with (args.output/"results.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print(json.dumps(data["aggregates"]))
if __name__=="__main__":main()
