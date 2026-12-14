"""Train the pinned worker with local Advisor packets, then rebuild with PGO.

The saved profile holds compiler counts only. No downloaded profiles or
changes to the system toolchain are needed. Supply a matching llvm-profdata.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT/'simulation/simulator-worker/Cargo.toml'


def build(merger, requests, target):
    target = target.resolve()
    target.mkdir(parents=True, exist_ok=True)
    worker = target/'release'/('umalytics-globalsim-worker.exe' if os.name=='nt' else 'umalytics-globalsim-worker')
    def compile_worker(flags):
        env = dict(os.environ,CARGO_TARGET_DIR=str(target),CARGO_ENCODED_RUSTFLAGS=flags)
        subprocess.run(['cargo','build','--release','--locked','--offline','--manifest-path',str(MANIFEST)],
                       check=True,cwd=ROOT,env=env)

    with tempfile.TemporaryDirectory(prefix='train-',dir=target) as folder:
        counts = Path(folder)/'raw'
        counts.mkdir()
        compile_worker('-Cprofile-generate='+str(counts))
        # Use one thread so profile counters see every training update.
        training = []
        with requests.open('rb') as stream:
            for line in stream:
                obj = json.loads(line)
                if not 1 <= len(obj['advisorRaces']) <= 40960 or len(line) > 64 * 1024 * 1024:
                    raise ValueError('Expected bounded Advisor packets')
                # Profile a short slice of each phase. Hold the original
                # indices (entries can reference nonconsecutive runners).
                races = obj['advisorRaces'] = obj['advisorRaces'][:256]
                if 'advisorParticipants' in obj:
                    schedule = isinstance(obj.get('advisorCourse'), list)
                    indices = (i for row in races for i in (row[2:-1] if schedule else
                               row[2:] if 'advisorCourse' in obj else row['horses']))
                    obj['advisorParticipants'] = obj['advisorParticipants'][:max(indices) + 1]
                obj['threads'] = 1
                training.append(json.dumps(obj,separators=(',',':'),allow_nan=False).encode()+b'\n')
                if len(training)>=4:
                    break
        if not training:
            raise ValueError('Expected a local Advisor JSONL stream')
        reply = subprocess.run([str(worker)],input=b''.join(training),capture_output=True,check=True,
                               env=dict(os.environ,GLOBALSIM_OUTPUT='json'),timeout=240)
        for packet,output in zip(training,reply.stdout.splitlines(),strict=True):
            if len(json.loads(output)['advisorResults'])!=len(json.loads(packet)['advisorRaces']):
                raise ValueError('Incomplete training batch')
        merged = target/'advisor.profdata'
        subprocess.run([str(merger.resolve()),'merge','-o',str(merged),str(counts)],check=True)
        compile_worker('-Cprofile-use='+str(merged))
        print(worker)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profdata',type=Path,required=True)
    parser.add_argument('--packets',type=Path,required=True)
    parser.add_argument('--target',type=Path,default=ROOT/'.cache/advisor-pgo')
    args = parser.parse_args()
    build(args.profdata,args.packets,args.target)
