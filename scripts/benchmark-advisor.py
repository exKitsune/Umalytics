"""Differential replay of private, bounded Advisor requests against an older worker.

No player rows, credentials or seed data are written to benchmark output.
Pass --full to compare every checkout field, including data scoring modes normally skip.
For aligned CM heats, pass the current worker twice to check mixed against CPU
execution. Use --ordinary-rolls to compare those purchases with a legacy worker.
"""
import argparse
import json
import subprocess
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'desktop'))
from sandbox_popularity import SPEED, ACCEL, GROUND, standardize, judge, rank_judges


def dump(value):
    return json.dumps(value, separators=(',', ':'), allow_nan=False).encode() + b'\n'


def runner(row):
    """Decode the packet-local compact record without altering skill order."""
    if isinstance(row, dict):
        return row
    fields = ('speed', 'stamina', 'power', 'guts', 'wisdom', 'strategy', 'charaId', 'fans',
              'careerWins', 'distanceAptitude', 'surfaceAptitude', 'strategyAptitude')
    skills = [dict(skillId=str(s[0]), isUnique=True, level=s[1]) if isinstance(s, list)
              else dict(skillId=str(s), isUnique=False, level=1) for s in row[12]]
    return dict(zip(fields, row[:12]), teamRank=0, skills=skills, teamId=row[13],
                gateIndex=row[14], mood=row[15], popularity=row[16])


def populate_ranks(horses, omitted, bonuses, masks):
    """Independent sandbox formula for compact rows carrying eligibility masks."""
    guts = standardize([p['guts'] for p in horses])
    wisdom = standardize([p['wisdom'] for p in horses])
    gates = [p['gateIndex']+1 for p in horses]
    judges = []
    for i,p in enumerate(horses):
        style = {'Nige':0,'Oonige':0,'Senkou':1,'Sasi':2,'Oikomi':3}[p['strategy']]
        bit = 1 << (style*12+p['gateIndex'])
        chance = max(.2, 1-90/max(1,p['wisdom']))
        bonus = [0.,0.,0.]
        for skill in p['skills']:
            if i == 0 and skill['skillId'] == omitted:
                continue
            index,rows = bonuses[int(skill['skillId'])]
            if masks[index]&bit:
                for j,value,lot in rows:
                    bonus[j] += value*(chance if lot else 1)
        mood = 1+p['mood']*.02
        speed = (p['speed']+bonus[0])*mood*SPEED[p['distanceAptitude']]
        stamina = (p['stamina']+bonus[1])*mood
        power = (p['power']+bonus[2])*mood*ACCEL[p['distanceAptitude']]*GROUND[p['surfaceAptitude']]
        judges.append(judge((speed,stamina,power),guts[i],wisdom[i]))
    return [dict(p,popularity=v) for p,v in zip(horses,rank_judges(judges,gates))]


def expanded_batches(request, limit=256):
    """Translate the same races to the pre-dictionary worker's size limit."""
    participants = [runner(p) for p in request.get('advisorParticipants', [])]
    head = request.get('advisorCourse', {})
    schedule = isinstance(head, list)
    jobs = request['advisorRaces']
    popularity = request.get('advisorPopularity', {})
    bonuses = {sid:(index,rows) for sid,index,rows in popularity.get('bonuses',[])}
    for offset in range(0, len(jobs), limit):
        group = []
        for race in jobs[offset:offset+limit]:
            if isinstance(race, list):
                if schedule:
                    row = dict(head[race[-1]], seed=race[0], horses=race[2:-1])
                else:
                    row = dict(head, seed=race[0], horses=race[2:])
                if race[1] is True:
                    raise ValueError('Aligned races cannot be expanded as omitted skill checks.')
                if race[1] is not None:
                    row['omitPurchase'] = race[1]
            else:
                row = dict(race)
            row.pop("advisorCompact", None)
            if participants:
                row['horses'] = [participants[i] for i in row['horses']]
            if row['horses'][0].get('popularity') == 0 and popularity:
                masks = popularity['courses'][race[-1] if schedule else 0]
                row['horses'] = populate_ranks(row['horses'],row.get('omitPurchase'),bonuses,masks)
            group.append(row)
        yield dict(threads=request['threads'], skillData=request['skillData'], advisorRaces=group)


def fold(row, mode=True):
    if mode == 'points':
        return [*row['results'][:3],row['results'].index(0),row['activated'],row['time'],
                int(row['empty'])+2*int(row['spurt']),row['start'],sum(1<<i for i in set(row['phases'])),
                row['rush'],row['penalty']]
    return [row['results'][0], min(row['results'][1:3]), row['activated'], row['time'],
            int(row['empty']) + 2*int(row['spurt'])]


def ordinary_rolls(obj):
    """Request ordinary rolls from both workers. Preserve real omissions."""
    obj.pop('advisorRolls',None)
    obj.pop('advisorMargins',None)
    for row in obj['advisorRaces']:
        if isinstance(row,list) and row[1] is True:
            row[1] = None


def compare(new, old, packets, full=False, ordinary=False):
    counts = [0,0]
    times = [0.,0.]
    total = mismatches = gpu = reference = aligned = 0

    def run(child, data, n, index):
        counts[index] += len(data)
        start = time.perf_counter()
        child.stdin.write(data)
        child.stdin.flush()
        raw = child.stdout.readline()
        times[index] += time.perf_counter()-start
        if not raw:
            raise RuntimeError(f'Worker {index} stopped after {total} races')
        result = json.loads(raw)
        if len(result.get('advisorResults', [])) != n:
            raise ValueError(f'Incomplete reply after {total} races from worker {index}')
        return result

    with (subprocess.Popen([str(new.resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as candidate,
          subprocess.Popen([str(old.resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as baseline):
        for line in packets:
            obj = json.loads(line)
            if ordinary:
                ordinary_rolls(obj)
            paired = 'advisorRolls' in obj or bool(obj.get('advisorMargins'))
            if paired and full:
                raise ValueError('Aligned requests need compact results. Use --ordinary-rolls for a full replay.')
            if full:
                obj.pop('advisorSummary', None)
            if full or ordinary:
                line = dump(obj)
            n = len(obj['advisorRaces'])
            reply = run(candidate, line, n, 0)
            gpu += reply.get('accelerated', 0)
            reference += reply.get('reference', n)
            expected = []
            if paired:
                # The reference must understand the same joint draw schedule.
                # Force CPU execution and compare all fields, including gaps.
                result = run(baseline, dump(dict(obj,advisorCpuOnly=True)), n, 1)
                expected = result['advisorResults']
                if reply.get('advisorObservations') != result.get('advisorObservations'):
                    raise ValueError('Opponent observations differ on the same schedule.')
                aligned += n
            else:
                for batch in expanded_batches(obj):
                    result = run(baseline, dump(batch), len(batch['advisorRaces']), 1)
                    expected.extend(result['advisorResults'])
                if obj.get('advisorSummary'):
                    expected = [fold(v,obj['advisorSummary']) for v in expected]
            for offset, (a,b) in enumerate(zip(reply['advisorResults'], expected, strict=True)):
                if a != b:
                    if mismatches < 5:
                        keys = ([k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)] if isinstance(a,dict)
                                else [k for k,x,y in zip((('place','ally1','ally2','winner','skills','time','flags','start','phases','rush','penalty') if len(a)==11 else ('place','ally','skills','time','flags','rival','partner')),a,b) if x!=y])
                        print('Race',total+offset,'differs in',keys,flush=True)
                    mismatches += 1
            total += n
        for process in (candidate,baseline):
            process.stdin.close()
            if process.wait(timeout=30):
                raise RuntimeError('Worker exited unsuccessfully')
    if not total:
        raise ValueError('No races to compare')
    print('Compared',total,'races.',mismatches,'differences.')
    if aligned:
        print('Compact CPU replay with the same skill draws for',aligned,'races.')
    if ordinary:
        print('Ordinary rolls on both workers. Screening schedules and margins disabled.')
    print('GPU',gpu,'Native CPU',total-gpu-reference,'Rust',reference)
    for name,t,size in zip(('Candidate','Baseline'),times,counts):
        print(name,round(t,3),'seconds in worker.',round(total/t),'races/s.',round(size/1e6,2),'MB in.')
    return mismatches


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ['candidate','baseline','packets']:
        cli.add_argument(name,type=Path)
    cli.add_argument('--full',action='store_true',help='Request every field in every batch')
    cli.add_argument('--ordinary-rolls',action='store_true',
                     help='Replay the same purchases without shared draws on both workers')
    options = cli.parse_args()
    with options.packets.open('rb') as requests:
        raise SystemExit(int(compare(options.candidate,options.baseline,requests,options.full,options.ordinary_rolls)>0))
