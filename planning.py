"""Virtual experiments. They never mutate the equipment simulator."""
import numpy as np
from sim import wear_rate

def scenario(wear, settings, horizon=168, samples=128):
    rate=wear_rate(**settings)
    # Common random numbers make comparisons repeatable; life uses cumulative random wear.
    rng=np.random.default_rng(1042); increments=rng.uniform(.6,1.4,(samples,4000))*rate
    crossed=np.cumsum(increments,axis=1)>=max(0,1-wear)
    # life is censored at 4000h; explicitly report the horizon cap.
    life=np.where(crossed.any(axis=1),crossed.argmax(axis=1)+1,4000)
    if wear>=1: life[:]=0
    run=np.minimum(horizon,np.maximum(0,life-1))
    output=run*settings['load']*settings['speed']/7000
    energy=run*(5+.12*settings['load']+4*wear)*(settings['speed']/100)*.4+run*settings['cooling']*.02
    return dict(settings=settings,life=round(float(np.median(life))),p10=round(float(np.quantile(life,.1))),p90=round(float(np.quantile(life,.9))),failure_risk=round(float((life<=horizon).mean()*100),1),output=round(float(output.mean()),1),energy_index=round(float(energy.mean()),1),horizon=horizon,samples=samples,life_cap=4000)

def optimize(wear, settings, horizon, max_risk):
    candidates=[]
    for load in (40,55,70,85,100):
        for speed in (60,80,100,120):
            for cooling in (60,80,100):
                s={'load':load,'speed':speed,'cooling':cooling}
                # Cheap deterministic screening; simulate finalists using same model as workbench.
                life=(1-wear)/wear_rate(**s)
                if life >= horizon*.97:
                    output=horizon*load*speed/7000
                    candidates.append((output,life,s))
    candidates.sort(key=lambda x:(-x[0],-x[1])); results=[]
    for _,_,s in candidates[:20]:
        r=scenario(wear,s,horizon,64)
        if r['failure_risk']<=max_risk: results.append(r)
    return sorted(results,key=lambda r:(-r['output'],r['energy_index']))[:5]
