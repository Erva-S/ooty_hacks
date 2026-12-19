"""Run with python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000."""
import asyncio,os
from contextlib import suppress
from dataclasses import asdict
from fastapi import FastAPI,HTTPException,WebSocket,WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from backend.api.schemas import Start,Revision,Step,WeatherUpdate,Resources,Adaptation,Comparison,Snapshot
from backend.runtime import Session
from backend.simulation.engine import Weather
from backend.evaluation.benchmark import compare,SCENARIOS

app=FastAPI(title="Fireline",version="0.2")
app.add_middleware(CORSMiddleware,allow_origins=os.getenv("FIRELINE_CORS_ORIGINS","http://localhost:3000,http://localhost:5173").split(","),allow_methods=["GET","POST"],allow_headers=["*"])
session=Session()
lock=asyncio.Lock()
clients=set()
def check(request):
    if request.expected_revision is not None and request.expected_revision!=session.revision:
        raise HTTPException(409,"Revision conflict")
def publish():
    snapshot=session.snapshot()
    for q in clients:
        if q.full():q.get_nowait()
        q.put_nowait(snapshot)
    return snapshot
@app.get("/health")
def health():return {"status":"ok","data":session.engine.input_metadata["origin"],"trained_model_ready":False}
@app.get("/api/config")
def config():return dict(rows=64,cols=64,cell_size_m=100,step_seconds=600,strategies=["none","nearest","optimized"],provenance=session.engine.input_metadata)
@app.get("/api/grid")
async def grid():
    async with lock:return dict(revision=session.revision,timestep=session.engine.timestep,**session.snapshot()["grid"])
@app.get("/api/risk")
async def risk():
    async with lock:return dict(revision=session.revision,timestep=session.engine.timestep,**session.snapshot()["risk"])
@app.get("/api/agents")
async def agents():
    async with lock:return dict(revision=session.revision,agents=[asdict(a) for a in session.agents])
@app.get("/api/metrics")
async def metrics():
    async with lock:return dict(revision=session.revision,**session.metrics())
@app.get("/api/adaptation/events")
async def events(after_id:int=-1,limit:int=100):
    if not 1<=limit<=1000:raise HTTPException(422,"limit must be 1..1000")
    async with lock:
        items=[e for e in session.events if e["event_id"]>after_id][:limit]
        return dict(events=items,next_cursor=items[-1]["event_id"] if items else after_id)
@app.post("/api/simulation/start",response_model=Snapshot)
async def start(request:Start):
    global session
    async with lock:
        if session.status=="running":raise HTTPException(409,"Pause/reset current session before start")
        rev=session.revision+1
        session=Session(request.seed,request.strategy,request.adaptation_enabled,request.units,request.budget,[(c.row,c.col) for c in request.ignitions],physics=request.physics.model_dump())
        session.revision=rev;session.status="running"
        return publish()
@app.post("/api/simulation/step",response_model=Snapshot)
async def step(request:Step):
    async with lock:
        check(request)
        if session.status!="running":raise HTTPException(409,"Simulation must be running")
        for _ in range(request.steps):session.step()
        return publish()
@app.post("/api/simulation/pause",response_model=Snapshot)
async def pause(request:Revision):
    async with lock:
        check(request)
        if session.status!="running":raise HTTPException(409,"Not running")
        session.status="paused";session.revision+=1
        return publish()
@app.post("/api/simulation/resume",response_model=Snapshot)
async def resume(request:Revision):
    async with lock:
        check(request)
        if session.status!="paused":raise HTTPException(409,"Not paused")
        session.status="running";session.revision+=1
        return publish()
@app.post("/api/simulation/reset",response_model=Snapshot)
async def reset(request:Revision):
    global session
    async with lock:
        check(request);rev=session.revision+1
        session=Session(**session.initial);session.revision=rev
        return publish()
@app.post("/api/weather",response_model=Snapshot)
async def weather(request:WeatherUpdate):
    async with lock:
        check(request)
        session.engine.weather=Weather(**request.model_dump(exclude={"expected_revision"}))
        session.last_risk=session.predict_risk();session.revision+=1
        return publish()
@app.post("/api/resources",response_model=Snapshot)
async def resources(request:Resources):
    async with lock:
        check(request)
        if request.agent_id>=len(session.agents):raise HTTPException(404,"Unknown agent")
        agent=session.agents[request.agent_id]
        if request.resources is not None:
            if request.resources>agent.capacity:raise HTTPException(422,"Resources exceed capacity")
            agent.resources=request.resources
        if request.failed is not None:agent.failed=request.failed
        for field in ("speed_m_s","capability","cooldown_steps"):
            value=getattr(request,field)
            if value is not None:setattr(agent,field,value)
        session.revision+=1
        return publish()
@app.post("/api/adaptation/config",response_model=Snapshot)
async def adaptation(request:Adaptation):
    async with lock:
        check(request);session.adaptation=request.enabled;session.engine.physics.horizon=request.horizon_steps;session.hysteresis=request.reassignment_threshold
        session.last_risk=session.predict_risk();session.revision+=1
        return publish()
@app.post("/api/compare")
async def comparison(request:Comparison):
    if any(s not in SCENARIOS for s in request.scenarios) or any(s<0 for s in request.seeds):raise HTTPException(422,"Invalid scenario or seed")
    return await asyncio.to_thread(compare,request.seeds,request.scenarios,request.horizon_steps)
@app.websocket("/ws/simulation")
async def websocket(ws:WebSocket):
    await ws.accept()
    q=asyncio.Queue(maxsize=1)
    async with lock:clients.add(q);q.put_nowait(session.snapshot())
    async def send():
        while True:await ws.send_json({"type":"snapshot",**await q.get()})
    async def receive():
        while True:await ws.receive_text()
    tasks=[asyncio.create_task(send()),asyncio.create_task(receive())]
    try:await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:pass
    finally:
        clients.discard(q)
        for t in tasks:t.cancel()
        with suppress(asyncio.CancelledError):
            await asyncio.gather(*tasks,return_exceptions=True)
