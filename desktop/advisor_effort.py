"""Constant-effort reference from the pinned GlobalSim parameters.

A flat course, immediate target speeds and one finish acceleration are
counterfactuals for proposing purchases. They are never race predictions.
"""
from math import sqrt

from advisor_solo_context import effective_stat, clamp


class Effort:
    def __init__(self, params, ctx, runner, mood):
        d = self.distance = ctx.course['distance']
        style = runner['strategy']
        self.ctx = ctx
        self.hp = hp = params['Hp']
        data = params['BasetTargetSpeed']
        phases = (data['PhaseBaseTargetSpeedPerArray']+data['PhaseBaseTargetSpeedPerExArray'])[style-1]
        stats = runner['uma']['stats']
        def stat(key):
            return effective_stat(stats.get(key,1),mood)
        def grade(key,table):
            return dict(zip('SABCDEFG',table)).get(runner.get(key),1.)
        self.base = b = params['raceBaseSpeedBaseSpeed']-(d-params['raceBaseSpeedBaseDistance'])/params['raceBaseSpeedDistanceRate']
        self.factor = hp['HpInitialVal1']*hp['HpMaxCoef'+('Nige','Senko','Sashi','Oikomi','OoNige')[style-1]]
        self.max_hp = d+self.factor*stat('stamina')
        ground = ctx.base['surface_drag']
        self.drag = (1.02 if ground==4 else (1.01 if ctx.base['dirt'] else 1.02) if ground==3 else 1.)
        self.guts = 1+hp['HpGutsCoef']/sqrt(stat('guts')*hp['HpGutsCoefSqrt'])
        self.start,self.mid,end = [b*phases[k]/100 for k in ('Start','Middle','End')]
        aptitude = grade('distance',(1.05,1,.9,.8,.6,.4,.2,.1))
        speed = stat('speed')
        def top(x):
            target = end+sqrt(x*data['PhaseEndBaseTargetSpeedCoef'])*aptitude*params['addSpeedParamCoef']
            return ((target+b*params['lastSpurtBaseTargetSpeedAddCoef'])*params['baseTargetSpeedCoef']
                    +sqrt(x*params['LastSpurtTargetSpeedCoefSqrt'])*aptitude*params['addSpeedParamCoef']
                    +(stat('guts')*params['LastSpurtTargetSpeedGutsCoef1'])**params['LastSpurtTargetSpeedGutsPow']
                    *params['LastSpurtTargetSpeedGutsCoef2'])
        self.top = top(speed)
        self.speed_stat = (top(speed+1)-self.top)*d/(3*self.top)
        rows = params['Speed']
        coef = (rows['PhaseAccelCoefArray']+rows['PhaseAccelCoefExArray'])[style-1]['End']
        self.accel = max(.01,sqrt(stat('power')*params['AccelPowCoefSqrt'])*params['accelPowCoef']*coef
                         *grade('surface',(1.05,1,.9,.8,.7,.5,.3,.1))*grade('distance',(1,1,1,1,1,.6,.5,.4)))
        approach = self.cost(self.start)*d/6+self.cost(self.mid)*d/2
        late = self.cost(self.top)*self.guts
        # choose_plan budgets to 60 m before the finish. Depletion includes those 60 m.
        self.finish = approach+late*d/3
        self.spurt = self.finish-60*late
        self.stamina = (self.finish-d)/self.factor
        self.margin = 100*(self.max_hp-self.finish)/self.max_hp

    def cost(self,speed):
        """HP per metre at the normal drain rate, before the late guts factor."""
        h = self.hp
        return ((speed-self.base+h['SpeedGapParam1'])**2/h['SpeedGapParam1Pow']
                *h['HpDecBase']*h['HpDecRateBaseNormal']*self.drag/speed)

    def kick(self,extra,seconds,offset=0.):
        """Area saved under a linear acceleration ramp, including time at cap."""
        remaining = max(0.,self.top-self.mid-self.accel*offset)
        if extra<=0 or remaining<=0:
            return 0.
        dt = min(seconds,remaining/(self.accel+extra))
        return extra*dt*(remaining-.5*(self.accel+extra)*dt)/self.accel

    def bounds(self,i):
        """Signed envelope for a single cast on the reference trajectory.

        Allow no cast at all, or full duration starting at the best point
        on the ramp. Ignore interactions and indirect positioning effects.
        This does not bound the result of a race.
        """
        z = self.ctx.effect(i)
        if not z['available']:
            return 0.,0.
        t = z['duration']*self.distance/1000
        speed = (z['velocity']+z['instant'])*t
        passive = self.speed_stat*z['green_speed']
        low = min(0.,speed)+min(0.,passive)
        high = max(0.,speed)+max(0.,passive)+self.kick(z['accel'],t)
        return low,high

    def skill(self,i):
        from advisor_solo_geometry import geometry
        ctx,d = self.ctx,self.distance
        z = ctx.effect(i)
        if not z['available']:
            return 0.,0.,0.
        g = geometry(ctx,i)
        late = g['zone_closing']
        t = z['duration']*d/1000
        v = z['velocity']+z['instant']
        # Integrate a uniform cast location over the feasible stretches.
        # The cap is the time left to the finish at a flying start.
        limit = max(0.,(1-g['zone_entry'])*d/self.top)
        duration = min(t,limit)
        if g['zone_random'] and t:
            width = area = 0.
            for a,b in ctx.intervals.get(i,()):
                b = min(b,d)
                if b<=a:
                    continue
                cut = clamp(d-t*self.top,a,b)
                area += (cut-a)*t+(b-cut)*(d-(cut+b)/2)/self.top
                width += b-a
            if width:
                duration = area/width
        repeats = 1.
        if z['multi'] and z['corner']:
            # A second turn has to fall beyond the distance-scaled cooldown.
            cd = min((b['rawCooldown']/10000 for b in ctx.branches.get(i,()) if b.get('rawCooldown',0)>0),default=500.)
            repeats += .5*clamp((g['zone_span']*d-cd*d/1000*self.mid)/max(1,d*.15))
        travel = v*duration*repeats
        speed = self.mid*(1-late)+self.top*late
        burn = (self.cost(max(1.,speed+v))-self.cost(speed))*speed*duration*repeats*(1+late*(self.guts-1))
        hp = z['hp']+100*(self.factor*z['green_stamina']-burn)/self.max_hp
        boost = self.kick(z['accel'],t)
        if boost:
            if g['zone_random']:
                # Integrate overlap of a random activation with the acceleration
                # interval. A cast before the transition can still be active.
                avg = width = 0.
                for a,b in ctx.intervals.get(i,()):
                    for j in range(8):
                        offset = (a+(b-a)*(j+.5)/8-2*d/3)/self.mid
                        avg += (b-a)*self.kick(z['accel'],max(0.,t+min(0.,offset)),max(0.,offset))
                    width += (b-a)*8
                boost = avg/max(1.,width)
            else:
                boost *= g['zone_zone']*clamp(1-g['zone_pull'])
        return travel+boost+self.speed_stat*z['green_speed'],hp,late


def reference(refs,ctx,runner,mood):
    parameters = getattr(refs,'parameters',None)
    if not parameters or not parameters.get('parameters',{}).get('Hp'):
        return None
    return Effort(parameters['parameters'],ctx,runner,mood)
