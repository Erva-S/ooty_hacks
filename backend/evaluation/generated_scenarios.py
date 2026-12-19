"""Parse actual Invent exports, validate locally, and optionally run offline."""
import argparse,csv,hashlib,json,io
from pathlib import Path
from backend.evaluation.scenario_schema import SyntheticScenario,CATEGORIES
from backend.evaluation.stress import run_scenario,benchmark,fingerprint,identity

def load_scenarios(path:Path,*,allow_partial=False,completion_column=None):
    payload=path.read_bytes()
    if len(payload)>2_000_000:raise ValueError("Scenario input exceeds 2 MB")
    text=payload.decode("utf-8-sig")
    if path.suffix.lower()==".csv":raw=list(csv.DictReader(io.StringIO(text)))
    elif path.suffix.lower()==".jsonl":raw=[line for line in text.splitlines() if line.strip()]
    else:
        raw=json.loads(text)
        if isinstance(raw,dict):raw=[raw]
    if not isinstance(raw,list) or not 1<=len(raw)<=100:raise ValueError("Expected 1..100 scenario rows")
    accepted=[];errors=[];seen_ids=set();seen_configs=set();seen_names=set()
    for index,item in enumerate(raw):
        try:
            if isinstance(item,str):item=json.loads(item)
            if not isinstance(item,dict):raise ValueError("Expected object")
            column=completion_column or next((k for k in ("enhanced_completion","completion") if k in item),None)
            if column:
                if column not in item:raise ValueError(f"Missing completion column {column}")
                item=json.loads(item[column]) if isinstance(item[column],str) else item[column]
            if isinstance(item,dict) and item.get("origin")=="adaption_invent_synthetic":
                required={"scenario_id","category","measurement_units","environment","agent_settings","expected_invariants"}
                if required-item.keys():raise ValueError("Invent scenario missing explicit fields: "+str(sorted(required-item.keys())))
                if not item["scenario_id"]:raise ValueError("Invent scenario requires scenario_id")
                if set(item["measurement_units"])!={"distance","time","temperature","wind_speed","humidity","moisture","fuel"}:raise ValueError("Invent scenario must declare all measurement units")
            scenario=SyntheticScenario.model_validate(item)
            sid=identity(scenario);config=fingerprint(scenario,include_seed=False)
            if sid in seen_ids or config in seen_configs or scenario.name in seen_names:raise ValueError("Duplicate scenario ID, name or configuration")
            seen_ids.add(sid);seen_configs.add(config);seen_names.add(scenario.name);accepted.append(scenario)
        except (ValueError,TypeError,KeyError) as exc:errors.append(dict(row=index,error=str(exc)))
    report=dict(source_sha256=hashlib.sha256(payload).hexdigest(),rows=len(raw),valid=not errors,errors=errors,
        provenance="synthetic_scenario_validation",accepted_count=len(accepted),rejected_count=len(errors),
        categories={c:sum(s.category==c for s in accepted) for c in CATEGORIES},
        missing_categories=[c for c in CATEGORIES if not any(s.category==c for s in accepted)])
    return (accepted if allow_partial or not errors else []),report

def write_results(out,result):
    out.mkdir(parents=True,exist_ok=True)
    (out/"results.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    rows=result["runs"]
    fields=sorted(set().union(*(r.keys() for r in rows)))
    with (out/"results.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        writer.writerows({k:json.dumps(v) if isinstance(v,(dict,list)) else v for k,v in row.items()} for row in rows)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--run",action="store_true");p.add_argument("--allow-partial",action="store_true")
    p.add_argument("--completion-column")
    args=p.parse_args();out=args.output.resolve();source=args.input.resolve()
    if out==source.parent or out in source.parents or {"raw","fixtures"} & {x.casefold() for x in out.parts}:p.error("Keep output separate from input/raw/fixtures")
    out.mkdir(parents=True,exist_ok=True)
    try:scenarios,report=load_scenarios(source,allow_partial=args.allow_partial,completion_column=args.completion_column)
    except (OSError,ValueError) as exc:
        (out/"validation.json").write_text(json.dumps(dict(valid=False,error=str(exc),accepted_count=0)),encoding="utf-8")
        p.exit(2,str(exc)+"\n")
    (out/"validation.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    (out/"accepted.json").write_text(json.dumps([s.model_dump() for s in scenarios],indent=2),encoding="utf-8")
    (out/"rejected.json").write_text(json.dumps(report["errors"],indent=2),encoding="utf-8")
    (out/"scenario.schema.json").write_text(json.dumps(SyntheticScenario.model_json_schema(),indent=2),encoding="utf-8")
    if not scenarios:p.exit(1,"No executable scenarios; inspect validation report\n")
    if args.run:
        result=benchmark(scenarios);result["source_sha256"]=report["source_sha256"]
        write_results(out,result)
    print(json.dumps(dict(valid=report["valid"],accepted=len(scenarios),rejected=report["rejected_count"],executed=args.run)))
if __name__=="__main__":main()
