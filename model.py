"""RUL model and residual-based diagnostics. Train/test split is by complete run."""
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sim import Machine, wear_rate

WINDOW=10
CAP=500
FIELDS=('temperature','vibration','current','load','speed','cooling')
FEATURE_NAMES=[f'{k}_mean' for k in FIELDS]+[f'{k}_last' for k in FIELDS[:3]]+[f'{k}_std' for k in FIELDS[:3]]

def features(rows):
    a=np.array([[r[k] for k in FIELDS] for r in rows[-WINDOW:]],dtype=float)
    return np.r_[a.mean(axis=0),a[-1,:3],a[:,:3].std(axis=0)]

def dataset(n,seed):
    rng=np.random.default_rng(seed); X=[]; y=[]; groups=[]; baselines=[]
    for i in range(n):
        m=Machine('train','Training asset','synthetic',float(rng.uniform(45,100)),float(rng.uniform(65,130)),float(rng.uniform(30,100)),seed=seed*1000+i)
        rows=[]
        for tick in range(1,6001):
            r=m.reading(tick)
            if m.failed: break
            rows.append(r)
        else: continue # exclude censored runs rather than label them as failures
        for end in range(WINDOW,len(rows)+1,6):
            w=rows[end-WINDOW:end]; X.append(features(w)); y.append(min(CAP,tick-end)); groups.append(i)
            baselines.append(min(CAP,max(0,(1-wear_estimate(w))/wear_rate(w[-1]['load'],w[-1]['speed'],w[-1]['cooling']))))
    return np.array(X),np.array(y),np.array(groups),np.array(baselines)

def wear_estimate(rows):
    # Median of independent sensor inversions makes one-channel faults less influential.
    estimates=[]
    for r in rows[-WINDOW:]:
        if r['failed']: return 1.
        t=(r['temperature']-45-.3*r['load']+.15*(r['cooling']-70))/25
        v=np.sqrt(max(0,(r['vibration']-1.5-.02*r['speed'])/5))
        c=(r['current']-5-.12*r['load'])/4
        estimates.append(np.median([t,v,c]))
    return float(np.clip(np.median(estimates),0,1))

def diagnostics(rows):
    r=rows[-1]; w=wear_estimate(rows)
    if r['failed']: return {'score':0,'label':'Equipment stopped','residuals':{},'signals':[]}
    expected=[45+.3*r['load']+25*w-.15*(r['cooling']-70),1.5+.02*r['speed']+5*w*w,5+.12*r['load']+4*w]
    residuals={k:round((r[k]-e)/s,2) for k,e,s in zip(FIELDS[:3],expected,[1.4,.3,.4])}
    signals=[k for k,v in residuals.items() if abs(v)>=4]
    return {'score':round(min(100,max(abs(v) for v in residuals.values())*10)), 'label': 'Sensor deviation detected' if signals else 'Within illustrative limits','residuals':residuals,'signals':signals}

class Predictor:
    def __init__(self):
        X,y,g,_=dataset(110,42); T,z,t,b=dataset(30,1337)
        self.model=RandomForestRegressor(n_estimators=48,max_depth=15,min_samples_leaf=3,random_state=42,n_jobs=1).fit(X,y)
        p=self.model.predict(T)
        self.metrics={'algorithm':'Random Forest regressor','train_runs':int(len(set(g))),'test_runs':int(len(set(t))), 'train_samples':len(y),'test_samples':len(z),'mae':round(float(mean_absolute_error(z,p)),2),'rmse':round(float(np.sqrt(mean_squared_error(z,p))),2),'r2':round(float(r2_score(z,p)),3),'baseline_mae':round(float(mean_absolute_error(z,b)),2),'cap':CAP,'window':WINDOW,'features':[{'name':k,'importance':round(float(v),4)} for k,v in sorted(zip(FEATURE_NAMES,self.model.feature_importances_),key=lambda x:-x[1])], 'holdout':[{'actual':int(z[i]),'predicted':round(float(p[i]),1)} for i in np.linspace(0,len(z)-1,100,dtype=int)]}
    def predict_many(self, windows):
        a=np.array([features(w) for w in windows]); trees=np.array([t.predict(a) for t in self.model.estimators_]); out=[]
        for j in range(len(windows)):
            v=trees[:,j]; out.append(dict(rul=round(float(v.mean())),low=round(float(np.quantile(v,.1))),high=round(float(np.quantile(v,.9))),risk=round(float((v<48).mean()*100))))
        return out
