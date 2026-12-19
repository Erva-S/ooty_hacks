"""Locally authored synthetic scenarios; never presented as Adaption output."""
import json
from pathlib import Path
from backend.evaluation.scenario_schema import SyntheticScenario,CATEGORIES

def build():
    scenarios=[]
    for i,category in enumerate(CATEGORIES):
        weather=dict(temperature_c=35.,relative_humidity_pct=25.,wind_speed_m_s=7.,wind_from_degrees=270.)
        x=dict(scenario_id="local-"+category,name="Local "+category,category=category,origin="local_authored_synthetic",
            seed=100+i,ignitions=[dict(row=32,col=32)],horizon_steps=12,units=3,budget_per_unit=5.,weather=weather,
            environment=dict(fuel_fraction=.8,moisture_fraction=.15,vegetation_factor=1.,spread_rate_m_s=.1))
        if category=="wind_reversal":x["weather_events"]=[dict(timestep=2,weather={**weather,"wind_from_degrees":90.})]
        if category=="extreme_wind":weather["wind_speed_m_s"]=30.
        if category=="humidity_drop":
            weather["relative_humidity_pct"]=80.
            x["weather_events"]=[dict(timestep=2,weather={**weather,"relative_humidity_pct":5.})]
        if category=="dense_vegetation":x["environment"]["vegetation_factor"]=4.
        if category=="dry_fuel":x["environment"]["moisture_fraction"]=.01
        if category=="multiple_ignitions":x["ignitions"]=[dict(row=25,col=25),dict(row=35,col=35),dict(row=40,col=40)]
        if category=="limited_resources":x.update(units=1,budget_per_unit=1.)
        if category=="unit_failure":x["failures"]=[dict(timestep=1,agent_id=0),dict(timestep=2,agent_id=1)]
        if category=="resource_depletion":x["budget_per_unit"]=.2
        if category=="inaccessible_terrain":x["environment"]["blocked_cells"]=[dict(row=31,col=c) for c in range(64)]
        if category=="rapid_expansion":x["environment"].update(spread_rate_m_s=.5,moisture_fraction=.01)
        if category=="combined":
            x.update(units=2,budget_per_unit=1.,failures=[dict(timestep=2,agent_id=0)])
            x["ignitions"]=[dict(row=32,col=32),dict(row=40,col=40)]
            x["weather_events"]=[dict(timestep=2,weather={**weather,"wind_speed_m_s":25.,"relative_humidity_pct":5.,"wind_from_degrees":90.})]
        scenarios.append(SyntheticScenario.model_validate(x).model_dump())
    return scenarios
if __name__=="__main__":
    Path(__file__).with_name("stress_catalog.json").write_text(json.dumps(build(),indent=2),encoding="utf-8")
