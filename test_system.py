import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from fastapi.testclient import TestClient
from app import create_app
from model import Predictor
from engine import Engine
from sim import default_machines,wear_rate
from planning import scenario

@pytest.fixture(scope='session')
def predictor(): return Predictor()
@pytest.fixture
def client(tmp_path,predictor):
    with TestClient(create_app(str(tmp_path/'test.db'),False,predictor)) as c: yield c

def get_asset(c,mid): return next(m for m in c.get('/api/state').json()['machines'] if m['id']==mid)

def test_state_and_model(client):
    s=client.get('/api/state').json(); assert len(s['machines'])==4 and s['tick']==12 and s['synthetic']
    assert all(m['model_ready'] and 0<=m['health']<=100 for m in s['machines'])
    metrics=client.get('/api/model').json(); assert metrics['test_runs']==30 and metrics['train_runs']==110 and metrics['mae']>0
    assert client.get('/').status_code==200 and client.get('/static/app.js').status_code==200

def test_pause_step_and_exports(client):
    assert client.post('/api/simulation',json={'running':False}).status_code==200
    assert client.post('/api/simulation/step').status_code==200
    assert client.get('/api/state').json()['tick']==13
    assert client.get('/api/report.csv').text.count('\n')==5
    assert 'temperature' in client.get('/api/telemetry/cnc/csv').text
    assert 'simulation' in client.get('/api/events.csv').text

def test_whatif_readonly_and_apply(client):
    old=get_asset(client,'cnc'); proposal={'load':40,'speed':80,'cooling':100,'horizon':168}
    r=client.post('/api/whatif/cnc',json=proposal); assert r.status_code==200
    assert r.json()['scenario']['life']>r.json()['current']['life']
    assert get_asset(client,'cnc')['settings']==old['settings']
    settings={k:v for k,v in proposal.items() if k!='horizon'}
    assert client.post('/api/settings/cnc',json=settings).status_code==200
    m=get_asset(client,'cnc'); assert m['settings']==settings and not m['model_ready'] and m['hours']==old['hours']
    assert client.post('/api/settings/cnc',json={**settings,'load':110}).status_code==422
    assert client.post('/api/settings/nope',json=settings).status_code==404

def test_fault_alert_ack_and_expiry(client):
    assert client.post('/api/fault/conveyor',json={'kind':'imbalance','duration':2}).status_code==200
    client.post('/api/simulation/step'); m=get_asset(client,'conveyor'); assert 'vibration' in m['diagnostics']['signals']
    active=[a for a in client.get('/api/alerts').json() if a['asset']=='conveyor' and a['kind']=='anomaly' and a['closed'] is None]; assert len(active)==1
    aid=active[0]['id']; assert client.post(f'/api/alerts/{aid}/ack').status_code==200
    assert client.post(f'/api/alerts/{aid}/ack').status_code==200
    client.post('/api/simulation/step'); client.post('/api/simulation/step'); assert get_asset(client,'conveyor')['fault']=='none'
    assert next(a for a in client.get('/api/alerts').json() if a['id']==aid)['closed'] is not None

def test_maintenance_state_machine(client):
    d={'asset':'pump','title':'Inspect bearing','priority':'Urgent','notes':'Demo'}
    r=client.post('/api/orders',json=d); assert r.status_code==201; oid=r.json()['id']; old=get_asset(client,'pump')
    assert client.post('/api/orders',json=d).status_code==409
    assert client.post(f'/api/orders/{oid}/transition',json={'status':'Completed'}).status_code==409
    assert client.post(f'/api/orders/{oid}/transition',json={'status':'In progress'}).status_code==200
    assert client.post(f'/api/orders/{oid}/transition',json={'status':'Completed'}).status_code==200
    new=get_asset(client,'pump'); assert new['health']>90 and new['services']==old['services']+1 and new['hours']==old['hours']
    assert client.post(f'/api/orders/{oid}/transition',json={'status':'Completed'}).status_code==409

def test_persistence(tmp_path,predictor):
    p=str(tmp_path/'persist.db'); e=Engine(p,predictor); e.controls(False,.5); e.settings('press',{'load':50,'speed':70,'cooling':80}); e.work_order('press','Test order','High',''); e.step(True); s=e.state(); e.close()
    e=Engine(p,predictor); assert e.state()==s; assert e.list_rows('orders')[0]['title']=='Test order'; assert e.state()['machines'][1]['model_ready']==False; e.close()

def test_optimizer(client):
    r=client.post('/api/optimize/cnc',json={'horizon':168,'max_risk':10}); assert r.status_code==200
    candidates=r.json()['candidates']; assert candidates and all(c['failure_risk']<=10 for c in candidates)
    assert [c['output'] for c in candidates]==sorted([c['output'] for c in candidates],reverse=True)

def test_failure_and_repair(client):
    e=client.app.state.engine; e.machines['pump'].wear=.9999; client.post('/api/simulation/step'); m=get_asset(client,'pump'); assert m['status']=='Failed' and m['rul']==0 and m['latest']['load']==0 and m['settings']['load']>0
    assert client.post('/api/fault/pump',json={'kind':'overheat','duration':10}).status_code==409

def test_repeatable_scenario():
    settings={'load':70,'speed':100,'cooling':70}; assert scenario(.2,settings)==scenario(.2,settings)
    assert scenario(1,settings)['output']==0 and scenario(1,settings)['failure_risk']==100
