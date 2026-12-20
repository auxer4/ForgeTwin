"""Software-only equipment simulator; units and wear law are illustrative."""
from dataclasses import dataclass, asdict
import random

ASSETS = {
    'cnc': ('CNC milling machine', 'Machining · Cell A', 72, 100, 70, .15),
    'press': ('Hydraulic press', 'Forming · Cell B', 85, 105, 60, .55),
    'conveyor': ('Conveyor motor', 'Material handling · Cell C', 60, 90, 75, .05),
    'pump': ('Coolant pump', 'Utilities · Cell D', 80, 110, 55, .80),
}
FAULTS = {'none': 'Normal operation', 'overheat': 'Cooling restriction', 'imbalance': 'Rotor imbalance', 'overcurrent': 'Electrical overload'}

def wear_rate(load, speed, cooling):
    return .002*(load/70)**3*(speed/100)**1.5*(1+(70-cooling)/100)

@dataclass
class Machine:
    id: str
    name: str
    zone: str
    load: float
    speed: float
    cooling: float
    wear: float = 0.
    seed: int = 1
    hours: int = 0
    downtime: int = 0
    output: float = 0.
    services: int = 0
    fault: str = 'none'
    fault_until: int = 0

    @property
    def failed(self): return self.wear >= 1

    def settings(self): return {k: getattr(self,k) for k in ('load','speed','cooling')}

    def reading(self, tick, advance=True):
        rng = random.Random(self.seed*1000003 + tick)
        if tick > self.fault_until: self.fault = 'none'
        active = self.fault if not self.failed else 'none'
        if advance:
            if not self.failed:
                factor = {'none':1, 'overheat':1.65, 'imbalance':1.45, 'overcurrent':1.35}[active]
                self.wear = min(1, self.wear + wear_rate(self.load,self.speed,self.cooling)*factor*rng.uniform(.6,1.4))
            self.hours += 1
            if self.failed: self.downtime += 1
            else: self.output += self.load*self.speed/7000
        on = not self.failed
        # Setpoints are preserved even on failure; actual load/speed are zero.
        load, speed = (self.load, self.speed) if on else (0,0)
        temp = 45+.3*load+25*self.wear-.15*(self.cooling-70)+rng.gauss(0, .85)
        vib = 1.5+.02*speed+5*self.wear**2+rng.gauss(0,.12)
        current = (5+.12*load+4*self.wear+rng.gauss(0,.22)) if on else 0.
        if on:
            temp += 16 if active=='overheat' else 0
            vib += 3.4 if active=='imbalance' else 0
            current += 7 if active=='overcurrent' else 0
        return dict(tick=tick, id=self.id, temperature=round(temp,2), vibration=round(max(0,vib),3), current=round(max(0,current),2), load=load, speed=speed, cooling=self.cooling, failed=self.failed)

    def dump(self): return asdict(self)

def default_machines():
    return {key: Machine(key,*spec,seed=i+11) for i,(key,spec) in enumerate(ASSETS.items())}
