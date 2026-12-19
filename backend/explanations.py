"""Explanations derived only from numerical state, scores and recorded decisions."""
from dataclasses import asdict
import numpy as np
from backend.simulation.engine import BURNING
def cell_explanation(session,row,col):
    if not 0<=row<64 or not 0<=col<64:raise ValueError("Cell outside grid")
    e=session.engine;cell=(row,col);w=e.weather
    angle=np.deg2rad(w.wind_from_degrees+180);wind=np.array([-np.cos(angle),np.sin(angle)])
    neighbours=[]
    for dr in (-1,0,1):
        for dc in (-1,0,1):
            src=(row-dr,col-dc)
            if (dr==dc==0) or not (0<=src[0]<64 and 0<=src[1]<64) or e.state[src]!=BURNING:continue
            distance=100*np.hypot(dr,dc);slope=float((e.elevation[cell]-e.elevation[src])/distance)
            alignment=float(np.dot(wind,[dr,dc])/np.hypot(dr,dc))
            neighbours.append(dict(source=list(src),distance_m=float(distance),slope=slope,wind_alignment=alignment,intensity=float(e.intensity[src])))
    return dict(revision=session.revision,timestep=e.timestep,cell=[row,col],kind="physics_informed_score",
        one_step_score=float(e.risk()[cell]),forecast_score=float(session.last_risk[cell]),
        remaining_fuel_fraction=float(e.fuel[cell]),moisture_fraction=float(e.moisture[cell]),
        vegetation_factor=float(e.vegetation[cell]),suppression=float(e.suppression[cell]),
        weather=asdict(w),burning_neighbours=neighbours,
        interpretation="Source intensity and wind/slope modifiers drive neighbour hazard; moisture, humidity and suppression reduce it. Scores are not trained probabilities.")
def decisions(session):
    return dict(revision=session.revision,timestep=session.engine.timestep,
        planner_config=asdict(session.planner_config),assignments=session.decisions,
        routes=[dict(agent_id=a.id,target=a.target,path=a.path,reason=getattr(a,"route_reason","No route executed"),
            resources=a.resources,consumed=a.consumed,failed=a.failed,status=a.status) for a in session.agents],
        adaptation_events=session.events[-20:],
        outcome=dict(active_cells=int((session.engine.state==BURNING).sum()),
            exhausted_units=sum(a.resources<=0 for a in session.agents),failed_units=sum(a.failed for a in session.agents),
            idle_units=sum(a.target is None for a in session.agents),contained=session.containment is not None,
            statement="These are measured operational diagnostics, not a causal claim that one factor caused containment or failure."))
