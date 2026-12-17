"""Bounded Advisor requests to the pinned worker. No frames or replay telemetry."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from random import Random

from advisor_settings import strategy
from sandbox_popularity import static_checks, eligible, popularity_context
from sandbox_popularity import BonusCache, attributes, judge, standardize, rank_judges
from advisor_trials import TrialAwards, performance
from globalsim_bridge.runtime import _canonical, _run_worker, _WorkerFailure
from globalsim_bridge.worker_pool import WorkerPool
from globalsim_bridge.skill_catalog import (
    GRANDMASTERS_SOURCE, GRANDMASTERS_HP_SOURCES, GRANDMASTERS_RUSH_SOURCES, GRANDMASTERS_TIER_SOURCES, GRANDMASTERS_ROSTER_SOURCE, GRANDMASTERS_ACCELERATED_SOURCES,
    GRANDMASTERS_MARGIN_SOURCES, GRANDMASTERS_DRAW_SOURCE, GRANDMASTERS_OBSERVATIONS_SOURCE,
    GRANDMASTERS_OBSERVER_SOURCE,
)
from sandbox_inputs import build, integer, race_aptitudes, prepare
from globalsim_bridge.adapter import STYLE


def field_draws(seed,count,mood,random_mood):
    """Same gate shuffle as sandbox. One independent mood stream per field."""
    gates = list(range(1,count+1))
    Random(seed ^ 0x67617465).shuffle(gates)
    if random_mood:
        rng = Random((seed << 32) | 0x6D6F6F64)
        moods = [rng.randrange(1,6) for _ in gates]
    else:
        moods = [mood]*count
    return dict(gates=gates, moods=moods)


def team_ids(count,params):
    if count!=12:
        return (1,1,1,2,2,2,3,3,3)
    # Practice runners fill vacant friendly slots after the real rival trio.
    n = 1+len(params['allies']) if params['field'] else 3
    return (1,)*n+(2,2,2)+(1,)*(3-n)+(0,3,4,5,6,7)


def outcome(raw, task, params, definitions, rates, metric):
    focal, others, _, _ = task
    order = raw['results']
    if sorted(order)!=list(range(len(others)+1)):
        raise ValueError('Incomplete race. No partial comparison was saved.')
    active = set(raw['activated'])
    parts = {}
    goal = params['goal']
    value = metric(goal,order,active,focal['uma']['skills'],definitions,rates)
    if goal=='trials':
        parts = performance(raw['start'],raw['phases'],raw['rush'],raw['penalty'])
        parts['skills'] = value
        value = sum(parts.values())
    else:
        parts = dict(seconds=raw['time'],spurt=raw['spurt'],ally=min(order[1:3]))
        if 'finishHp' in raw:
            parts['finishHp'] = raw['finishHp']
    rivals = []
    if params['field']:
        # Count an opposing composition at most once per race, even when
        # both other teams are identical. Wins are for the whole race.
        start = len(params['allies'])
        for j in range(1 if goal in ('trials','loh') else 2):
            rivals.append(tuple(sorted(strategy(p) for p in others[start+3*j:start+3*j+3])))
    return team_ids(len(order),params)[order.index(0)]==1,order[0],active,raw['empty'],value,parts,set(rivals)


class Templates:
    """Validated immutable runner records for the currently loaded snapshot."""
    def __init__(self,refs,compact_only=False):
        self.refs = refs
        self.compact_only = compact_only
        self.popular = {int(k) for k,v in refs.skill_data.items() if any(
            'popularity' in ((a.get('condition') or '')+(a.get('precondition') or '')) for a in v.get('alternatives',[]))}
        self.templates = {}
        self.skill_entries = {}

    def load(self,teams,settings,*,encode=True):
        # A snapshot is immutable and private to the Advisor. Intern the
        # simple ID/level records only after the entire build is validated.
        skills = {}
        for team in teams:
            for p in team:
                if encode:
                    self.template(p,settings)
                else:
                    # Simulator draws use the validated builds directly. Avoid
                    # compiling a native Advisor packet for every unpicked Uma.
                    uma,_,_ = self.validate(p,settings)
                    for skill in uma['skills']:
                        sid = skill['id']
                        if not self.refs.skill_data.get(str(sid)):
                            raise ValueError(f'Skill {sid} is unavailable in the selected simulator.')
                entries = p['uma']['skills']
                for i,row in enumerate(entries):
                    if len(row)==2:
                        entries[i] = skills.setdefault((row['id'],row['level']),row)
        return self

    def validate(self,participant,settings):
        uma = build(participant['uma'])
        strategy = integer(participant['strategy'],'Strategy',1,5)
        grades = race_aptitudes(participant,self.refs.course_data[str(settings['courseId'])])
        if any(grades[k] not in tuple('GFEDCBAS') for k in ('distance','surface','strategyAptitude')):
            raise ValueError('Invalid opponent aptitudes.')
        return uma,strategy,grades

    def template(self,participant,settings):
        # Keep the original object alive for the lifetime of its cache key.
        # All TT races in a category share the same distance/surface grades.
        key = id(participant)
        cached = self.templates.get(key)
        if cached is None:
            # A large field can contain thousands of runners. Validate each
            # build once and serialize just its race inputs, without cloning
            # the sandbox settings or running one disposable draw per owner.
            uma,strategy,grades = self.validate(participant,settings)
            row = dict(uma['stats'],strategy=STYLE[strategy][0],teamRank=0,charaId=uma['charaId'],
                       fans=uma['fans'],careerWins=uma['careerWins'],distanceAptitude=grades['distance'],
                       surfaceAptitude=grades['surface'],strategyAptitude=grades['strategyAptitude'])
            entries = []
            needs_ranks = False
            for skill in uma['skills']:
                sid = skill['id']
                token = (sid,skill['level'])
                entry = self.skill_entries.get(token)
                if entry is None:
                    definition = self.refs.skill_data.get(str(sid))
                    if not definition:
                        raise ValueError(f'Skill {sid} is unavailable in the selected simulator.')
                    unique = definition.get('rarity') in (3,4,5)
                    entry = (_canonical(dict(skillId=str(sid),isUnique=unique,level=skill['level'] if unique else 1)),
                             (b'[%d,%d]'%(sid,skill['level'])) if unique else str(sid).encode())
                    self.skill_entries[token] = entry
                needs_ranks |= sid in self.popular
                entries.append(entry)
            compact = [row[k] for k in ('speed','stamina','power','guts','wisdom','strategy','charaId','fans',
                        'careerWins','distanceAptitude','surfaceAptitude','strategyAptitude')]
            expanded = None if self.compact_only else _canonical(row)[:-1]+b',"skills":['+b','.join(x[0] for x in entries)+b']'
            cached = (participant,expanded,needs_ranks,
                      _canonical(compact)[:-1]+b',['+b','.join(x[1] for x in entries)+b']')
            self.templates[key] = cached
        return cached


class PopularityTable:
    """Precompute eligibility masks without evaluating a runner or lottery.

    One bit for each (base style, gate) combination. Terms unrelated to
    those two coordinates are constant across an entire course header.
    """
    def __init__(self, skills):
        cache = BonusCache(skills)
        self.conditions = {}
        self.rows = []
        self.tables = []
        self.bonuses = [[sid,0,[(j,v,bool(lot)) for j,v,lot in rows]]
                        for sid,rows in cache.fixed.items()]
        for sid,(_,tests,rows,_) in cache.dynamic.items():
            groups = tuple((static_checks(a),static_checks(b)) for a,b in tests)
            if groups not in self.conditions:
                names = {name for pair in groups for part in pair for clause in part for name,_,_ in clause}
                self.conditions[groups] = 1+len(self.rows)
                self.rows.append((tests,tuple(sorted(names-{'running_style','post_number'})),
                                  'running_style' in names,'post_number' in names,{}))
            self.bonuses.append([sid,self.conditions[groups],[(j,v,bool(lot)) for j,v,lot in rows]])

    def course(self, setup, course):
        context = popularity_context(setup,course,1,1)
        table = [(1<<48)-1]
        for tests,keys,style,post,cache in self.rows:
            key = tuple(context[k] for k in keys)
            mask = cache.get(key)
            if mask is None:
                mask = 0
                for s in range(4 if style else 1):
                    context['running_style'] = s+1
                    for g in range(12 if post else 1):
                        context['post_number'] = g+1
                        if any(eligible(a, context) and eligible(b, context) for a,b in tests):
                            mask |= (1 if post else 4095) << (12*s+g)
                if not style:
                    mask *= (1 << 36) + (1 << 24) + (1 << 12) + 1
                cache[key] = mask
            table.append(mask)
        self.tables.append(table)

    def packet(self):
        return _canonical(dict(bonuses=self.bonuses,courses=self.tables))


class Popularity:
    """A paired lineup shares the eight or eleven non-focal judges."""
    def __init__(self,refs):
        self.refs = refs
        self.static = None
        self.lineup = None
        self.ranks = {}
        self.known = {}

    def places(self,focal,others,settings,draws):
        moods,gates = draws['moods'],draws['gates']
        course = self.refs.course_data[str(settings['courseId'])]
        meta = self.refs.metadata
        skills = meta.get('popularitySkills',meta.get('skills',{}))
        if self.static is None:
            self.static = BonusCache(skills)
        context = tuple(sorted(settings.items()))
        def adjusted(p,i):
            # The branches read the static settings, running style and gate.
            # Exclude speed, wisdom, mood etc. from the shared branch cache.
            key = context,p['strategy'],gates[i]
            # Only the friendly runners recur on thousands of independent fields.
            token = id(p), key, moods[i]
            if i < 3:
                cached = self.known.get(token)
                if cached is not None and cached[0] is p:
                    return cached[1]
            result = attributes(p,settings,course,skills,moods[i],gates[i],race_aptitudes,self.static)
            if i < 3:
                self.known[token] = p,result
            return result
        raw = focal['uma']['stats']
        key = raw['guts'],raw['wisdom'],context
        if (not self.lineup or self.lineup[0] is not others or self.lineup[1] is not draws
                or self.lineup[2]!=key):
            guts = standardize([raw['guts'],*(p['uma']['stats']['guts'] for p in others)])
            wisdom = standardize([raw['wisdom'],*(p['uma']['stats']['wisdom'] for p in others)])
            judges = [judge(adjusted(p,i),guts[i],wisdom[i]) for i,p in enumerate(others,1)]
            self.lineup = others,draws,key,guts[0],wisdom[0],judges
            self.ranks.clear()
        _,_,_,guts,wisdom,judges = self.lineup
        # The omission control uses the actual purchase list for popularity,
        # even when the engine consumes the treatment's initial lottery draws.
        stats = adjusted(focal,0)
        if stats not in self.ranks:
            self.ranks[stats] = rank_judges([judge(stats,guts,wisdom),*judges],gates)
        return self.ranks[stats]


def tier_schedule(union, entries, metadata, definitions):
    """Give mutually exclusive upgrades one trigger window and one Wit draw.

    The game catalog establishes the family. The engine's own definitions
    determine whether both tiers use exactly the same lottery. Effects and
    durations are deliberately left to the equipped skill.
    """
    slots = {}
    for sid in union:
        key = str(sid)
        group = metadata.get(key,{}).get('groupId')
        skill = definitions.get(key,{})
        checks = tuple((a.get('precondition',''),a.get('condition',''))
                       for a in skill.get('alternatives',()))
        tag = (group,skill.get('wisdomCheck'),checks) if group and checks else sid
        slots.setdefault(tag,[]).append(sid)
    if len(slots)==len(union):
        return union
    # Never merge skills that can be equipped together, even if an older
    # master places them in the same group. Fall back to the flat schedule.
    families = [set(slot) for slot in slots.values() if len(slot)>1]
    for runner in entries:
        active = {s['id'] for s in runner['uma']['skills']}
        if any(len(family & active)>1 for family in families):
            return union
    return [slot if len(slot)>1 else slot[0] for slot in slots.values()]


class Races:
    """Prepare one batch while the native pool evaluates the preceding batch."""
    def __init__(self,runtime,refs,params,rates,metric,update,templates=None,*,tier_metadata=None):
        self.pool = WorkerPool()
        self.runtime = replace(runtime,worker_pool=self.pool,decode_frames=False)
        self.refs,self.params,self.rates,self.metric,self.update = refs,params,rates,metric,update
        self.io = ThreadPoolExecutor(1,thread_name_prefix='advisor-batches')
        self.threads = min(24,max(1,os.cpu_count() or 2))
        self.catalog = _canonical(refs.skill_data)
        self.popularity = Popularity(refs)
        self.pilot = None
        self.rolls = None
        self.loaded = templates
        mechanics = (runtime.skill_catalog or {}).get('mechanicsSource')
        self.opponents = None
        self.report_hp = mechanics in GRANDMASTERS_HP_SOURCES and params.get('goal') in ('solo','team')
        self.can_observe = mechanics in (*GRANDMASTERS_MARGIN_SOURCES, GRANDMASTERS_DRAW_SOURCE, GRANDMASTERS_OBSERVATIONS_SOURCE, GRANDMASTERS_OBSERVER_SOURCE)
        self.accelerate = mechanics in GRANDMASTERS_ACCELERATED_SOURCES
        self.compact = self.accelerate or mechanics == GRANDMASTERS_ROSTER_SOURCE
        count = params.get('budget',0) if params.get('optimize') else params.get('raceCount',0)
        self.large = bool(self.accelerate and count>=5500)
        self.fast = self.large and params.get('goal') in ('solo','team')
        self.aligned = self.fast and mechanics in (*GRANDMASTERS_MARGIN_SOURCES, GRANDMASTERS_DRAW_SOURCE)
        self.tier_draws = self.aligned and mechanics in GRANDMASTERS_TIER_SOURCES
        self.report_rush = self.fast and mechanics in GRANDMASTERS_RUSH_SOURCES and params.get('rematch') is True
        self.report_windows = self.fast and mechanics == GRANDMASTERS_SOURCE
        self.spurt_watch = ()
        self.tier_metadata = tier_metadata
        self.margins = self.fast and mechanics in GRANDMASTERS_MARGIN_SOURCES
        self.inventory = Templates(refs,self.large)
        self.table = None
        if self.large:
            self.table = PopularityTable(refs.metadata.get('popularitySkills',refs.metadata.get('skills',{})))
        self.recovering = False
        self.gpu_ready = None
        self.cpu_rate = self.mixed_rate = 0
        self.prefer_cpu = False
        self.host_hint = None
        self.on_recovery = None
        self.counts = dict(gpu=0,cpu=0,reference=0)
        if self.large:
            # A sweep is large enough to amortize a kernel launch. On
            # older machines the Rust fallback can still need several minutes.
            self.runtime = replace(self.runtime,max_input_bytes=64*1024*1024,
                                   timeout_seconds=max(300,self.runtime.timeout_seconds))
        self.dictionary = None
        self.courses = {}
        self.headers = {}
        self.course_ids = {}
        self.teams = {}
        self.tails = {}
        self.places = [str(i).encode()+(b']' if self.large else b'}') for i in range(13)]
        self.draw = None
        self.field_cache = None

    def template(self,participant,settings):
        if self.loaded:
            ready = self.loaded.templates.get(id(participant))
            # Small checks and previous worker formats can still request
            # expanded records. Build those lazily for just the runners used.
            if ready is not None and ready[0] is participant and (self.large or ready[1] is not None):
                return ready
        return self.inventory.template(participant,settings)

    def matched(self, entries):
        """Hold trigger and Wit slots stable across the compared inventories."""
        if not self.aligned or len(entries)<2:
            return entries
        union = sorted({skill['id'] for p in entries for skill in p['uma']['skills']})
        if not union or len(union)>192:
            return entries
        if getattr(self,'tier_draws',False) and self.tier_metadata:
            union = tier_schedule(union,entries,self.tier_metadata,self.refs.skill_data)
        rolls = _canonical(union)
        return [dict(p, _rolls=rolls, _draws=p) for p in entries]

    def omission(self, row, target):
        # Compact controls can reference the original skill inventory
        # for every purpose except the award of the omitted purchase.
        return {'_draws':row,'_omit':target}

    def participant(self, row):
        if self.dictionary is None:
            return row
        token = self.dictionary.get(row)
        if token is None:
            token = str(len(self.dictionary)).encode()
            self.dictionary[row] = token
        return token

    def tail(self,layout,team,gate,mood):
        key = team,gate,mood
        s = self.tails.get(key)
        if s is None:
            self.tails[key] = s = layout%(team,gate-1,mood-3)
        return s

    def encode(self,task):
        focal,others,seed,settings = task
        settings = settings or self.params['course']
        wire = focal.get('_draws',focal)
        # Consecutive variants share the exact same rival objects and draw.
        # Only the focal inventory and any affected popularity ranks vary.
        first = self.template(wire,settings)
        count = len(others)+1
        if self.fast and settings != self.params['course']:
            raise ValueError('A CM batch requires one set of race conditions.')
        # A shuffled joint weather/going schedule repeatedly hands us
        # the very same immutable conditions. Intern each header once.
        row = self.headers.get(id(settings))
        if row is None:
            header_key = None if self.fast else tuple(sorted(settings.items()))
            self.headers[id(settings)] = settings,header_key
        else:
            header_key = row[1]
        if header_key not in self.courses:
            spec,_ = prepare(dict(**settings,participants=[],count=1,shuffleGates=False,seed=1),self.refs)
            for key in ('seed','horses','skillData','dataSignature'):
                spec.pop(key,None)
            spec.update(decisionTrace=False,traceConservePower=False,retainAllFrames=False)
            if self.large:
                spec['advisorCompact'] = True
                self.table.course(settings,self.refs.course_data[str(settings['courseId'])])
            self.course_ids[header_key] = str(len(self.courses)).encode()
            self.courses[header_key] = _canonical(spec)[:-1]
            if self.fast:
                self.header = self.courses[header_key]+b'}'
        if not self.draw or self.draw[0]!=seed or self.draw[1] is not others:
            rivals = [self.template(p,settings) for p in others]
            draws = field_draws(seed,count,self.params['mood'],self.params['randomMood'])
            teams = self.teams.get(count)
            if teams is None:
                teams = self.teams[count] = team_ids(count,self.params)
            layout = b',%d,%d,%d,' if self.large else b',"teamId":%d,"gateIndex":%d,"mood":%d,"popularity":'
            suffix = [self.tail(layout,team,gate,mood) for team,gate,mood in zip(teams,draws['gates'],draws['moods'])]
            self.draw = seed,others,draws,suffix,rivals,any(v[2] for v in rivals)
            self.field_cache = None
        _,_,draws,suffix,rivals,needs_ranks = self.draw
        # Only a popularity predicate can read these ranks. Preserve the
        # sandbox formula, including gate tie-breaking, whenever relevant.
        end = b']' if self.large else b'}'
        field = 3 if self.large else 1
        ranked = first[2] or needs_ranks
        # A zero in the focal popularity slot delegates the whole ranking
        # to the worker. The control and treatment share all other inputs.
        if ranked and not self.large:
            positions = self.popularity.places(focal,others,settings,draws)
            entries = [first,*rivals]
            runners = b','.join(self.participant(v[field]+tail+str(rank).encode()+end) for v,tail,rank in zip(entries,suffix,positions))
        else:
            if self.field_cache is None:
                seats = self.places
                self.field_cache = b','+b','.join(self.participant(v[field]+suffix[j]+seats[j+1])
                                                   for j,v in enumerate(rivals,1))
            runners = self.participant(first[field]+suffix[0]+(b'0' if ranked else b'1')+end)+self.field_cache
        if self.large:
            course = b'' if self.fast else b','+self.course_ids[header_key]
            slot = b'null'
            if '_omit' in focal:
                slot = b'"%d"'%focal['_omit']
            elif '_rolls' in focal:
                if not self.aligned or self.rolls is not None and self.rolls!=focal['_rolls']:
                    raise ValueError('A CM batch can align one group of purchases.')
                self.rolls = focal['_rolls']
                slot = b'true'
            return b'[%d,'%seed+slot+b','+runners+course+b']'
        omit = b',"omitPurchase":"%d"'%focal['_omit'] if '_omit' in focal else b''
        return self.courses[header_key]+omit+b',"seed":%d,"horses":['%seed+runners+b']}'

    def packets(self, tasks):
        # Reset the dictionary on every packet and re-index on a size split.
        # The pilot can be prepared before the finalists are known.
        def pack(chunk):
            if self.runtime.cancel_event is not None and self.runtime.cancel_event.is_set():
                raise InterruptedError()
            prefix = b''
            self.rolls = None
            if self.pilot is not None:
                prefix, self.dictionary, base, self.rolls = self.pilot
                self.pilot = None
                prefix += b','
            else:
                self.dictionary = {} if self.compact else None
            self.field_cache = None
            rows = prefix + b','.join(self.encode(task) for task in chunk)
            if prefix:
                chunk = base + chunk
            people = (b',"advisorParticipants":[' + b','.join(self.dictionary) + b']'
                      if self.dictionary else b'')
            options = b'"advisorFinishHp":true,' if self.report_hp else b''
            if self.spurt_watch:
                options += b'"advisorSpurtWatch":'+_canonical(self.spurt_watch)+b','
            if self.accelerate:
                options += b'"accelerate":true,'
                if self.host_hint is not None and len(chunk)>=5500:
                    options += b'"advisorHostHint":%.6f,' % self.host_hint
            if self.opponents:
                options += self.opponents.packet(chunk)
            if self.large:
                options += b'"advisorPopularity":'+self.table.packet()+b','
            if self.fast:
                summary = b'"rematch"' if self.report_rush else b'true'
                options += b'"advisorSummary":'+summary+b',"advisorCourse":' + self.header + b','
                if self.rolls is not None:
                    options += b'"advisorRolls":'+self.rolls+b','
                    if self.margins and self.opponents:
                        options += b'"advisorMargins":true,'
            elif self.large:
                options += b'"advisorSummary":"points","advisorCourse":['+b','.join(v+b'}' for v in self.courses.values())+b'],'
            payload = (b'{' + options + b'"threads":%d,"advisorRaces":[' % self.threads
                       + rows + b']' + people + b',"skillData":' + self.catalog + b'}\n')
            if len(payload) <= self.runtime.max_input_bytes and len(chunk)<=40960:
                yield payload, chunk
            elif len(chunk) == 1:
                raise ValueError('Race exceeds simulator input limit.')
            else:
                half = len(chunk)//2
                yield from pack(chunk[:half])
                yield from pack(chunk[half:])

        chunk = []
        capacity = 40960 if self.large else min(384,self.threads*16)
        if self.large and self.pilot is None and len(tasks)>capacity:
            # A full-field manual comparison may span several requests.
            # Balance them so the last part can still use the GPU.
            parts = (len(tasks)+capacity-1)//capacity
            capacity = (len(tasks)+parts-1)//parts
        for task in tasks:
            if self.runtime.cancel_event is not None and self.runtime.cancel_event.is_set():
                raise InterruptedError()
            chunk.append(task)
            if len(chunk) >= capacity:
                yield from pack(chunk)
                chunk = []
        if chunk:
            yield from pack(chunk)

    def prime(self, tasks, prior=None):
        """Overlap the fixed paired experiments with the initial CPU screen."""
        if not tasks:
            return prior
        if prior is None:
            self.dictionary = {}
            prefix,base,self.rolls = b'', [], None
        else:
            prefix,self.dictionary,base,self.rolls = prior
            prefix += b','
        self.field_cache = None
        def encode():
            for i,task in enumerate(tasks):
                if i%128==0 and self.runtime.cancel_event is not None and self.runtime.cancel_event.is_set():
                    raise InterruptedError()
                yield self.encode(task)
        return prefix+b','.join(encode()), self.dictionary, base+list(tasks), self.rolls

    def observe_speed(self,result,count):
        # Only compare substantial packets on the same fixed course in
        # this job. Small launches and mixed TT schedules distort rates.
        if not self.fast or count<1500 or len(result)<2 or result[1]<=0:
            return
        row,elapsed = result[:2]
        if row.get('reference')!=0 or not row.get('gpuReady'):
            return
        if row.get('accelerated',0)>0:
            self.mixed_rate = count/elapsed
        elif count<5500:
            self.cpu_rate = count/elapsed
        if self.mixed_rate and self.cpu_rate>1.5*self.mixed_rate:
            self.prefer_cpu = True

    def _request(self, payload, count):
        """Retry a timed-out accelerator once, on a new pinned CPU worker.

        The pool retires a stalled process before raising. Preserve the job
        bytes and the complete field schedule, including seeds. A CPU-only
        worker keeps the normal long deadline. Never retry a cancellation,
        invalid output or authentication failure.
        """
        if self.prefer_cpu and not self.recovering:
            return _run_worker(self.runtime, b'{"advisorCpuOnly":true,' + payload[1:])
        if not self.large or self.gpu_ready is False and not self.recovering:
            return _run_worker(self.runtime, payload)
        if not self.recovering:
            # Allow for context startup on a first small screen. A large
            # standalone comparison may be running entirely on an older CPU.
            seconds = 12 if count < 5500 else 18 if self.gpu_ready else 36
            try:
                result = _run_worker(replace(self.runtime, timeout_seconds=seconds), payload)
                self.gpu_ready = result[0].get('gpuReady')
                self.observe_speed(result,count)
                return result
            except _WorkerFailure as failure:
                if failure.code != 'TIMEOUT':
                    raise
        if self.runtime.cancel_event is not None and self.runtime.cancel_event.is_set():
            raise InterruptedError()
        if not self.recovering:
            self.recovering = True
            if self.on_recovery:
                self.on_recovery()
        return _run_worker(self.runtime, b'{"advisorCpuOnly":true,' + payload[1:])

    def submit(self, tasks, prefix=None):
        self.pilot = prefix
        pending = []
        for payload,chunk in self.packets(tasks):
            if not pending:
                self.pool.sent.clear()
            future = self.io.submit(self._request,payload,len(chunk))
            pending.append((future,chunk))
            if len(pending)==1:
                # Give the I/O threads the GIL to flush the complete packet
                # before starting the next CPU-bound design pass. Never wait
                # for the simulations or a previous packet to finish here.
                if not self.pool.sent.is_set():
                    self.pool.sent.wait(.08)
        return pending

    def consume(self, future, chunk):
        reply = future.result()[0]
        if 'error' in reply or len(reply.get('advisorResults',[])) != len(chunk):
            raise ValueError('Incomplete batch. Update the simulator and reload the Advisor.')
        if self.accelerate:
            gpu, reference = reply.get('accelerated'), reply.get('reference')
            if (type(gpu)!=int or type(reference)!=int or min(gpu,reference)<0 or gpu+reference>len(chunk)):
                raise ValueError('Invalid simulator result counts.')
            hint = reply.get('advisorNextHint')
            if gpu and type(hint) in (float,int) and -.5<=hint<=.75:
                self.host_hint = hint
            self.counts['gpu'] += gpu
            self.counts['cpu'] += len(chunk)-gpu-reference
            self.counts['reference'] += reference
        if self.opponents:
            self.opponents.consume(reply,chunk)
        health = reply.get('advisorFinishHp')
        if health is not None and (not isinstance(health,list) or len(health)!=len(chunk)
                or any(type(v) is not int or not 0<=v<=10000 for v in health)):
            raise ValueError('Invalid finish HP readings.')
        ranks = reply.get('advisorSpurtRanks')
        if ranks is not None and (not self.spurt_watch or not isinstance(ranks,list) or len(ranks)!=len(chunk)
                or any(v is not None and (type(v) is not int or not 0<=v<1<<(9+2*len(self.spurt_watch))) for v in ranks)):
            raise ValueError('Invalid last-spurt readings.')
        for i,(raw,task) in enumerate(zip(reply['advisorResults'],chunk)):
            self.update()
            yield raw,task,health[i] if health is not None else None,ranks[i] if ranks is not None else None

    def full(self, packet):
        for raw, task, hp, _ in self.consume(*packet):
            if hp is not None:
                raw['finishHp'] = hp
            yield outcome(raw, task, self.params, self.refs.skill_data, self.rates, self.metric)

    def points(self, pending, left):
        """Keep the adjudicated finish places, winning slot and award events.
        Practice teammates can follow the real trio in Team Trials."""
        trials = self.params['goal']=='trials'
        awards = TrialAwards(self.refs.skill_data,self.rates) if trials else None
        teams = team_ids(12,self.params)
        start = len(self.params['allies'])
        last = None
        rivals = ()
        for future,chunk in pending:
            for raw,(focal,others,_,_),_,_ in self.consume(future,chunk):
                place,a,b,winner,ids,seconds,flags,delay,phases,rush,penalty = raw
                if (not 0<=place<12 or not 0<=a<12 or not 0<=b<12 or not 0<=winner<12
                        or place==a or a==b or place==b or not 0<seconds<=401 or flags not in range(4)
                        or (place==0)!=(winner==0) or (a==0)!=(winner==1) or (b==0)!=(winner==2)
                        or phases not in range(32) or rush<0 or penalty<0):
                    raise ValueError('Incomplete race. No partial comparison was saved.')
                # During paired omission tests only membership is queried.
                # The final report counts each active skill once per race.
                active = ids if left else set(ids)
                if trials:
                    parts = performance(delay,phases,rush,penalty)
                    skills = focal.get('_draws',focal)['uma']['skills']
                    parts['skills'] = awards.score(skills,active,focal.get('_omit'))
                    value = sum(parts.values())
                else:
                    value = self.metric('loh',(place,a,b),active,None,None)
                    parts = dict(seconds=seconds,spurt=bool(flags&2),ally=min(a,b))
                if left==0 and self.params['field'] and last is not others:
                    last = others
                    rivals = (tuple(sorted(strategy(q) for q in others[start:start+3])),)
                if left:
                    left -= 1
                yield teams[winner]==1,place,active,bool(flags&1),value,parts,rivals

    def resolve(self, pending, pilot=None, *, final=False):
        """Paired training and final rows can span arbitrary packet boundaries."""
        if final:
            # Last packet of the optimization. Release native resources
            # while Python decodes the finals. One executor guarantees the
            # close cannot run before the final request has returned.
            self.io.submit(self.pool.close)
        if not self.large:
            # A small submitted panel returns full result objects. Only large
            # Trials / League requests use the compact points array.
            for packet in pending:
                yield from self.full(packet)
            return
        if not self.fast:
            yield from self.points(pending,pilot)
            return
        left = pilot
        last = None
        goal = self.params['goal']
        rivals = ()
        flags_allowed = range(8 if self.report_rush else 4)
        for future,chunk in pending:
            for raw,task,hp,window in self.consume(future,chunk):
                observed = len(raw)==7
                if observed:
                    place, ally, ids, seconds, flags, rival, partner = raw
                    if (not self.margins or not self.opponents or not -4010000<=rival<=4010000
                            or not -4010000<=partner<=4010000):
                        raise ValueError('Invalid finish margins.')
                else:
                    place, ally, ids, seconds, flags = raw
                if (not 0<=place<9 or not 0<=ally<9 or ally==place or flags not in flags_allowed
                        or not 0<seconds<=401):
                    raise ValueError('Incomplete race. No partial comparison was saved.')
                detail = {'ally':ally,'seconds':seconds,'spurt':bool(flags&2)}
                if window is not None:
                    detail['spurtRanks'] = window
                if hp is not None:
                    detail['finishHp'] = hp
                won = place==0 or ally==0
                value = int(place==0 if goal=='solo' else won)
                if left is None or left:
                    if left:
                        left -= 1
                    if observed:
                        detail.update(rival=rival*.0001,partner=partner*.0001)
                    yield won,place,ids,bool(flags&1),value,detail,()
                else:
                    others = task[1]
                    if others is not last:
                        last = others
                        if self.params['field']:
                            rivals = {tuple(sorted(strategy(q) for q in others[j:j+3])) for j in (2,5)}
                    # Repeated activations count once per skill per race.
                    if self.report_rush:
                        detail['rushed'] = bool(flags&4)
                    yield won,place,set(ids),bool(flags&1),value,detail,rivals

    def batch(self,tasks):
        if self.large:
            yield from self.resolve(self.submit(tasks),0)
            return
        pending = None
        for payload,chunk in self.packets(tasks):
            future = self.io.submit(_run_worker,self.runtime,payload)
            if pending:
                yield from self.full(pending)
            pending = future,chunk
        if pending:
            yield from self.full(pending)

    def close(self):
        self.io.shutdown(wait=True,cancel_futures=True)
        self.pool.close()
