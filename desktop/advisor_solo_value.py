"""Translate paired solo measurements into estimates for a hypothetical pack.

The models are pure data. No learner, archive, field, or network is used at
runtime. The same feature functions are used when refitting offline.
"""
from collections import defaultdict
from math import sqrt
from typing import NamedTuple

from advisor_personalize import predict, proportional_tiers
from advisor_solo_context import clamp
from advisor_solo_health import section_terms
from advisor_solo_geometry import geometry
from advisor_timing import trigger_times, nth_activation


class Estimate(NamedTuple):
    value: float       # standardized personal and team outcome, blended with pace
    direct: float      # greater emphasis on winning than on average placing
    pace: float
    chance: float      # probability in the reference pack
    gain: float        # measured deletion in seconds
    isolated: float    # measured in isolation
    mechanical: float  # catalog magnitude


def estimate(ctx, form, inventory, observation):
    from advisor_solo_model import VALUE, DIRECT, TIME, ACTIVE
    f = ctx.describe_list(form,inventory)
    f.update(observation)
    if not f['available']:
        return Estimate(*(0.,)*7)
    value,direct,pace,chance = (predict(m,f) for m in (VALUE,DIRECT,TIME,ACTIVE))
    return Estimate(value,direct,pace,clamp(chance),f['gain_s'],f['isolated'],f['mechanical'])


def averaged(observations):
    return Estimate(*(sum(column)/len(observations) for column in zip(*observations)))


def adjusted(ctx,pack,form,estimate):
    info = ctx.describe(form)
    v,b,t,a,g,ac,p = estimate
    if not ctx.effect(form)['available'] or (not info['traffic'] and not ac):
        return Estimate(0.,0.,0.,0.,0.,ac,p)
    if pack.shape=='alone':
        return Estimate(g,g,g,ac,g,ac,p)
    if not info['traffic']:
        return estimate
    chance = pack.chance(form,a,ac)
    if not chance:
        return Estimate(0.,0.,0.,0.,g,ac,p)
    # Adjust only the part that requires an opportunity. Keep the model's
    # default calibration for the balanced reference scenario. The floor
    # protects rare skills against unbounded ratios on unusual courses.
    factor = clamp((chance+.06)/(a+.06),.1,1.8)
    return Estimate(v*factor,b*factor,t*factor,chance,g,ac,p)


def priorities(ctx, by_id, forms, stats, replaced):
    """Multiple objectives nominate candidates. Only checkouts can win."""
    values = defaultdict(dict)
    for i,(v,b,t,a,g,ac,p) in stats.items():
        z = ctx.effect(forms[i])
        traffic = ctx.describe(forms[i])['traffic'] and z['hp']<=0
        # Recovery has a threshold, so don't add it up as a constant time
        # saving. Also nominate packages with specific casts and backups.
        values['model'][i] = v
        values['direct'][i] = b
        values['pace'][i] = t
        values['mechanics'][i] = p*a
        values['solo'][i] = g
        values['package'][i] = (.4*v+.42*t+.18*b) if not z['hp'] else min(.055,max(.012,.5*v))
        values['speed'][i] = (.6*v+.15*b+.25*t) if not z['hp'] else 0.
        values['adjust'][i] = (.75*v+.25*t-g) if traffic else 0.
        values['bonus'][i] = max(0.,v*(1-ac)) if traffic else 0.
        values['location'][i] = t-.95*g if traffic else 0.
    groups = proportional_tiers(by_id,forms,ctx.metadata,ctx,replaced)
    for group in groups:
        norm = sum(k*k for k in group.values())
        for key,model in values.items():
            if key in ('solo','mechanics'):
                continue
            slope = sum(k*model[i] for i,k in group.items())/norm
            for i,k in group.items():
                model[i] += .58*(k*slope-model[i])
    return dict(values)


def conditions(ctx,owned):
    """Small regularized interactions. No course, skill, or character IDs."""
    return dict(base=1.,front=float(ctx.base['style']==1),rear=.8*(ctx.base['style']>=3),
                recovery=float(any(ctx.effect(i)['need_heal'] for i in owned)),
                leader=.75*any(ctx.effect(i)['at_front'] for i in owned),
                distance=clamp((ctx.base['distance']-1950)/750,-1.5,1.5),
                pace=.62*(ctx.style==2),end=.65*(ctx.style==4),late=.48*(ctx.style==3))


def same_trigger(ctx,old,form):
    """Reuse a measured opportunity only for equivalent activation windows."""
    def conditions(i):
        skill = ctx.metadata[str(i)]
        return skill.get('activateLot'),tuple(
            (b.get('precondition'),b.get('condition'),b.get('rawDuration'),b.get('rawCooldown'))
            for b in skill.get('branches',()))
    return conditions(old)==conditions(form)


def upgrade_terms(ctx,form,stats,old,baseline):
    """Remove the physical benefit already owned, including positioning.

    Both the measured time difference and estimated values already compare
    against the lower tier. Only its effect and opportunity belong here.
    """
    upper = skill_terms(ctx,form,stats)
    chance = stats if same_trigger(ctx,old,form) else baseline
    lower = skill_terms(ctx,old,Estimate(0.,0.,0.,chance.chance,0.,chance.isolated,0.))
    return {key:v-lower[key] for key,v in upper.items()}


def skill_terms(ctx, form, stats):
    """Per-skill features computed once per search and form."""
    v,b,t,a,g,ac,p = stats
    f,z = ctx.describe(form),ctx.effect(form)
    d = ctx.base['distance']
    hp = z['hp']>0 and not z['need_heal']
    lane = f['traffic']
    vel = (z['velocity']+z['instant'])*z['duration']*d/20000
    stam = z['green_stamina']*.00055*d/2000
    speed = vel*max(.1,a)
    late = z['late'] or f['approach']
    gate = z['accel_window']*.62+z['accel_start']*.7+z['accel_random']*.16
    early = z['mid'] or f['opening'] or f['time_floor'] or z['start']
    text = ctx.text[form]
    pos = not late and (early or 'random' in text and 'phase_random==2' not in text)
    start = z['start'] and not z['triggers']
    x = dict(traffic=(t-g*.9) if lane and not hp else 0.,contact=lane*(v-g)*(not hp),
        bonus=lane*v*(1-ac)*(not hp),est=v,gold=b,clock=t,solo=clamp(g,-.25,.25),
        raw=p*a,passive=z['green_speed']*.0009*d/2000,wit=z['green_wit']*.00045,
        guts=z['green_guts']*.00025,power=z['green_power']*.0005,energy=stam,
        opening=z['start_delay']*.08,lead=z['accel_start']*a,late=gate*a,end=z['accel_late']*a,
        movement=vel,straight=vel*z['straight'],corners=vel*z['corner'],mid=speed*pos,close=speed*late,
        start=speed*bool(early),near=speed*(f['near']>0),passby=speed*f['move'],
        follow=speed*(f['drafting']>0),chased=speed*(f['behind']>0),crowd=speed*f['blocked'],
        flow=speed*lane,drafting=z['accel']*bool(f['drafting'])*a,
        lost=vel*(a-ac),flank=gate*(a-ac),competitive=speed*f['rank_gate'],
        accel=z['accel']*a,heal=z['hp']*.02*a,unseen=z['hp']*.02*(a-ac),
        healing=.04*a*hp,heard=stam*(ctx.reserve<6),need=clamp((4-ctx.reserve)/6)*z['hp']*a*.02,
        projected=v if not hp else 0.,velocity=vel*a,qualification=.02*(a-ac),full=.015,
        starts=.03*start,greed=.03*z['multi'],lead_get=.025*bool(z['at_front']),
        head=z['velocity']*bool(early)*.15,jump=.02*bool(start and a>.95),
        conditional=.02*bool(lane),delay=z['start_delay']**2*.05,
        uncond=.015*(not lane),decisive=v if gate or late else 0.,hp=g if hp else 0.,
        solo_anchor=g if ac>.1 and lane and not hp else 0.,
        difference=clamp(t-g,-.1,.1) if not hp else 0.)

    early=(f['opening'] or z['mid'] or z['start'] or f['time_floor']>0) and not(z['late'] or f['approach'])
    late=z['late'] or f['approach']
    lead=z['at_front'] or f['rank_gate'] and f['trigger_max']<=3
    opening_speed=x['velocity'] if early else .5*x['velocity'] if not late else 0.
    boost=(z['accel_start']*.42+z['start_delay']*.1)*stats.chance
    green=(x['passive']+x['guts']+x['power']+x['wit'])
    pure=z['hp']>0 and not z['velocity'] and not z['instant'] and not z['accel']
    gate=bool(f['rank_gate'] and (z['accel']>0 or late))
    x.update(gated=x['clock']*gate,deep=x['late']*lead,closing=x['velocity']*late,
             morning=opening_speed+boost,blocked_speed=x['late']*bool(f['drafting'] or f['blocked'] or f['near']),
             positioning=opening_speed,burst=boost,wits=x['wit']*bool(z['vision']),
             first=(stats.value if lead else 0.),green=green,passive_speed=x['passive']*stats.chance,
             spare_hp=x['heal']*pure,pure_solo=x['solo']*pure,mixed_hp=x['heal']*(not pure),
             switch=x['velocity']*f['move'],heal_speed=x['velocity']*bool(z['hp']),
             white=(stats.value if f['rarity']==1 else 0.),target=x['est']*gate,
             pressure=opening_speed*bool(f['contact']),fluke=stats.value*(1-stats.chance),
             lottery=x['late']*bool(f['lottery']),accelfit=z['accel_window']*stats.chance,
             window_power=x['est']*bool(z['accel_window']),fake_win=stats.gain*lead,
             backloaded=stats.value*late,p_speed=x['passive']*bool(f['lottery']),velocity_gated=x['velocity']*lead,
             lever=x['raw']*stats.chance,timing=x['gold']*gate,statcount=.03*bool(green),late_health=.02*z['hp']*late)

    # Identical nominal speed can have very different overlap with the
    # acceleration zone, a climb or the end of the race. Use the actual
    # opportunity window rather than a category tied to a particular course.
    window = geometry(ctx,form)
    clock = z['duration']*d/1000
    gain = (z['velocity']+z['instant'])*clock*a/20
    before = window['zone_entry']<.54 and not z['late']
    after = window['zone_entry']>.55
    close = bool(window['zone_boxed'] or f['behind'] or window['zone_nearby'])
    score = .60*v+.15*b+.25*t
    x.update(slope_speed=gain*window['zone_slope_hit'],entry_speed=gain*window['zone_entry'],
             continued_speed=gain*window['zone_continuing'],time_gate_speed=gain*f['time_floor']*.05,
             instant_speed=z['instant']*clock*a*.05,home_speed=gain*window['zone_home'],
             spurt_speed=gain*window['zone_zone'],link_speed=gain*window['zone_connection'],
             rank_limited=gain*(1-window['zone_rank']),reach_speed=gain*window['zone_reach'],
             last_speed=gain*window['zone_closing'],contact_width=gain*f['contact']*window['zone_band'],
             precise_speed=gain*window['zone_precise'],
             opening_value=score*(z['start']>0),middle_value=score*(z['mid']>0),
             early_value=score*before,late_value=score*after,
             early_traffic=score*lane*before,late_traffic=score*lane*after,
             random_value=score*(f['lot']<1),pack_only=score*(ac<.05),rare_solo=v*lane*(ac<.25),
             rare_pack=score*(a<.35),start_condition=score*(z['need_start']>0),
             start_kick=score*(z['accel_start']>0),timed_value=score*(f['time_floor']>0),
             front_value=score*(z['at_front']>0),close_value=score*close)
    return x


def build_terms(ctx, inventory, active, skills, summary, weights):
    """Score inventory thresholds after replacement and evolution.

    `skills` holds terms for optional purchases only. Owned and locked skills
    are shared baselines, but do count for prerequisites and stamina.
    """
    vec = defaultdict(float)
    for terms in skills:
        for name,value in terms.items():
            vec[name] += value
    d = ctx.base['distance']
    demand = max((ctx.effect(i)['need_heal'] for i in inventory),default=0)
    heals = [i for i in inventory if ctx.effect(i)['hp']>0 and not ctx.effect(i)['need_heal']]
    chance = fit = 0.
    if demand:
        casts = [(active[i],trigger_times(ctx.text[i],ctx.course)) for i in heals]
        chance,fit = nth_activation(casts,demand,d,.5)
    sustain = ctx.reserve-ctx.base['drain']+sum(ctx.effect(i)['hp']*active[i] for i in heals)
    vec.update(sustain=.02*clamp(4-sustain,0,10),missing=.02*clamp(-sustain,0,10),
        surplus=.02*clamp(sustain,0,10),chance=chance*.15,fit=fit*.18,
        lock=clamp(vec['starts']/.09)*vec['lead'],power2=max(0.,vec['late']-.2),
        back=.02*len(heals),backup=.05*len(heals) if demand>=3 else 0.)
    vec.update(mean=-summary['mean'],fast=-summary['fast'],slow=-.4*summary['slow'],
               empty=.4*summary['empty'])
    vec.update({'total_'+k:weights[k] for k in ('speed','adjust','package','pace','model','bonus')})

    # Positioning matters more when a later acceleration needs the lead.
    # Activation counters are measured in the actual complete checkout.
    lead = traffic = start = heal = middle = 0.
    rates = summary['active']
    for i in inventory:
        f,z = ctx.describe(i),ctx.effect(i)
        speed = (z['velocity']+z['instant'])*z['duration']*d/20000
        if z['at_front']:
            lead += .025+z['accel_window']*.48+speed
        if f['traffic']:
            traffic += .025+speed+z['accel_window']*.44
        if z['need_start']:
            start += rates.get(i,0.)*.15
        if z['need_heal']:
            heal += rates.get(i,0.)*.18
        if z['need_middle']:
            middle += rates.get(i,0.)*.07
    morning = vec['morning']
    strong = vec['heal']*50+ctx.reserve-ctx.base['drain']
    vec.update(pass_front=morning*lead,ready=morning*vec['first'],headed=morning*vec['gated'],
        lead_only=lead,start_trigger=start,heal_active=heal,middle_active=middle,
        start_win=start*lead,competitive_max=morning*traffic,
        velocity_power=vec['velocity']*vec['late'],late_power=vec['late']*vec['lead'],
        heals=vec['heal']*vec['heal'],spare=.02*clamp(strong,0.,5.),safe=.02*clamp(strong,2.,8.),
        surplus_hp=.02*clamp(strong,4.,14.),pure=.02*clamp(ctx.reserve,0.,6.)*vec['spare_hp']*5,
        fully_healed=vec['heal']*float(ctx.reserve>=3.),no_heal=vec['heal']*float(ctx.reserve<=0.),
        shape=.08*(strong>0))
    vec.update(timing_terms(ctx,inventory,active,summary,demand,heals))
    vec.update(section_terms(summary.get('health'),vec))
    return dict(vec)


def timing_terms(ctx,inventory,active,summary,need,heals):
    """Summarize the reliability and timing of combinations in this checkout.

    Conditional progress from matched trials is a share of finish time, an
    approximation of distance. The separate cast model uses course geometry.
    In particular, an additional recovery can move a trigger *out* of the
    acceleration window even when the chance of reaching it goes up.
    """
    d = ctx.base['distance']
    rates,when = summary['active'],summary['when']
    early = small = big = white = uncertain = extra = variance = green = hp = 0.
    reach = overlap = boost = advance = sustained = chains = 0.
    launch = power = gated = competitive = motion = position = 0.
    reliable = closing = progress = aligned = variation = unseen = 0.
    hill = last = mid = corner = straight = passes = stat = 0.
    casts = []
    for i in inventory:
        z,f = ctx.effect(i),ctx.describe(i)
        if not z['available']:
            continue
        text = ctx.text[i]
        a,b = active[i],rates.get(i,0.)
        at = when.get(i,.5)
        if i in heals:
            h = z['hp']
            small += a*min(h,1.5)
            hp += a*h
            early += a*h*max(0,.7-at)
            extra += a*max(0,h-1.5)
            big += h>3
            white += h<=1.55
            variance += a*(1-a)*h*h
            uncertain += a*f['traffic']
            if need:
                # In traffic, a lane change can happen earlier than on an
                # empty track. Spread it across the approach to mid-race.
                span = (.24,.34,.42,.56) if 'is_move_lane' in text else trigger_times(text,ctx.course)
                casts.append((a,span))
        green += z['green_stamina']*a*75/ctx.capacity
        raw = (z['velocity']+z['instant'])*z['duration']*d/20000
        accel = z['accel']
        gate = z['start_delay']*.1+z['accel_start']*.5
        speed = raw*a
        if z['need_heal']:
            value = accel*.6+raw
            at_line = b*max(0,1-abs(2/3-at)*d/170)
            overlap += at_line*value
            reach += b*value
            boost += at_line*accel
            advance += max(0,(2/3-at)*b*value)
            sustained += b*z['hp']*.03
        if z['need_start'] or z['need_middle']:
            chains += b*(accel*.5+raw)
        start = z['start'] or f['opening'] or z['mid'] or 'accumulatetime>=' in text and not z['late']
        end = z['late'] or f['approach'] or 'phase_firsthalf_random==3' in text or 'phase==3' in text
        share = .06 if end else 1. if start else .55
        if f['traffic']:
            variation += (speed+accel*.32*a)*(1-a)
            unseen += (a-b)*(raw+accel*.27)
            motion += speed*share
        if z['at_front'] or f['rank_gate'] and f['trigger_max']<=3:
            gated += speed+accel*.45*a
        if end or f['rank_gate'] and f['trigger_min']>=3:
            competitive += speed+accel*.45*a
        if z['green_power'] or z['green_wit'] or z['green_speed'] or z['green_guts']:
            stat += a
        power += z['accel_window']*a
        hill += speed*('slope==' in text)
        last += speed*('last' in text)
        mid += speed*('phase_random==1' in text)
        corner += speed*('corner_random' in text)
        straight += speed*('straight_random' in text)
        passes += speed*('is_overtake' in text)
        position += speed*share+gate*a
        closing += speed*(1-share)
        launch += a*gate
        reliable += speed*(b>=.8)
        progress += b*raw*(1-at)
        aligned += b*(raw+accel*.4)*max(0.,1-abs(at-2/3)*8)
    reserve = ctx.reserve-ctx.base['drain']
    levels = reserve+hp+green
    prob,fit = nth_activation(casts,need,d,.5) if need else (0.,0.)
    return dict(early_heal=early*.03,shields=small*.04,big_heal=big*.07,cheap_heal=white*.05,
        uncertain_heal=uncertain*.08,extra_heal=extra*.025,headroom=clamp(levels,0.,12.)*.02,
        gate_hp=clamp((4-levels)/6)*.15,spare_strength=max(0,levels-3)*.015,
        spare_gold=extra*.02*clamp((reserve+small+green+1)/5),cover=sqrt(variance)*.04,green_hp=green*.03,
        cast_fit=overlap,cast_reach=reach,cast_boost=boost,cast_accel=advance,cast_early=sustained,
        preparation=chains,cast_chance=prob*.25,cast_overlap=fit*.25,
        pre_race=launch,finish_power=closing,need_lead=gated,ready_early=position,move_early=motion,
        usable=power,secure_lead=position*gated,secure_position=position*competitive,catalyst=launch*gated,
        stable_speed=reliable,pace_fill=progress,late_roll=aligned,usable_kick=max(0,power-.35),
        variation=variation,gain_pack=unseen,track_slope=hill,track_late=last,track_mid=mid,
        track_corner=corner,track_straight=straight,track_passing=passes,steady_stats=stat*.025)


def coefficients(ctx, owned, risk='balanced', shape='mixed', direction=None):
    """Compose the selected priority once. No additional races per candidate."""
    from advisor_solo_rank import BLOCKS, RELIABLE, UPSIDE, SHAPE
    if direction is None:
        direction = {'mixed':0.,'front':.65,'late':-.65}[shape]
    tail,amount = {'balanced':({},0.),'upside':(UPSIDE,.56),'reliable':(RELIABLE,.27)}[risk]
    result = defaultdict(float)
    for name,scale in conditions(ctx,owned).items():
        if scale:
            for key,value in BLOCKS[name].items():
                result[key] += scale*value
            for key,value in tail.get(name,{}).items():
                result[key] += amount*scale*value
            if direction:
                for key,value in SHAPE.get(name,{}).items():
                    result[key] += direction*scale*value
    return dict(result)


def utility(summary, pack, risk, terms, weights):
    """Internal ordering only. Never label a predicted utility as a time or WR."""
    mean = summary['mean']
    score = -mean
    if pack!='alone':
        score = sum(terms.get(key,0.)*w for key,w in weights.items())
    return score+preference(summary,pack,risk)


def preference(summary,pack,risk):
    # Every time/exhaustion coefficient has one sign. Neither a worse mean
    # nor increasing the slow tail can improve a high-roll score.
    # The pack ranker already includes the selected priority. Solo only
    # has no predictions, so use the observed distribution directly.
    if pack!='alone':
        return 0.
    if risk=='reliable':
        return -.92*summary['slow']-.55*summary['empty']
    if risk=='upside':
        return -1.12*summary['fast']
    return 0.


# Explain the actual decision by adding the signed differences in the same
# terms the ranker used. A group can help even if one of its terms hurts.
DRIVERS = {
    'traffic': 'contact_width rank_limited early_traffic late_traffic pack_only rare_solo close_value '
               'traffic contact bonus near passby follow chased crowd flow drafting lost flank competitive '
               'unseen qualification conditional pressure total_adjust total_bonus variation gain_pack move_early',
    'stamina': 'energy heal healing heard need hp spare_hp pure_solo mixed_hp heal_speed late_health sustain '
               'missing surplus back backup heals spare safe surplus_hp pure fully_healed no_heal shape early_heal '
               'shields big_heal cheap_heal uncertain_heal extra_heal headroom gate_hp spare_strength spare_gold cover green_hp',
    'position': 'opening_value start_kick front_value opening lead start starts lead_get head jump delay gated deep morning blocked_speed positioning '
                'burst first target pass_front ready headed lead_only start_win competitive_max pre_race '
                'need_lead ready_early secure_lead secure_position catalyst velocity_gated',
    'timing': 'slope_speed entry_speed continued_speed time_gate_speed instant_speed home_speed spurt_speed '
              'link_speed reach_speed last_speed precise_speed middle_value early_value late_value timed_value '
              'late end movement straight corners mid close accel velocity closing switch lottery accelfit '
              'window_power backloaded timing power2 velocity_power late_power finish_power usable stable_speed '
              'pace_fill late_roll usable_kick track_slope track_late track_mid track_corner track_straight track_passing',
    'triggers': 'random_value rare_pack start_condition chain_start chain_mid chain_late chain_hp chain_active chain_risk '
                'chance fit lock start_trigger heal_active middle_active cast_fit cast_reach cast_boost '
                'cast_accel cast_early preparation cast_chance cast_overlap',
    'stats': 'passive wit guts power wits green passive_speed p_speed statcount steady_stats',
    'progress': 'split0 split1 split2 split3',
    'slow': 'slow empty',
    'fast': 'fast',
    'mean': 'mean',
    'solo': 'solo solo_anchor fake_win',
}
DRIVER = {k:group for group,names in DRIVERS.items() for k in names.split()}


def contributions(summary,pack,risk,terms,weights):
    """Internal score by factor. Only descriptive labels go to the client."""
    result = defaultdict(float)
    if pack=='alone':
        result['mean'] = -summary['mean']
    else:
        for key,w in weights.items():
            group = 'stamina' if key.startswith('reserve_') else DRIVER.get(key,'kit')
            result[group] += w*terms.get(key,0.)
    if risk!='balanced' and pack=='alone':
        result['slow' if risk=='reliable' else 'fast'] += preference(summary,pack,risk)
    return result


def reasons(winner,other):
    delta = {key:winner.get(key,0.)-other.get(key,0.) for key in set(winner)|set(other)}
    return [name for name in sorted(delta,key=lambda k:(-delta[k],k)) if delta[name]>.0002][:2]
