"""Persistent orchestration: simulator, telemetry twin, diagnostics, events and work orders."""
import json, sqlite3, threading, datetime, os
from collections import deque
from pathlib import Path
from sim import Machine, default_machines, FAULTS
from model import Predictor, wear_estimate, diagnostics, WINDOW
from planning import scenario, optimize

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

class Engine:
    def __init__(self, path, predictor=None):
        self.lock=threading.RLock(); self.predictor=predictor or Predictor()
        if path!=':memory:': Path(path).parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(path,check_same_thread=False); self.db.row_factory=sqlite3.Row
        self.db.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS telemetry(id TEXT,tick INTEGER,payload TEXT NOT NULL,PRIMARY KEY(id,tick));
        CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY,asset TEXT,kind TEXT,severity TEXT,message TEXT,opened INTEGER,closed INTEGER,acknowledged INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,asset TEXT,title TEXT,priority TEXT,status TEXT,created INTEGER,updated INTEGER,notes TEXT);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,tick INTEGER,at TEXT,asset TEXT,action TEXT,detail TEXT);
        ''')
        self.history={}; self.cache={}; self.publisher=None; self.transport='Local simulator'; self.running=True
        saved=self.db.execute('SELECT * FROM assets').fetchall()
        self.machines={r['id']:Machine(**json.loads(r['payload'])) for r in saved} if saved else default_machines()
        meta=dict(self.db.execute('SELECT key,value FROM meta').fetchall())
        self.tick=int(meta.get('tick',0)); self.running=meta.get('running','1')=='1'; self.interval=float(meta.get('interval','1'))
        for mid in self.machines:
            rows=self.db.execute('SELECT payload FROM telemetry WHERE id=? AND tick>=? ORDER BY tick DESC LIMIT 240',(mid,int(meta.get('window_'+mid,0)))).fetchall()
            self.history[mid]=deque((json.loads(r[0]) for r in reversed(rows)),maxlen=240)
        if not saved:
            with self.db:
                for m in self.machines.values(): self._reading(m,m.reading(0,False))
                self._save(); self.event(None,'initialize','Initialized four simulated equipment assets')
            for _ in range(12): self.step(force=True)
        else:
            with self.db: self._refresh()
    def _meta(self,key,value): self.db.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',(key,str(value)))
    def _save(self):
        self._meta('tick',self.tick); self._meta('running',int(self.running)); self._meta('interval',self.interval)
        self.db.executemany('INSERT OR REPLACE INTO assets VALUES (?,?)',[(m.id,json.dumps(m.dump())) for m in self.machines.values()])
    def _reading(self,m,r):
        self.history[m.id].append(r); self.db.execute('INSERT OR REPLACE INTO telemetry VALUES (?,?,?)',(m.id,r['tick'],json.dumps(r)))
        if self.publisher:
            try: self.publisher.publish(f'factory/{m.id}/telemetry',json.dumps(r),qos=0)
            except Exception: pass # local source of truth remains available
    def event(self,mid,action,detail): self.db.execute('INSERT INTO events(tick,at,asset,action,detail) VALUES (?,?,?,?,?)',(self.tick,now(),mid,action,detail))
    def _refresh(self):
        mids=list(self.machines); windows=[list(self.history[mid]) for mid in mids]; preds=self.predictor.predict_many(windows)
        for mid,rows,p in zip(mids,windows,preds):
            m=self.machines[mid]; r=rows[-1]; w=wear_estimate(rows); diag=diagnostics(rows); status='Healthy'
            if r['failed']: status='Failed'; p=dict(rul=0,low=0,high=0,risk=100)
            elif len(rows)<WINDOW: status='Syncing'
            elif p['rul']<48 or p['risk']>=50: status='Critical'
            elif p['rul']<150 or diag['signals']: status='Warning'
            advice={'Failed':'Simulated asset stopped. Create a corrective work order.','Critical':'Schedule inspection or maintenance in the simulated current shift.','Warning':'Review the trend and plan an inspection.','Healthy':'Continue monitoring.','Syncing':'Collecting a fresh sensor window.'}[status]
            self.cache[mid]=dict(id=mid,name=m.name,zone=m.zone,status=status,advice=advice,health=round(100*(1-w)),wear=round(w,4),latest=r,history=rows[-90:],settings=m.settings(),fault=m.fault if self.tick<=m.fault_until else 'none',fault_until=m.fault_until,hours=m.hours,downtime=m.downtime,services=m.services,output=round(m.output,2),availability=round(100*(m.hours-m.downtime)/max(1,m.hours),1),diagnostics=diag,model_ready=len(rows)>=WINDOW,**p)
            # A single alert per continuous condition; acknowledgment is separate from resolution.
            desired={}
            if status in ('Failed','Critical','Warning'): desired['condition']=(status,f'{status}: estimated RUL {p["rul"]} h')
            if diag['signals']: desired['anomaly']=('Warning','Abnormal '+', '.join(diag['signals']))
            existing={a['kind']:a for a in self.db.execute('SELECT * FROM alerts WHERE asset=? AND closed IS NULL',(mid,))}
            for kind,a in existing.items():
                if kind not in desired or a['severity']!=desired[kind][0] or (kind=='anomaly' and a['message']!=desired[kind][1]):
                    self.db.execute('UPDATE alerts SET closed=? WHERE id=?',(self.tick,a['id']))
            for kind,(severity,message) in desired.items():
                a=existing.get(kind)
                if not a or a['severity']!=severity or (kind=='anomaly' and a['message']!=message):
                    self.db.execute('INSERT INTO alerts(asset,kind,severity,message,opened) VALUES (?,?,?,?,?)',(mid,kind,severity,message,self.tick))
                elif kind=='condition' and a['message']!=message:
                    self.db.execute('UPDATE alerts SET message=? WHERE id=?',(message,a['id']))
    def step(self,force=False):
        with self.lock,self.db:
            if not self.running and not force: return
            self.tick+=1
            for m in self.machines.values(): self._reading(m,m.reading(self.tick))
            self._save(); self._refresh()
    def state(self):
        with self.lock:
            machines=list(self.cache.values()); alerts=self.db.execute('SELECT count(*) FROM alerts WHERE closed IS NULL AND acknowledged=0').fetchone()[0]
            orders=self.db.execute("SELECT count(*) FROM orders WHERE status!='Completed'").fetchone()[0]
            return dict(tick=self.tick,running=self.running,interval=self.interval,transport=self.transport,machines=machines,active_alerts=alerts,open_orders=orders,synthetic=True)
    def settings(self,mid,settings):
        with self.lock,self.db:
            m=self.machines[mid]
            for k,v in settings.items(): setattr(m,k,v)
            self.event(mid,'settings',json.dumps(settings)); self._save()
            # Wait for next tick to reflect actual telemetry; clear the averaging window on change.
            self.history[mid].clear(); self._meta('window_'+mid,self.tick); self._reading(m,m.reading(self.tick,False)); self._refresh()
    def fault(self,mid,kind,duration):
        with self.lock,self.db:
            m=self.machines[mid]
            if m.failed and kind!='none': raise ValueError('Repair the stopped asset before injecting a fault')
            m.fault=kind; m.fault_until=self.tick+duration if kind!='none' else self.tick
            self.event(mid,'fault',f'{FAULTS[kind]} · {duration} simulated hours'); self._save(); self._refresh()
    def _service(self,mid):
        m=self.machines[mid]; m.wear=0; m.fault='none'; m.fault_until=0; m.services+=1
        self.history[mid].clear(); self._meta('window_'+mid,self.tick); self._reading(m,m.reading(self.tick,False)); self._save(); self._refresh()
        self.event(mid,'maintenance','Simulated wear reset; equipment returned to service')
    def work_order(self,mid,title,priority,notes):
        with self.lock,self.db:
            if self.db.execute("SELECT 1 FROM orders WHERE asset=? AND status!='Completed'",(mid,)).fetchone(): raise ValueError('An open work order already exists for this asset')
            cur=self.db.execute('INSERT INTO orders(asset,title,priority,status,created,updated,notes) VALUES (?,?,?,?,?,?,?)',(mid,title,priority,'Open',self.tick,self.tick,notes)); self.event(mid,'work_order',f'WO-{cur.lastrowid} created: {title}'); return cur.lastrowid
    def transition(self,oid,status):
        with self.lock,self.db:
            row=self.db.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
            if not row: raise KeyError('Unknown work order')
            expected={'Open':'In progress','In progress':'Completed'}.get(row['status'])
            if status!=expected: raise ValueError('Invalid work-order transition')
            self.db.execute('UPDATE orders SET status=?,updated=? WHERE id=?',(status,self.tick,oid)); self.event(row['asset'],'work_order',f'WO-{oid}: {status}')
            if status=='Completed': self._service(row['asset'])
    def ack(self,aid):
        with self.lock,self.db:
            row=self.db.execute('SELECT * FROM alerts WHERE id=?',(aid,)).fetchone()
            if not row: raise KeyError('Unknown alert')
            if not row['acknowledged']:
                self.db.execute('UPDATE alerts SET acknowledged=1 WHERE id=?',(aid,)); self.event(row['asset'],'acknowledge',f'Alert {aid} acknowledged')
    def list_rows(self,table,limit=100):
        assert table in ('alerts','orders','events')
        with self.lock: return [dict(r) for r in self.db.execute(f'SELECT * FROM {table} ORDER BY id DESC LIMIT ?',(limit,))]
    def telemetry(self,mid,limit=1000):
        with self.lock: return [json.loads(r[0]) for r in reversed(self.db.execute('SELECT payload FROM telemetry WHERE id=? ORDER BY tick DESC LIMIT ?',(mid,limit)).fetchall())]
    def snapshot(self,mid):
        with self.lock: return self.cache[mid]['wear'],self.machines[mid].settings(),self.tick
    def controls(self,running=None,interval=None):
        with self.lock,self.db:
            if running is not None: self.running=running
            if interval is not None: self.interval=interval
            self._save(); self.event(None,'simulation',f'{"Running" if self.running else "Paused"}; {self.interval}s/tick')
    def close(self): self.db.close()
