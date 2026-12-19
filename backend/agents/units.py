"""Finite consumables and terrain-aware safe A* movement."""
from dataclasses import dataclass, field
import heapq
import numpy as np
from backend.simulation.engine import BURNING,N

def pathfind(engine,start,goal):
    if engine.state[goal]==BURNING or not engine.traversable[goal]: return None
    queue=[(0,start)]
    cost={start:0.}; previous={}
    while queue:
        _,cell=heapq.heappop(queue)
        if cell==goal:
            path=[]
            while cell!=start:
                path.append(cell); cell=previous[cell]
            return path[::-1]
        for dr,dc in ((1,0),(-1,0),(0,1),(0,-1)):
            nxt=(cell[0]+dr,cell[1]+dc)
            if not (0<=nxt[0]<N and 0<=nxt[1]<N) or engine.state[nxt]==BURNING or not engine.traversable[nxt]: continue
            edge=100*(1+abs(engine.elevation[nxt]-engine.elevation[cell])/100)
            candidate=cost[cell]+edge
            if candidate<cost.get(nxt,float("inf")):
                cost[nxt]=candidate; previous[nxt]=cell
                heuristic=100*(abs(goal[0]-nxt[0])+abs(goal[1]-nxt[1]))
                heapq.heappush(queue,(candidate+heuristic,nxt))
    return None

@dataclass
class Agent:
    id: int
    position: tuple
    speed_m_s: float=1.
    capacity: float=10.
    resources: float=10.
    capability: float=.9
    cooldown_steps: int=1
    cooldown: int=0
    target: tuple|None=None
    path: list=field(default_factory=list)
    status: str="idle"
    travel_m: float=0.
    consumed: float=0.
    failed: bool=False

    def approach(self,engine,target):
        options=[]
        for dr,dc in ((1,0),(-1,0),(0,1),(0,-1)):
            p=(target[0]+dr,target[1]+dc)
            if 0<=p[0]<N and 0<=p[1]<N:
                route=pathfind(engine,self.position,p)
                if route is not None:
                    cells=[self.position]+route
                    cost=sum(100+abs(engine.elevation[b]-engine.elevation[a]) for a,b in zip(cells,cells[1:]))
                    options.append((cost,route))
        return min(options,key=lambda x:x[0]) if options else None

    def execute(self,engine):
        if self.failed:
            self.status="unavailable"; self.target=None; self.path=[]; return
        if self.resources<=0:
            self.status="unavailable"; self.target=None; self.path=[]; return
        if self.cooldown:
            self.cooldown-=1; self.status="cooldown"; return
        if self.target is None:
            self.status="idle"; return
        if engine.state[self.target]!=BURNING and engine.risk()[self.target]<=.01:
            self.status="idle"; self.target=None; self.path=[]; return
        prepared=getattr(self,"_prepared_route",None)
        if prepared and prepared[0]==engine.timestep and prepared[1]==self.target and all(engine.state[p]!=BURNING and engine.traversable[p] for p in prepared[2][1]):
            route=prepared[2];self.route_reason="Reuse current-step shortest-path tree"
        else:
            route=self.approach(engine,self.target);self.route_reason="Target changed, route stale, unsafe, or not precomputed"
        self._prepared_route=None
        if route is None:
            self.status="idle"; self.target=None; self.path=[]; return
        self.path=route[1]
        budget=self.speed_m_s*600
        self.status="moving"
        while self.path:
            nxt=self.path[0]
            expense=100+abs(engine.elevation[nxt]-engine.elevation[self.position])
            if expense>budget: break
            self.position=nxt; self.path.pop(0)
            budget-=expense; self.travel_m+=100
        if not self.path:
            self.status="suppressing"
            spent=min(1.,self.resources)
            engine.suppress(self.target,self.capability*spent)
            self.resources-=spent; self.consumed+=spent
            self.cooldown=self.cooldown_steps
