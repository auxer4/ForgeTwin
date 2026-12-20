"""FastAPI application. Use one worker for the local simulator."""
import asyncio, csv, io, os
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Request, Query
from fastapi.responses import FileResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from engine import Engine
from planning import scenario, optimize

ROOT=Path(__file__).resolve().parent
class Payload(BaseModel): model_config=ConfigDict(extra='forbid')
class Settings(Payload):
    load:float=Field(ge=30,le=100); speed:float=Field(ge=50,le=130); cooling:float=Field(ge=30,le=100)
class WhatIf(Settings): horizon:int=Field(default=168,ge=24,le=720)
class Optimize(Payload): horizon:int=Field(default=168,ge=24,le=720); max_risk:float=Field(default=10,ge=0,le=100)
class Fault(Payload): kind:Literal['none','overheat','imbalance','overcurrent']; duration:int=Field(default=24,ge=1,le=168)
class Order(Payload):
    asset:str; title:str=Field(min_length=3,max_length=120); priority:Literal['Routine','High','Urgent']='High'; notes:str=Field(default='',max_length=1000)
class Transition(Payload): status:Literal['In progress','Completed']
class Controls(Payload): running:bool|None=None; interval:float|None=Field(default=None,ge=.25,le=5)

def create_app(db_path=None, background=True, predictor=None):
    @asynccontextmanager
    async def lifespan(app):
        e=await asyncio.to_thread(Engine,db_path or os.getenv('FORGETWIN_DB',str(ROOT/'data'/'forgetwin.sqlite3')),predictor); app.state.engine=e
        mqtt=None
        if os.getenv('MQTT_HOST'):
            try:
                import paho.mqtt.client as mqttlib
                mqtt=mqttlib.Client(mqttlib.CallbackAPIVersion.VERSION2)
                mqtt.connect(os.environ['MQTT_HOST'],int(os.getenv('MQTT_PORT','1883')),keepalive=15); mqtt.loop_start(); e.publisher=mqtt; e.transport='Local + MQTT publishing configured'
            except Exception: e.transport='Local simulator · MQTT unavailable'; mqtt=None
        async def loop():
            while True:
                await asyncio.sleep(e.interval)
                # synchronous step is short and serialized; avoids shutdown races with background threads
                e.step()
        task=asyncio.create_task(loop()) if background else None
        try: yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError): await task
            if mqtt: mqtt.disconnect(); mqtt.loop_stop()
            e.close()
    app=FastAPI(title='ForgeTwin API',version='2.0.0',description='Synthetic manufacturing digital twin; not a production control system.',lifespan=lifespan)
    app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
    def engine(r): return r.app.state.engine
    def check(e,mid):
        if mid not in e.machines: raise HTTPException(404,'Unknown asset')
    @app.exception_handler(ValueError)
    async def invalid(req,exc): return JSONResponse(status_code=409,content={'detail':str(exc)})
    @app.exception_handler(KeyError)
    async def missing(req,exc): return JSONResponse(status_code=404,content={'detail':str(exc)})
    @app.get('/',include_in_schema=False)
    def home(): return FileResponse(ROOT/'static'/'index.html')
    @app.get('/api/health')
    def health(r:Request): return {'status':'ok','synthetic':True,'version':'2.0.0'}
    @app.get('/api/state')
    def state(r:Request): return engine(r).state()
    @app.get('/api/model')
    def model(r:Request): return engine(r).predictor.metrics
    @app.get('/api/alerts')
    def alerts(r:Request): return engine(r).list_rows('alerts')
    @app.post('/api/alerts/{aid}/ack')
    def ack(aid:int,r:Request): engine(r).ack(aid); return {'ok':True}
    @app.get('/api/orders')
    def orders(r:Request): return engine(r).list_rows('orders')
    @app.post('/api/orders',status_code=201)
    def order(s:Order,r:Request):
        e=engine(r); check(e,s.asset); return {'id':e.work_order(s.asset,s.title,s.priority,s.notes)}
    @app.post('/api/orders/{oid}/transition')
    def transition(oid:int,s:Transition,r:Request): engine(r).transition(oid,s.status); return {'ok':True}
    @app.get('/api/events')
    def events(r:Request): return engine(r).list_rows('events')
    @app.post('/api/simulation')
    def control(s:Controls,r:Request): engine(r).controls(s.running,s.interval); return {'ok':True}
    @app.post('/api/simulation/step')
    def step(r:Request): engine(r).step(force=True); return {'ok':True}
    @app.post('/api/settings/{mid}')
    def settings(mid:str,s:Settings,r:Request):
        e=engine(r); check(e,mid); e.settings(mid,s.model_dump()); return {'ok':True}
    @app.post('/api/fault/{mid}')
    def fault(mid:str,s:Fault,r:Request):
        e=engine(r); check(e,mid); e.fault(mid,s.kind,s.duration); return {'ok':True}
    @app.post('/api/whatif/{mid}')
    def whatif(mid:str,s:WhatIf,r:Request):
        e=engine(r); check(e,mid); wear,settings,tick=e.snapshot(mid); return {'as_of_tick':tick,'estimated_wear':wear,'current':scenario(wear,settings,s.horizon),'scenario':scenario(wear,s.model_dump(exclude={'horizon'}),s.horizon)}
    @app.post('/api/optimize/{mid}')
    def optimization(mid:str,s:Optimize,r:Request):
        e=engine(r); check(e,mid); wear,settings,tick=e.snapshot(mid); return {'as_of_tick':tick,'candidates':optimize(wear,settings,s.horizon,s.max_risk)}
    @app.get('/api/telemetry/{mid}')
    def telemetry(mid:str,r:Request,limit:int=Query(1000,ge=1,le=10000)):
        e=engine(r); check(e,mid); return e.telemetry(mid,limit)
    def csv_response(rows,fields,filename):
        buf=io.StringIO(); w=csv.DictWriter(buf,fields,extrasaction='ignore'); w.writeheader(); w.writerows(rows); return Response(buf.getvalue(),media_type='text/csv',headers={'Content-Disposition':f'attachment; filename={filename}'})
    @app.get('/api/report.csv')
    def report(r:Request): return csv_response(engine(r).state()['machines'],['id','name','status','health','rul','risk','hours','downtime','availability','services','output'],'fleet_report.csv')
    @app.get('/api/telemetry/{mid}/csv')
    def telemetry_csv(mid:str,r:Request,limit:int=Query(10000,ge=1,le=10000)):
        e=engine(r); check(e,mid); return csv_response(e.telemetry(mid,limit),['id','tick','temperature','vibration','current','load','speed','cooling','failed'],f'{mid}_telemetry.csv')
    @app.get('/api/events.csv')
    def events_csv(r:Request): return csv_response(engine(r).list_rows('events',10000),['id','tick','at','asset','action','detail'],'event_log.csv')
    return app
app=create_app()
