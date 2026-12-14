"""Generate paired training samples from locally cached CM teams, without user data."""
import argparse
import json
from pathlib import Path
import random
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'desktop'))
import advisor_batch
import advisor_field
import advisor_optimizer
import career_shops
from engine_skill_catalog import references
from service import Service


def sample_builds(teams, rng, style, slots, career, definitions, track, course):
    rng.shuffle(slots)
    count = 0
    def eligible(sid):
        return (str(sid) in career['skills'] and str(sid) in definitions
                and not advisor_field.mismatch(definitions[str(sid)],style,track,course))
    for j,k in slots:
        source = teams[j][k]
        offers = set(career_shops.PRACTICE_OFFERS+career_shops.STYLE_OFFERS[style-1])
        offers.update([200382,201611,202531,201571,200212,201661,202551])
        offers.update({3:[201102,201112],4:[201172,201182]}.get(track['distanceType'],[]))
        example = rng.choice(teams[rng.randrange(len(teams))])
        offers.update(x['id'] for x in example['uma']['skills'] if 200000<x['id']<300000)
        unique = [s for s in source['uma']['skills'] if 100000<=s['id']<200000]
        if len(unique)!=1:
            continue
        original = [s['id'] for s in source['uma']['skills'] if s not in unique]
        extra = [s for s in sorted(offers) if eligible(s)]
        rng.shuffle(extra)
        rng.shuffle(original)
        groups = {}
        for sid in extra[:9]+original+extra[9:]:
            if eligible(sid):
                groups.setdefault(career['skills'][str(sid)]['group'],sid)
        skills = list(groups.values())[:19]
        if len(skills)<12:
            continue
        row = dict(source,uma=dict(source['uma'],skills=unique+[dict(id=z,level=1) for z in sorted(skills)]))
        yield row,skills,j,teams[j][:k]+teams[j][k+1:]
        count += 1
        if count==18:
            break


def sample(runtime, refs, career, teams, event, course):
    track = refs.course_data[str(course['courseId'])]
    rng = random.Random(50788+event)
    params = dict(goal='solo',course=course,budget=40000,optimize=True,
                  field=True,allies=[None,None],mood=5,randomMood=False)
    pool = [[] for _ in range(4)]
    for j,team in enumerate(teams):
        for k,f in enumerate(team):
            if (not f.get('debuffer') and all(x['id']!=202051 for x in f['uma']['skills'])
                    and f['distance'] in ('A','S') and f['strategy'] in range(1,5)):
                pool[f['strategy']-1].append((j,k))
    races = advisor_batch.Races(runtime,refs,params,{},advisor_optimizer.metric,lambda:None)
    n = 80
    try:
        if not races.fast:
            raise ValueError('Install a GlobalSim bundle supporting paired Advisor omissions.')
        rows = []
        for style,slots in enumerate(pool,1):
            builds = list(sample_builds(teams,rng,style,slots,career,refs.skill_data,track,course))
            if not builds:
                raise ValueError('No usable sample for strategy '+str(style))
            tasks = []
            for row,skills,j,mates in builds:
                others = teams[:j]+teams[j+1:]
                variants = [row]+[races.omission(row,sid) for sid in skills]
                for ix in range(n):
                    draw = advisor_optimizer.draw_lineup(rng,others,mates,[],(),ix)
                    tasks.extend((v,*draw) for v in variants)
            results = iter(races.resolve(races.submit(tasks)))
            for row,skills,_,_ in builds:
                metrics = {sid:[0.]*6 for sid in skills}
                for _ in range(n):
                    full = next(results)
                    for sid in skills:
                        ctrl = next(results)
                        x = metrics[sid]
                        dt = max(-.5,min(.5,ctrl[5]['seconds']-full[5]['seconds']))
                        x[0] += sid in full[2]
                        x[1] += dt
                        x[2] += dt*dt
                        x[3] += full[4]-ctrl[4]
                        x[4] += ctrl[1]-full[1]
                        x[5] += int(full[0])-int(ctrl[0])
                rows.append([style,row['uma']['stats']['stamina'],n,metrics])
            if next(results,None) is not None:
                raise ValueError('Unexpected simulation count.')
            print(event,style,len(builds),len(tasks),flush=True)
        return dict(course=course,distance=track['distance'],rows=rows)
    finally:
        races.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,help='Desktop data directory with cached CM fields')
    parser.add_argument('output',type=Path,help='Destination for pastNN.json files')
    parser.add_argument('--events',nargs='+',type=int,default=list(range(17,23)))
    args = parser.parse_args()
    events = json.loads((ROOT/'src/sandbox/event-presets.json').read_bytes())['events']
    presets = {e['number']:e for e in events if e['kind']=='cm'}
    args.output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='advisor-history-') as folder:
        for name in ('data','engine-skill-catalogs'):
            if (args.source/name).is_dir():
                shutil.copytree(args.source/name,Path(folder)/name)
        app = Service(Path(folder),no_proxy=True)
        try:
            _,runtime = app.sandbox.installed()
            refs = references(runtime)
            career = app.game_race_data.read()['career']
            for event in args.events:
                course = dict(advisor_field.CONDITIONS,
                              **{k:presets[event][k] for k in ('courseId','weather','ground','season')})
                data = json.loads((args.source/f'cache/advisor-cm{event}.json').read_bytes())
                output = sample(runtime,refs,career,data['teams'],event,course)
                (args.output/f'past{event}.json').write_text(json.dumps(output),encoding='utf8')
        finally:
            app.shutdown(False)


if __name__=='__main__':
    main()
