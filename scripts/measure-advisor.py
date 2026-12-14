"""Run the saved Advisor search on an isolated copy and optionally retain its local race inputs."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
from statistics import median
from types import SimpleNamespace
import shutil
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'desktop'))
import advisor_batch
import advisor_field
import service


def benchmark(source, budget, output, *, repeat=1, fresh=False):
    # Deliberately exclude credentials, proxy state and application settings.
    # The archived practice search pins a shop, field, course and two allies.
    previous = json.loads((source/'cache/last-comparison.json').read_bytes())
    params = dict(previous['params'])
    if params['event'] not in advisor_field.SOURCES:
        raise ValueError('Unknown opponent dataset')
    if not params.get('practice') or not params['optimize']:
        raise ValueError('Run a practice optimization before measuring it.')
    if budget:
        params.update(budget=budget,searchMode='fixed')
    elif params.get('searchMode')=='quick':
        # A replay must retain its original race count even when the
        # hardware calibration has changed since capture.
        params['searchMode'] = 'fixed'
    original = advisor_batch._run_worker
    stats = []
    def measure(runtime, payload):
        if output:
            output.write(payload)
        start = time.perf_counter()
        reply = original(runtime,payload)
        stats.append((time.perf_counter()-start,len(payload),len(reply[0]['advisorResults'])))
        return reply
    with tempfile.TemporaryDirectory(prefix='advisor-test-',dir=ROOT/'.cache') as folder:
        dest = Path(folder)
        (dest/'cache').mkdir()
        for name in ['data','veterans','engine-skill-catalogs']:
            if (source/name).is_dir():
                shutil.copytree(source/name,dest/name)
        name = 'pisces.json' if params['event']=='cm23' else 'advisor-'+params['event']+'.json'
        row = source/'cache'/name
        if row.is_file():
            shutil.copyfile(row,dest/'cache'/name)
        app = service.Service(dest, no_proxy=True)
        try:
            advisor = app.advisor
            advisor.load(False,request=params)
            if not fresh and params.get('seed') not in range(1,2**31-1):
                raise ValueError('Missing saved search seed')
            def replay_seed(n):
                if n!=2**31-2:
                    raise ValueError('Unexpected seed bound')
                return params['seed']-1
            # Scope the deterministic seed to this benchmark's advisor module.
            seed = nullcontext() if fresh else patch('career_advisor.secrets', SimpleNamespace(randbelow=replay_seed))
            times = []
            with patch.object(advisor_batch,'_run_worker',measure), seed:
                for _ in range(repeat):
                    stats.clear()
                    start = time.perf_counter()
                    advisor.start(params)
                    preview = None
                    while advisor.thread.is_alive():
                        if preview is None and advisor.status.get('preliminary'):
                            preview = time.perf_counter()-start
                        advisor.thread.join(.01)
                    elapsed = time.perf_counter()-start
                    # Match the persisted JSON representation. In-memory keys
                    # may be numeric, and matchup values can contain tuples.
                    result = json.loads(json.dumps(advisor.status,allow_nan=False))
                    if result['phase']!='complete':
                        raise ValueError(result.get('message','No result'))
                    if sum(c for _,_,c in stats)!=result['done']:
                        raise ValueError('Race count mismatch')
                    times.append(elapsed)
                    same = (previous['rows']==result['rows'] and previous['scores']==result['scores'])
                    print(json.dumps(dict(engine=result['params']['engine'][:16],races=result['done'],
                        seconds=round(elapsed,3),preview=round(preview,3) if preview else None,
                        search=result['params'].get('search'),execution=result.get('execution'),
                        racesPerSecond=round(result['done']/elapsed),
                        workerSeconds=round(sum(t for t,_,_ in stats),3),bytes=sum(b for _,b,_ in stats),
                        perBuild=result['rows'][0]['samples'],coverage=result['params'].get('coverage'),
                        matchesPrevious=None if fresh else same)),flush=True)
            return times
        finally:
            app.shutdown(False)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data',type=Path,help='Directory containing a completed local practice search')
    parser.add_argument('--budget',type=int,help='Total simulated races, at least 2,000')
    parser.add_argument('--repeat',type=int,default=1,help='Run more searches after loading the same practice shop')
    parser.add_argument('--fresh',action='store_true',help='Use independent seeds instead of the saved replay')
    parser.add_argument('--max-seconds',type=float,help='Exit with status 1 if any unrounded service time exceeds the limit')
    parser.add_argument('--save-packets',type=Path,help='New local JSONL file containing runner and skill data')
    options = parser.parse_args()
    if options.repeat<1:
        parser.error('--repeat must be a positive integer')
    if options.max_seconds is not None and not (0<options.max_seconds<float('inf')):
        parser.error('--max-seconds must be finite and positive')
    with (patch.object(service.Service,'remove_login_startup',lambda *_:None),
          options.save_packets.open('xb') if options.save_packets else nullcontext() as stream):
        times = benchmark(options.data.resolve(),options.budget,stream,repeat=options.repeat,fresh=options.fresh)
    limit = options.max_seconds
    slow = sum(t>limit for t in times) if limit is not None else None
    if len(times)>1 or limit is not None:
        print(json.dumps(dict(runs=len(times),freshSeeds=options.fresh,
            medianSeconds=round(median(times),3),minSeconds=round(min(times),3),maxSeconds=round(max(times),3),
            limitSeconds=limit,overLimit=slow)))
    if slow:
        raise SystemExit(1)
