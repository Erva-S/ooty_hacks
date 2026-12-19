"""Validate JSON/JSONL Invent exports locally; optionally execute paired simulations."""
import argparse,csv,hashlib,json
from pathlib import Path
from pydantic import ValidationError
from backend.evaluation.scenario_schema import SyntheticScenario
from backend.simulation.engine import Weather
from backend.runtime import Session

def load_scenarios(path:Path):
    payload=path.read_bytes()
    if len(payload)>2_000_000:raise ValueError("Scenario input exceeds 2 MB limit")
    text=payload.decode("utf-8-sig")
    raw=[json.loads(line) for line in text.splitlines() if line.strip()] if path.suffix==".jsonl" else json.loads(text)
    if isinstance(raw,dict):raw=[raw]
    if not isinstance(raw,list) or not 1<=len(raw)<=100:raise ValueError("Expected 1..100 scenario rows")
    accepted=[];errors=[]
    for index,item in enumerate(raw):
        try:
            # Adaption may export prompt/completion rows: parse JSON, never execute text.
            if isinstance(item,dict) and "completion" in item:item=json.loads(item["completion"]) if isinstance(item["completion"],str) else item["completion"]
            accepted.append(SyntheticScenario.model_validate(item))
        except (ValueError,TypeError) as exc:errors.append(dict(row=index,error=str(exc)))
    if len({x.name for x in accepted})!=len(accepted):errors.append(dict(row=None,error="Duplicate scenario names"))
    report=dict(source_sha256=hashlib.sha256(payload).hexdigest(),rows=len(raw),valid=not errors,errors=errors,
                provenance="synthetic_scenario_validation",accepted_count=len(accepted))
    # All-or-nothing: no partial execution when a batch contains invalid rows.
    return ([] if errors else accepted),report

def run_scenario(scenario:SyntheticScenario):
    results=[]
    for strategy in "ABCD":
        s=Session(seed=scenario.seed,strategy={"A":"none","B":"nearest","C":"optimized","D":"optimized"}[strategy],
            adaptation=strategy=="D",units=scenario.units,budget=scenario.budget_per_unit,
            ignitions=[(p.row,p.col) for p in scenario.ignitions])
        s.engine.weather=Weather(**scenario.weather.model_dump())
        for t in range(scenario.horizon_steps):
            for event in scenario.weather_events:
                if event.timestep==t:s.engine.weather=Weather(**event.weather.model_dump())
            for event in scenario.failures:
                if event.timestep==t:s.agents[event.agent_id].failed=True
            s.step()
        results.append(dict(scenario=scenario.name,strategy=strategy,seed=scenario.seed,
            scenario_origin=scenario.origin,**s.metrics()))
    return results

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--run",action="store_true")
    args=p.parse_args()
    out=args.output.resolve();source=args.input.resolve()
    if out==source.parent or out in source.parents or {"raw","fixtures"} & {x.casefold() for x in out.parts}:
        p.error("Output must be separate from source, raw and fixture directories")
    try:scenarios,report=load_scenarios(source)
    except (OSError,ValueError) as exc:p.exit(2,str(exc)+"\n")
    out.mkdir(parents=True,exist_ok=True)
    (out/"validation.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    (out/"scenario.schema.json").write_text(json.dumps(SyntheticScenario.model_json_schema(),indent=2),encoding="utf-8")
    if not report["valid"]:p.exit(1,"Validation failed; no simulations executed\n")
    if args.run:
        rows=[row for scenario in scenarios for row in run_scenario(scenario)]
        result=dict(provenance="synthetic_development_not_real_world_validation",source_sha256=report["source_sha256"],
            scenarios=[x.model_dump() for x in scenarios],runs=rows)
        (out/"results.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
        with (out/"results.csv").open("w",newline="",encoding="utf-8") as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps(dict(valid=True,scenarios=len(scenarios),executed=args.run)))
if __name__=="__main__":main()
