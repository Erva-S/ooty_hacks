"""Fixed development/evaluation splits and reproducible before/after measurement."""
import argparse,cProfile,hashlib,json,pstats,time,tracemalloc
from pathlib import Path
from backend.evaluation.scenario_schema import SyntheticScenario
from backend.evaluation.stress import benchmark
from backend.evaluation.generated_scenarios import write_results
ROOT=Path("artifacts/evaluation")
def freeze():
    ROOT.mkdir(parents=True,exist_ok=True)
    if (ROOT/"split_manifest.json").exists():return
    base=json.loads(Path("backend/data/fixtures/stress_catalog.json").read_text())
    paths={}
    for split,parity in (("development",0),("evaluation",1)):
        cases=[]
        for i,x in enumerate(base):
            if i%2!=parity:continue
            for seed in (711,812):
                for budget in (1.,4.):
                    y=json.loads(json.dumps(x))
                    y.update(seed=seed+i,horizon_steps=12,budget_per_unit=budget)
                    y["scenario_id"]=f"{split}-{i}-{seed}-{int(budget)}";y["name"]=y["scenario_id"]
                    # Held-out combinations are newly frozen, not prior catalog results.
                    if split=="evaluation":
                        y["weather"]["temperature_c"]=39.
                        y["weather"]["relative_humidity_pct"]=18.
                        y["environment"]["moisture_fraction"]=.09
                    cases.append(y)
        path=ROOT/(split+".json");path.write_text(json.dumps(cases,indent=2))
        paths[split]=dict(file=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),count=len(cases))
    (ROOT/"split_manifest.json").write_text(json.dumps(dict(partitions=paths,policy="Tune on development only; inspect evaluation after configuration frozen. Synthetic families previously known; no real-world generalization claim."),indent=2))
def load(split):
    manifest=json.loads((ROOT/"split_manifest.json").read_text())["partitions"][split]
    path=Path(manifest["file"])
    if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest["sha256"]:raise ValueError("Frozen split changed")
    return [SyntheticScenario.model_validate(x) for x in json.loads(path.read_text())]
def execute(label,split):
    started=time.perf_counter();result=benchmark(load(split))
    result["wall_time_s"]=time.perf_counter()-started
    write_results(ROOT/label/split,result)
    print(label,split,"runs",len(result["runs"]),"seconds",round(result["wall_time_s"],3),flush=True)
def profile(label):
    cases=load("development")[:2]
    profiler=cProfile.Profile();profiler.enable()
    benchmark(cases)
    profiler.disable()
    folder=ROOT/label;folder.mkdir(parents=True,exist_ok=True)
    profiler.dump_stats(str(folder/"profile.pstats"))
    with (folder/"profile.txt").open("w") as f:pstats.Stats(profiler,stream=f).sort_stats("cumulative").print_stats(25)
    from backend.runtime import Session
    session=Session()
    times=[]
    for _ in range(20):
        t=time.perf_counter();json.dumps(session.snapshot());times.append(time.perf_counter()-t)
    tracemalloc.start();benchmark(cases);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    (folder/"performance.json").write_text(json.dumps(dict(snapshot_encode_mean_s=sum(times)/len(times),peak_traced_bytes=peak,case_count=len(cases)),indent=2))
def main():
    p=argparse.ArgumentParser();p.add_argument("--label",required=True);p.add_argument("--split",choices=["development","evaluation","both"],default="both");p.add_argument("--profile",action="store_true")
    args=p.parse_args();freeze()
    for split in (["development","evaluation"] if args.split=="both" else [args.split]):execute(args.label,split)
    if args.profile:profile(args.label)
if __name__=="__main__":main()
