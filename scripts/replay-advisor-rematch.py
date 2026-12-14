"""Cross-check the frozen CM23 lists against one shared, held-out GlobalSim field."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import random
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'desktop'))
from advisor_batch import Races
from advisor_field import CONDITIONS
from advisor_optimizer import draw_lineup, metric
from advisor_sampling import TeamDeck
from career_shops import fingerprint
from engine_skill_catalog import references
from service import Service

SNAPSHOT = '4971a23d98b4788e0587a43624b754a26e4eac9ed854dd8d233cb73f14724992'


def check_case(runtime,refs,teams,pool,case,entries,panel,seed=None):
    rows = [r for r in entries if r[panel+' races']]
    n = int(rows[0][panel+' races'])
    if seed is None:
        seed = (488664 if panel=='Fresh' else 268664)+case
    params = dict(course=CONDITIONS,goal='solo',optimize=False,raceCount=n*len(rows),
                  mood=5,randomMood=False,field=True,allies=[None,None])
    deck = TeamDeck(pool,seed+338)
    rng = random.Random(seed)
    team = teams[int(rows[0]['Source trio index'])]
    slot = int(rows[0]['Source runner index'])
    mates = team[:slot]+team[slot+1:]
    focal = team[slot]
    unique = [s for s in focal['uma']['skills'] if 100000<=s['id']<200000]
    if len(unique)!=1 or unique[0]['level']!=5:
        raise ValueError('Unexpected unique.')
    builds = []
    for row in rows:
        if focal['uma']['cardId']!=int(row['Outfit ID']) or n!=int(row[panel+' races']):
            raise ValueError('Inconsistent case.')
        skills = unique+[dict(id=int(i),level=1) for i in row['Skill IDs'].split()]
        builds.append(dict(focal,uma=dict(focal['uma'],skills=skills)))
    counts = [[0,0] for _ in rows]
    races = Races(runtime,refs,params,{},metric,lambda:None)
    try:
        for start in range(0,n,4096):
            tasks = []
            for i in range(start,min(n,start+4096)):
                draw = draw_lineup(rng,deck,mates,[],(),i)
                tasks.extend((runner,*draw) for runner in builds)
            results = races.resolve(races.submit(tasks),0)
            for index,(won,place,*_) in zip(range(len(tasks)),results,strict=True):
                score = counts[index%len(rows)]
                score[0] += place==0
                score[1] += won
    finally:
        races.close()
    mismatches = []
    for row,hits in zip(rows,counts):
        expected = [int(row[panel+' '+k+' wins']) for k in ('personal','team')]
        if hits!=expected:
            mismatches.append((case,row['Method'],hits,expected))
    print(panel,case,len(rows)*n,'races,',len(mismatches),'mismatches',flush=True)
    return mismatches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,help='Desktop data directory containing the archived CM23 field')
    parser.add_argument('--hundred',action='store_true',help='Use the expanded cross-engine panel')
    parser.add_argument('--experiments',action='store_true',help='Also check offline variants from the 100-ace experiment')
    parser.add_argument('--cases',nargs='+',type=int,metavar='ID')
    parser.add_argument('--panel',choices=('Original','Fresh'),default='Fresh')
    args = parser.parse_args()
    args.hundred = args.hundred or args.experiments
    size = 100 if args.hundred else 30
    if args.hundred and args.panel!='Fresh':
        parser.error('The 100-ace panel has fresh replays only.')
    if any(k<1 or k>size for k in args.cases or ()):
        parser.error(f'Case numbers must be in 1..{size}.')
    snapshot = json.loads((args.source/'cache/pisces.json').read_bytes())
    if (snapshot['meta']['digest']!=SNAPSHOT or len(snapshot['teams'])!=16083
            or fingerprint(snapshot['teams'])!=SNAPSHOT):
        raise SystemExit('Use the original December 13 CM23 snapshot. No network requests were made.')
    cases = defaultdict(list)
    filename = 'advisor-cross-engine.csv' if args.hundred else 'advisor-rematch.csv'
    with (ROOT/'docs'/filename).open(encoding='utf8',newline='') as f:
        for row in csv.DictReader(f):
            cases[int(row['Case'])].append(row)
    sources = {k:int(rows[0]['Source trio index']) for k,rows in cases.items()}
    if set(cases)!=set(range(1,size+1)) or len(set(sources.values()))!=size:
        raise ValueError('Incomplete case list.')
    if args.hundred:
        for rows in cases.values():
            if len(rows)!=3 or {r['Method'] for r in rows}!={'uma.moe','Runner','Team'}:
                raise ValueError('Expected three methods per ace.')
    # Freeze the original split. The 70 additional aces came from the search side.
    excluded = {sources[k] for k in range(1,31)}
    teams = snapshot['teams']
    indices = [i for i in range(len(teams)) if i not in excluded]
    held = sorted(random.Random(137713).sample(indices,8192))
    if set(held).intersection(sources.values()):
        raise ValueError('A source team leaked into the evaluation field.')
    pool = [teams[i] for i in held]
    experiments = defaultdict(lambda:defaultdict(list))
    if args.experiments:
        with (ROOT/'docs/advisor-experiments.csv').open(encoding='utf8',newline='') as f:
            for row in csv.DictReader(f):
                if row['Fresh races']:
                    k = int(row['Case'])
                    experiments[k][int(row['Replay seed'])].append({**cases[k][0],**row})
        for k in cases:
            expected = {'variant','blend','current'}
            if k>30:
                expected.update(('pace','personal','robust','mixture'))
            if cases[k][0]['Strategy']=='Pace Chaser':
                expected.update(('premium','matched Runner search'))
            if k in (37,54):
                expected.update('cross '+s for s in ('G0N0','G0N1','G1N1'))
                expected.update('factor '+s for s in ('G0N0','G0N1','G1N0','G1N1'))
            if {r['Method'] for group in experiments[k].values() for r in group}!=expected:
                raise ValueError(f'Incomplete set of experiments in case {k}')
    errors = []
    with tempfile.TemporaryDirectory(prefix='advisor-replay-') as folder:
        for name in ('data','engine-skill-catalogs'):
            if (args.source/name).is_dir():
                shutil.copytree(args.source/name,Path(folder)/name)
        app = Service(Path(folder),no_proxy=True)
        try:
            _,runtime = app.sandbox.installed()
            refs = references(runtime)
            for case in args.cases or sorted(cases):
                errors.extend(check_case(runtime,refs,teams,pool,case,cases[case],args.panel))
                for seed,rows in experiments[case].items():
                    errors.extend(check_case(runtime,refs,teams,pool,case,rows,'Fresh',seed))
        finally:
            app.shutdown(False)
    if errors:
        raise SystemExit(f'Personal and team counts differed (replay, expected) {errors}')


if __name__=='__main__':
    main()
