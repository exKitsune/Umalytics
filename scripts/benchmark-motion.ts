/** Time offline dashboard preparation. Only timing, counts and a digest leave the benchmark. */
import { createHash } from 'node:crypto';
import { parseArgs } from 'node:util';
import { prepareRace, resolveAnalysisRace } from '../src/analysis/prepare';
import { importRaceFile, loadReference, runCli } from './offline-analysis.ts';

await runCli('Motion benchmark failed', async () => {
  const { values, positionals: inputs } = parseArgs({
    options: {
      repeat: { type: 'string', default: '1' },
      'reference-dir': { type: 'string' },
    },
    allowPositionals: true,
  });
  const repeat = Number(values.repeat);
  if (!inputs.length || !Number.isSafeInteger(repeat) || repeat < 1) {
    throw new Error('Usage: node --import tsx scripts/benchmark-motion.ts [--repeat N] [--reference-dir folder] race.json [...]');
  }
  const reference = await loadReference(values['reference-dir']);
  const ms = (time: number) => Number(time.toFixed(3));
  let digest: string | undefined, totalBase = 0, totalMotion = 0, totalRaces = 0;
  for (let pass = 1; pass <= repeat; pass++) {
    const hash = createHash('sha256');
    let races = 0, runners = 0, baseMs = 0, motionMs = 0;
    // Each pass imports fresh objects so prior per-race caches cannot satisfy it.
    for (const input of inputs) {
      for (const raw of await importRaceFile(input)) {
        const race = resolveAnalysisRace(raw, reference);
        const start = performance.now();
        let baseFinished = start;
        const result = await prepareRace(race, reference, async () => {}, () => {
          baseFinished = performance.now();
        });
        motionMs += performance.now() - baseFinished;
        baseMs += baseFinished - start;
        // Hash outside the timer, in input order, one runner at a time.
        hash.update('race\n');
        for (const runner of race.runners) {
          hash.update(JSON.stringify(result.runners[runner.id])).update('\n');
          runners++;
        }
        races++;
      }
    }
    if (!races) throw new Error('No races found.');
    const sha256 = hash.digest('hex');
    if (digest && digest !== sha256) throw new Error(`Runner results changed on pass ${pass}.`);
    digest = sha256;
    totalBase += baseMs;
    totalMotion += motionMs;
    totalRaces += races;
    console.log(JSON.stringify({ pass, races, runners, baseMs: ms(baseMs), motionMs: ms(motionMs), sha256 }));
  }
  console.log(JSON.stringify({
    racesMeasured: totalRaces,
    meanBaseMs: ms(totalBase / totalRaces),
    meanMotionMs: ms(totalMotion / totalRaces),
  }));
});
