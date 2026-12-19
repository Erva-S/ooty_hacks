"""Arrival-aware constrained assignment; exact DP over <=8 units and <=24 targets."""
from dataclasses import dataclass,asdict
import heapq,json
from pathlib import Path
import numpy as np
from backend.simulation.engine import BURNING

@dataclass
class PlannerConfig:
    risk_weight:float=.25
    distance_power:float=2.
    proactive_weight:float=.1
    horizon:int=2
    def __post_init__(self):
        if not all(np.isfinite(v) for v in (self.risk_weight,self.distance_power,self.proactive_weight)) or min(self.risk_weight,self.distance_power,self.proactive_weight)<0 or not 1<=self.horizon<=10:
            raise ValueError("Invalid planner configuration")

def routes_to_targets(engine,start,targets):
    goals=set()
    approaches={}
    for t in targets:
        cells=[]
        for dr,dc in ((1,0),(-1,0),(0,1),(0,-1)):
            q=(t[0]+dr,t[1]+dc)
            if 0<=q[0]<64 and 0<=q[1]<64 and engine.traversable[q] and engine.state[q]!=BURNING:cells.append(q);goals.add(q)
        approaches[t]=cells
    queue=[(0.,start)];distance={start:0.};previous={};remaining=set(goals)
    while queue and remaining:
        d,p=heapq.heappop(queue)
        if d!=distance[p]:continue
        remaining.discard(p)
        for dr,dc in ((1,0),(-1,0),(0,1),(0,-1)):
            q=(p[0]+dr,p[1]+dc)
            if not (0<=q[0]<64 and 0<=q[1]<64) or not engine.traversable[q] or engine.state[q]==BURNING:continue
            nd=d+100+abs(engine.elevation[q]-engine.elevation[p])
            if nd<distance.get(q,float("inf")):
                distance[q]=nd;previous[q]=p;heapq.heappush(queue,(nd,q))
    output={}
    for t,cells in approaches.items():
        reachable=[q for q in cells if q in distance and q not in remaining]
        if not reachable:continue
        q=min(reachable,key=lambda p:distance[p]);cost=distance[q];path=[]
        while q!=start:path.append(q);q=previous[q]
        output[t]=(float(cost),path[::-1])
    return output

def assign(scores):
    """Maximum utility matching, allowing idle; no external optimizer dependency."""
    if scores.size==0:return {}
    agents,targets=scores.shape
    dp={0:(0.,{})}
    for target in range(targets):
        nxt=dict(dp)
        for mask,(value,mapping) in dp.items():
            for a in range(agents):
                score=scores[a,target]
                if mask&(1<<a) or not np.isfinite(score) or score<=0:continue
                nm=mask|(1<<a);candidate=value+score
                if candidate>nxt.get(nm,(-float("inf"),{}))[0]:nxt[nm]=(candidate,{**mapping,a:target})
        dp=nxt
    return max(dp.values(),key=lambda x:x[0])[1]

def allocate(session,risk):
    e=session.engine;cfg=session.planner_config
    old={a.id:a.target for a in session.agents}
    active=[a for a in session.agents if not a.failed and a.resources>0 and a.cooldown==0]
    burning=[tuple(map(int,p)) for p in np.argwhere(e.state==BURNING)]
    def nearest(t):return min((abs(a.position[0]-t[0])+abs(a.position[1]-t[1]) for a in active),default=999)
    targets=sorted(burning,key=lambda t:(nearest(t),-float(e.intensity[t]),t))[:24]
    spare=24-len(targets)
    if spare and cfg.proactive_weight>0:
        future=[tuple(map(int,p)) for p in np.argwhere((risk>.4)&(e.state!=BURNING)&(e.fuel>0)&(e.suppression<.5))]
        targets+=sorted(future,key=lambda t:(nearest(t),-float(risk[t]),t))[:min(spare,8)]
    routes=[routes_to_targets(e,a.position,targets) for a in active]
    scores=np.full((len(active),len(targets)),-np.inf);details={}
    for i,a in enumerate(active):
        reachable_fire=any(t in routes[i] and e.state[t]==BURNING and routes[i][t][0]<=600*a.speed_m_s for t in targets)
        for j,t in enumerate(targets):
            if t not in routes[i]:continue
            cost,path=routes[i][t];is_fire=e.state[t]==BURNING
            if not is_fire and (reachable_fire or cost>600*a.speed_m_s):continue
            r,c=t;threat=float(risk[max(0,r-1):r+2,max(0,c-1):c+2].sum())
            benefit=(1+cfg.risk_weight*threat) if is_fire else cfg.proactive_weight*float(risk[t])
            resource_factor=min(1.,a.capability*a.resources/.9)
            score=benefit*resource_factor/(1+cost/100)**cfg.distance_power
            if t==a.target:score*=1+session.hysteresis
            scores[i,j]=score
            details[i,j]=dict(target=list(t),burning=bool(is_fire),forecast_score=float(risk[t]),neighbour_threat=threat,
                terrain_travel_cost_m=cost,arrival_steps=cost/(600*a.speed_m_s),resource_factor=resource_factor,
                benefit_proxy=benefit,utility=float(score),incumbent_bonus=session.hysteresis if t==a.target else 0.)
    selected=assign(scores)
    decisions=[]
    for a in session.agents:
        a.target=None;a.path=[];a._prepared_route=None
        if a.failed or a.resources<=0:a.status="unavailable"
        elif a.cooldown>0:a.status="cooldown"
        else:a.status="idle"
    for i,a in enumerate(active):
        if i in selected:
            j=selected[i];target=targets[j];a.target=target;a.status="assigned"
            a._prepared_route=(e.timestep,target,routes[i][target])
            decisions.append(dict(agent_id=a.id,previous_target=old[a.id],reason="Maximum feasible arrival-discounted assignment",**details[i,j]))
        else:decisions.append(dict(agent_id=a.id,previous_target=old[a.id],target=None,reason="No positive feasible assignment"))
    for a in session.agents:
        if old[a.id] is not None and old[a.id]!=a.target:session.reassignments+=1
    session.decisions=decisions
    return old,{a.id:a.target for a in session.agents}

def default_config():
    return PlannerConfig(**json.loads(Path(__file__).with_name("planner_config.json").read_text()))
