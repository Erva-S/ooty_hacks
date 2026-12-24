"""Run with python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000."""
import asyncio,os
from contextlib import suppress
from dataclasses import asdict
from fastapi import FastAPI,HTTPException,WebSocket,WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from backend.api.schemas import Start,Revision,Step,WeatherUpdate,Resources,Adaptation,Comparison,Snapshot
from backend.runtime import Session
from backend.explanations import cell_explanation,decisions
from backend.api.schemas import ScenarioLoad,StressRun
from backend.evaluation.stress import ScenarioSession,identity
from backend.evaluation import catalog as stress_catalog
from backend.simulation.engine import Weather
from backend.evaluation.benchmark import compare,SCENARIOS
from backend.models.predict import task_capabilities
from backend.api.v1 import router as v1_router
from backend.api.blackout import router as blackout_router
from backend.app.routers.platform import router as platform_router
from backend.app.database import init_db

app=FastAPI(title="Fireline",version="0.3")
app.include_router(v1_router)
app.include_router(blackout_router)
app.include_router(platform_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "FIRELINE_CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173,http://localhost:5180,http://127.0.0.1:5180",
    ).split(","),
    allow_origin_regex=os.getenv(
        "FIRELINE_CORS_REGEX",
        r"https://fireguard-fireline(?:-[a-z0-9-]+)?\.vercel\.app",
    ),
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["*"],
)
session=Session(official_weather=True,official_resources=True)
lock=asyncio.Lock()
clients=set()
stress_lock=asyncio.Lock()
def check(request):
    if request.expected_revision is not None and request.expected_revision!=session.revision:
        raise HTTPException(409,"Revision conflict")
def publish():
    snapshot=session.snapshot()
    for q in list(clients):
        if q.full():
            with suppress(asyncio.QueueEmpty):q.get_nowait()
        with suppress(asyncio.QueueFull):q.put_nowait(snapshot)
    return snapshot
@app.get("/health")
@app.get("/api/health")
def health():
    init_db()
    return {"status":"ok","data":session.engine.input_metadata["origin"],"trained_model_ready":True,"db_ready":True}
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
        if isinstance(session,ScenarioSession) and session.engine.timestep+request.steps>session.scenario.horizon_steps:
            raise HTTPException(409,"Requested steps exceed scenario horizon")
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
        session=ScenarioSession(session.scenario,session.strategy_code,terrain_source="official") if isinstance(session,ScenarioSession) else Session(**session.initial);session.revision=rev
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
        if agent.failed or agent.resources<=0:
            agent.status="unavailable";agent.target=None;agent.path=[]
        elif agent.status=="unavailable":
            agent.status="cooldown" if agent.cooldown>0 else "idle"
        for field in ("speed_m_s","capability","cooldown_steps"):
            value=getattr(request,field)
            if value is not None:setattr(agent,field,value)
        session.revision+=1
        return publish()
@app.post("/api/adaptation/config",response_model=Snapshot)
async def adaptation(request:Adaptation):
    async with lock:
        check(request);session.adaptation=request.enabled;session.engine.physics.horizon=request.horizon_steps;session.planner_config.horizon=request.horizon_steps;session.hysteresis=request.reassignment_threshold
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


def available_scenarios():
    try:return stress_catalog.catalog()
    except (OSError,ValueError) as exc:raise HTTPException(503,str(exc))

@app.get("/api/stress/scenarios")
async def stress_scenarios():
    return {"scenarios":[{"scenario_id":sid,**s.model_dump(exclude={"scenario_id"})} for sid,s in available_scenarios().items()]}

@app.get("/api/stress/scenarios/{scenario_id}")
async def stress_scenario(scenario_id:str):
    scenario=available_scenarios().get(scenario_id)
    if scenario is None:raise HTTPException(404,"Unknown scenario")
    return {"scenario_id":scenario_id,**scenario.model_dump(exclude={"scenario_id"})}

@app.post("/api/stress/scenarios/{scenario_id}/load",response_model=Snapshot)
async def load_stress(scenario_id:str,request:ScenarioLoad):
    global session
    scenario=available_scenarios().get(scenario_id)
    if scenario is None:raise HTTPException(404,"Unknown scenario")
    async with lock:
        check(request)
        if session.status=="running":raise HTTPException(409,"Pause or reset before loading a scenario")
        rev=session.revision+1
        session=ScenarioSession(scenario,request.strategy,terrain_source="official");session.revision=rev;session.status="running"
        return publish()

@app.post("/api/stress/benchmarks")
async def stress_benchmark(request:StressRun):
    catalog=available_scenarios()
    if len(set(request.scenario_ids))!=len(request.scenario_ids):raise HTTPException(422,"Duplicate scenario IDs")
    if any(sid not in catalog for sid in request.scenario_ids):raise HTTPException(404,"Unknown scenario")
    async with stress_lock:
        return await asyncio.to_thread(stress_catalog.execute,[catalog[sid] for sid in request.scenario_ids])

@app.get("/api/stress/benchmarks")
async def stress_results():
    root=stress_catalog.output_root()
    return {"local_benchmark_ids":sorted(p.parent.name for p in root.glob("*/results.json"))}

@app.get("/api/stress/benchmarks/{benchmark_id}")
async def stress_result(benchmark_id:str):
    try:return stress_catalog.read_result(benchmark_id)
    except FileNotFoundError:raise HTTPException(404,"Unknown local benchmark")

@app.get("/api/explanations/risk/{row}/{col}")
async def explain_risk(row:int,col:int):
    if not 0<=row<64 or not 0<=col<64:raise HTTPException(422,"Cell outside grid")
    async with lock:return cell_explanation(session,row,col)

@app.get("/api/explanations/decisions")
async def explain_decisions():
    async with lock:return decisions(session)

@app.get("/api/ml/status")
async def ml_status():
    async with lock:
        caps=task_capabilities()
        risk_meta=session.risk_metadata
        return dict(
            revision=session.revision,
            trained_model_ready=bool(risk_meta.get("prediction_source") in ("trained_ml","hybrid")),
            fallback_active=bool(risk_meta.get("fallback_active",True)),
            prediction_source=risk_meta.get("prediction_source","physics_fallback"),
            model_id=risk_meta.get("model_id"),
            model_version=risk_meta.get("model_version"),
            confidence_summary=risk_meta.get("confidence"),
            **caps,
        )
