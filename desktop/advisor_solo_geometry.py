"""Spatial and inventory features for single-runner estimates.

A valid stretch is an opportunity. A narrow area, a moving target and a
long approach present different problems even at the same activation rate.
Use metres throughout. Distances from seconds assume 20 m/s only for the
overlap prior. The time trial uses the engine's actual speed.
"""
from advisor_solo_context import clamp
from advisor_solo_pack import positions


def geometry(ctx,i):
    if i in ctx.spatial:
        return ctx.spatial[i]
    z,f = ctx.effect(i),ctx.describe(i)
    text = ctx.text[i]
    d = ctx.base['distance']
    line = 2*d/3
    ranges = ctx.intervals.get(i) or [(0.,0.)]
    lo,hi = ranges[0][0],ranges[-1][1]
    width = sum(b-a for a,b in ranges)

    def coverage(start,end):
        return sum(max(0,min(b,end)-max(a,start)) for a,b in ranges)/max(1,width)

    duration = z['duration']*d/1000
    velocity = z['velocity']+z['instant']
    accel = z['accel']
    later = coverage(line,d)
    random = 'random' in text
    start = f['opening'] or z['start'] or (lo==0 and not f['traffic'] and not random)
    distance = min(max(line-b,a-line,0) for a,b in ranges)
    fit = clamp(1-distance/150)
    chance = coverage(line-10*duration,line+95) if random else fit
    close = any(k in text for k in ('blocked_front','is_behind','bashin_diff_infront','overtake','infront_near'))
    chasing = any(k in text for k in ('bashin_diff_behind','behind_near','is_surrounded'))
    moves = any(k in text for k in ('change_order','overtake','compete_fight'))
    rank = positions(text,ctx.base['style'],(.25,)*4,(0,)*(ctx.field_size-1)) if f['rank_gate'] else 1.
    speed = velocity*duration
    waiting = f['drafting']+f['behind']
    # Relative to all valid stretches, which parts actually line up with
    # the spurt? Distinguish random selection from first qualifying metre.
    row = dict(entry=lo/d,exit=hi/d,band=width/d,span=(hi-lo)/d,parts=len(ranges),precise=width<30,
        zone=chance,pull=clamp((lo-line)/140,-1.,1.),closing=later,connection=coverage(line-180,line),
        release=accel*chance,block=accel*fit,drag=accel*later,impact=accel*duration*chance,
        aligned=z['power_time']*(1 if start else chance),finish_speed=speed*later,opening_speed=speed*start,
        gains=speed*(1-later),before=speed*coverage(0,line-200),boost=speed*coverage(line-200,line+30),
        conditional=speed*f['traffic'],exposed=speed*rank,power_open=accel*rank,
        rank=rank,rank_open=rank*f['rank_gate'],reach=rank*width/d,difficulty=1/max(1,1+waiting),
        close=close,nearby=chasing,transition=moves,boxed='blocked_front' in text,
        adjacent='blocked_side' in text,continuing='continue' in text,stuck='is_behind' in text,
        switch='change_order' in text,move_open='is_move_lane' in text,need_pass='is_overtake' in text,
        ahead='bashin_diff_infront' in text,tail='bashin_diff_behind' in text,
        close_top='distance_diff' in text,near_lead='distance_diff_top' in text,
        onetime='onetime' in text,later_half='laterhalf' in text,stat=z['green_wit']+z['green_speed']>0,
        slope_hit='slope' in text,turning='corner' in text,home='is_last_straight' in text,
        front_straight='straight_front_type' in text,focus='temptation' in text,
        hpcheck='hp_per' in text,running='running_style' in text,triggerheal=z['need_heal']*z['hp'],
        percent_rank='order_rate' in text,preroll='random_lot' in text,time_lock=f['time_floor']*20/d,
        follower='behind_near_lane_time' in text,random=random,waiting=waiting,near=f['near']>0,
        chain='is_activate_other' in text)
    ctx.spatial[i] = {'zone_'+k:float(v) for k,v in row.items()}
    return ctx.spatial[i]


def interplay(ctx,i,inventory):
    """What can this complete build do before this trigger is needed?"""
    row = geometry(ctx,i)
    others = [j for j in inventory if j!=i]
    zones = [geometry(ctx,j) for j in others]
    effects = [ctx.effect(j) for j in others]
    z,f = ctx.effect(i),ctx.describe(i)
    head = sum(o['zone_before']+o['zone_gains']+o['zone_opening_speed'] for o in zones)
    aligned = sum(o['zone_release'] for o in zones)
    late = sum(o['zone_finish_speed'] for o in zones)
    kick = sum(o['accel_start'] for o in effects)
    delay = sum(o['start_delay'] for o in effects)
    demand = sum(o['at_front'] for o in effects)
    return dict(row,setup=head,other_launch=aligned,other_closing=late,opening_help=kick+delay*.40,
                other_leads=demand,kick_for_lead=kick*z['at_front'],delay_for_lead=delay*z['at_front'],
                before_lead=row['zone_gains']*demand,spurt_setup=row['zone_release']*head,
                stack=row['zone_release']*aligned,closing_speed=ctx.base['distance']*row['zone_closing']*z['velocity'],
                rank_space=f['width']*row['zone_band'],lead_heal=z['hp']*z['at_front'])
