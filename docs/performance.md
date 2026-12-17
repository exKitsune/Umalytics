# Replay performance audit

Measured on Windows with Node 22.23.2 on 2026-10-15, against a local recorded
race containing 9 runners, 160 observation frames and 154 events over 122.48
seconds. Capture contents and local paths are excluded from this report.

## Changes

Replay label smoothing caches only owner-relative placement offsets. Previously,
each cached knot retained complete marker, sample, card and group objects and
rebuilt an offset map on every cache hit. Both versions keep the existing limit
of eight display configurations and 400 knots per configuration.

Cold layout knots now construct only runner markers and effect cards. They skip
course routes, elevation, signs and vision polygons, which are needed only for
the actual displayed frame. The placement algorithm, smoothing weights and
cache keys remain the same.

Telemetry's existing immutable-race index also records the maximum lane value,
so chart setup can read it without allocating and spreading all recorded lanes.

## Measurements

The replay benchmark used a 1280 × 500 viewport with labels, vision, debuffs and
course markers enabled. Warm playback sampled 3,600 display frames at 60 Hz per
pass. Timings include scene construction without canvas drawing or browser DOM
work; they are workload measurements rather than an application FPS claim.

| Workload | Before | After | Reduction |
| --- | ---: | ---: | ---: |
| 150 cold seeks | 547.04 ms | 409.85 ms | 25.1% |
| 3,600 playback frames, median of five passes | 881.94 ms | 765.06 ms | 13.3% |
| Retained heap after filling eight × 400 layout knots | 23,114,016 bytes | 1,951,136 bytes | 91.6% |

Retained heap was measured after explicit garbage collection in both runs.
Before playback passes were 1046.66, 871.92, 925.22, 871.35 and 881.94 ms;
after passes were 856.99, 759.41, 759.69, 765.06 and 776.24 ms. These results are
from one machine and capture; other field sizes and effect densities can differ.

Ranking all recorded frames twenty times took approximately 4 ms. Building
speed, position and lane paths on both axes twenty times took approximately
55 ms. These small costs did not justify additional ranking or CLI rewrites.
Offline reference loading already reads independent files concurrently.

## Output equivalence and workflows

Complete scene JSON from the same 150 cold seeks produced the identical SHA-256
before and after the replay optimization:
`eb549bfccf0f44f0123178e28a58d04305daf0b2ca07a5f36f9bf577a4ee0c39`.
Speed, position and lane path output on both axes also matched exactly:
`e293179b322ed2ed059752e226586018ca8586614e19480ea9d86bb441872652`.

The existing shared-canvas workflow passed across 119 game courses, 839 corner
boundaries and 5,299 course render samples, plus 3,231 dense, growing-stack and
crossing-owner layout frames. It checks arbitrary seeks, clip determinism,
viewport bounds, received-effect cards, vision geometry and preservation of
every effect row. Its track-width expectation now reflects the existing 1.3×
widening, and its recording canvas supports the existing debuff gradient API.
The HP timeline/plot and bridge import/export workflows also passed.

The offline race-analysis CLI now rejects using its capture path as the report
path, matching the motion-analysis CLI. The whole-file CLI workflow checks that
rejection leaves capture bytes unchanged and that a separate report still works.

## Warm simulator dashboards (2026-10-18)

The client retains three prepared dashboards, keyed by current capture hash and
service authorization. Warm opens still submit a new gate/comparison and retain
the revocation lease, but skip full trace transfer, projection, decompression and
effect-removal calculations. Polling starts at 60 ms and backs off to 350 ms.
Traffic SVG gradients also collapse identical adjacent stops without discarding
transitions or faded clear gaps. Analysis JSON is formatted only when expanded.

In an isolated local service using copied nine-runner Nakayama captures, a warm
inference switch took 314 ms and return to the matched dashboard took 1,063 ms,
measured from browser click until the runner Stats control was available (not
the result heading, which also appears in the loading skeleton). These are
individual local UI measurements, not a general latency guarantee. The service
recorded zero native worker executions after restarting with saved baselines;
both the persistent restore and warm reopen performed fresh comparisons.
Cold opens and persistent
restores after restarting still pay validation, transfer and projection costs.


## Full simulator batches (2026-10-27)

Ordinary multi-race analysis uses up to four isolated simulator/Node worker pairs,
capped at half the logical CPU count. Workers reuse the pinned skill JSON and
analysis reference for each job. A shared WAL connection avoids checkpointing
at every race; each completed race is committed for polling and interruption
recovery. Skill-impact jobs retain their separate outcome-only execution path.

Binary simulator frames stay binary through Python and are decoded directly into
analysis frames in Node. Frame dimensions, byte counts, runner mapping and finite
values are validated before analysis. JSON-protocol simulators retain the existing
path. Single-race dashboards and capture verification retain their current path.

An isolated nine-runner, 2,500 m benchmark ran the same 12 seeds twice per version.
The original path took 32.17 seconds including worker startup, then 29.82 seconds
with warm workers. Two optimized workers took 18.44 and 15.46 seconds; four took
14.31 and 11.39 seconds. Every saved per-race summary was identical, including
skill metrics and carryover. These local measurements are not a general latency
guarantee. A proposed browser aggregation index was discarded after measuring
slightly worse performance on 1,000 races.

## Single-race analysis and native trace output (2026-10-27)

The single-race sandbox path now hands binary replay frames directly to Node,
as full batches already do. Trace validation uses C-level numeric scans while
still rejecting booleans, strings and non-finite cells. Start-dash state uses
an upper-bound binary search, preserving duplicate timestamps and interpolated
exit boundaries. Current-speed checks avoid temporary filtered effect arrays;
HP multipliers scan active status windows once rather than four times.

For the same nine-runner Nakayama 2,500 m race, warm Node analysis median fell
from 1.830 s to 1.635 s (eight requests, first two excluded). Full single-race
execution, including the existing native engine, validation, analysis and packed
dashboard, fell from 3.449 s to 3.232 s warm median (five seeds, first excluded).
Cold execution stayed around 4.9 s. Every saved summary and unpacked dashboard
value matched. A proposed per-tick effect-window/target-stack cache was discarded
after it increased runtime on the longer race.

The GlobalSim native optimization compares repeated
decision payloads by exact value before serializing fingerprints; numeric
matrix columns reuse their exact serialized text, and small integers use static
text. Schema, observation limits, coalescing, mechanics and RNG ordering remain
unchanged. Twelve traced runs fell from 15.219 s to 13.892 s in the isolated
worker benchmark, including Python response decoding. All twelve complete traces
and 100 untraced outcomes matched. An additional direct JSON comparison matched
byte for byte, including the 12,438,685-byte traced reply. Startup-plan caching
was discarded because it did not improve outcome-only runtime.

The reviewed native source is pinned at
`b8cd8842259cc90f90be6d8640e057b98f17ec42` in `simulation/source-lock.json`.
Both added native serialization tests pass. The native debug suite reports the
same eleven existing failures on the untouched baseline (135 passed / 11 failed)
and modified source (137 passed / 11 failed): HP/spurt and movement/geometry
reference-vector assertions, including duel partner selection. These failures
were reproduced using separate Cargo target directories. No mechanics or test
expectations were changed to hide them. These local benchmarks are not general
latency guarantees or proof for every possible input.

## Lossless cache storage (2026-10-27)

The installed-data inspection found 244 native cache files but only 37 distinct
modeled payload hashes. The files were uncompressed JSON containing full motion
traces and replay frames. Engine/context namespaces duplicated identical output.
The analysis database also held 239 dashboard versions for 55 distinct source
capture hashes. Its size was occupied payload, with only one free SQLite page;
vacuuming alone would not meaningfully reduce it. Simulator history contained
37,100 JSON run summaries, including repeated runner metadata and unknown fields.

Native caches now store one gzip payload per exact modeled SHA-256, shared across
namespaces. Small per-key headers retain the original authentication; a shared
blob is decompressed with a byte limit, hashed and parsed before use. Existing
inline JSON remains readable, and every cache hit still undergoes the recorded
comparison and trace gate. Reference counting during cache pruning preserves
blobs still used by another header. Compression does not round or omit numbers.

Simulator summaries use compressed SQLite blobs, with both legacy JSON text and
new blobs decoded to the same API objects. New prepared dashboards replace older
views of the same original capture hash even when an engine/context key changes.
Original race JSON, individual simulation seeds/draws, outcomes, saved builds and
jobs are retained. New/optimized databases support incremental page reclamation.

A consistent copy of the installed data was migrated and independently checked:

| Store | Before | After |
| --- | ---: | ---: |
| Native model caches | 2,120.4 MiB | 45.5 MiB |
| Analysis database | 876.8 MiB | 224.1 MiB |
| Simulator database | 155.6 MiB | 41.1 MiB |
| Total | 3,152.7 MiB | 310.7 MiB |

All 244 authenticated model bindings, all 37,100 run summaries, jobs/builds,
50 original race files and 55 latest dashboard payloads matched after migration.
184 superseded dashboard versions were removed on the copy. Native traces were
retained; derived effect-removal calculations and chart data remain rebuildable.
The original installation was not modified. Migration took about 155 seconds,
excluding creation of the copy and the subsequent exhaustive verification.
For one 15.6 MB signed model, authenticated cache-read median improved from
529 ms to 308 ms across six reads (first excluded), with identical modeled data.
This measures cache decoding/verification only, not complete race analysis.

Existing storage is optimized automatically by the service after an update.
The worker waits ten seconds after startup and defers while the game, foreground
analysis or simulation is active. It also waits for the updater to commit success
before touching persistent data, preserving the updater's rollback window.
Compression and authenticated dashboard retirement run in checkpointed batches;
closing the app resumes the work on the next launch. Settings shows progress and
reclaimed space. Original captures, saved builds and simulation outcomes remain.

Named migration steps and a build marker let future releases append optimizations
without a user script. Each new build rescans supported formats; a completed build
does not repeatedly migrate storage. Existing database connections keep their
normal concurrency. Final SQLite compaction waits for an exclusive idle lease and
is interrupted when a foreground database request arrives. Stable result cursors
preserve dashboard pagination even if compaction reassigns SQLite row IDs.

The automatic worker was stopped and resumed on an isolated copy with 37,100
legacy summaries and 244 native cache bindings. All summaries, original captures,
jobs, builds and retained dashboards matched after migration. It served 1,880
concurrent simulator metadata reads with unchanged result cursors. Tests also
verify an incoming reader interrupts compaction and a later idle retry completes.
The installed application's data was not migrated during this verification.

`scripts/optimize-storage.py` remains an optional offline maintenance tool and
reports size by default. Exit Umalytics from the tray before using `--apply` to
compress models and summaries, and additionally `--keep-latest-dashboards` to
remove superseded dashboard versions. The tool refuses the normal running
service's data directory and preserves cache timestamps.
For an intentional downgrade to an older executable, first use
`--apply --plain-run-summaries` to restore plain JSON simulator summaries. Native
headers not understood by an older version are ordinary cache misses. Existing
cache limits and preferences are preserved.

## Update relaunch and workspace recovery (2026-10-28)

One installed update log measured 5.12 s from desktop process entry to window
readiness (4.40 s to service connection), and 10.85 s for the updater helper's
handoff, replacement and readiness checks. This excludes downloading the release.
It is one local observation, not a startup latency guarantee.

Helper preparation now hashes while copying, avoiding a second executable read
and full-file allocation. A 60,121,600-byte local executable measured 57.05 ms
before versus 49.76 ms after across seven warm samples; helper bytes and hashes
matched. This small microbenchmark is not the complete update time. Native
readiness verification hashes the runtime once at the final commit gate rather
than repeatedly during its two-second stability interval. The interval, signed
release checks, runtime/data hashes and rollback protections remain in place.
Startup cleanup runs on a delayed background thread. Runtime reuse still compares
every embedded byte, using a bounded buffer instead of a full runtime allocation.
Diagnostics include runtime preparation and service-startup elapsed milliseconds
for measuring future real launches. Service unpacking/startup remains a material
part of the total; no whole-update speedup is claimed from the helper benchmark.

The WebView profile retains a versioned workspace checkpoint: route, captured race,
selected runner, paused replay time/speed, simulator setup, seed options, results
job and an open Uma editor draft. Simulator results themselves remain in the
service database. Field edits are debounced; update buttons, page hide and visibility
changes flush pending state. Reloading restores drafts without saving or changing
their Dorm originals, and viewing results does not replace an unfinished setup.
Explicit URL routes take precedence over the checkpoint. Incompatible/malformed
checkpoints are ignored and unavailable browser storage does not block the app.

App-only updates reuse the running collector when both independently verified
component identities match its exact runtime hash. This removes collector
shutdown, PyInstaller extraction/startup and engine initialization from that
update path; capture and the Steam game wrapper remain alive. Collector changes
continue to wait for the game to close. The first upgrade from a release without
component identities uses that conservative path too. Frontend assets are gzip
compressed in the native executable and reference data remains collector-owned.
The portable download still contains the collector for offline installation;
separate CI artifacts do not yet mean a smaller app-only download.

## Launch preparation

Desktop, background/autostart and update relaunches now publish two immutable
frontend files instead of decompressing and checking every UI asset at startup.
The service decompresses requested entries on demand, verifies their SHA-256,
and caches up to 16 MiB. Manifest bounds, decompression limits, linked-path
rejection and cache invalidation protect this path. Existing schema-1 frontend
directories remain readable. Normal desktop launches compare the packed bytes
and repair damaged files before publishing the bundle pointer.

Steam launches reuse the matching live collector and current frontend bundle.
They check the runtime/data identity, runtime digest, frontend manifest and pack
size; requested frontend content remains individually verified. The native
wrapper waits for capture, registers its lifetime with the service, forwards
arguments and the child-only proxy environment, and waits for the game itself.
This removes a second frozen Python startup. Legacy Python launchers remain
supported. The collector also performs its first supervision pass immediately,
removing the unconditional initial one-second delay on every cold capture start.

The packaged native smoke test reports collector readiness, capture readiness,
warm and cold Steam child creation, and repeated background launch timings.
It uses a harmless child executable and disposable data; it does not change
Steam configuration or certificate trust. These timings exclude game-engine
loading and do not imply an equivalent reduction in time to the game's menu.

One paired Windows packaged run on 2026-11-03, against master `3b1bc8c`,
measured the following. Both builds used identical simulator bundle contents,
isolated ports/app identifiers, fresh disposable app data and a hidden WebView.

| Path / milestone | Before | After |
| --- | ---: | ---: |
| First desktop launch: service ready | 5.84 s | 5.04 s |
| First desktop launch: capture ready | 9.00 s | 8.07 s |
| Steam child, collector already running | 2.30 s | 0.59 s |
| Repeated background desktop launch | 0.59 s | 0.08 s |
| Steam child, collector stopped, data retained | 6.84 s | 5.47 s |

These are single-run observations, not medians or fully cold OS-cache results.
Service/capture milestones are sampled every 250 ms. Child timings come from
the fixture's output-file timestamp. Background/autostart and update relaunch
share the optimized preparation path; complete updater duration was not measured
here. Frozen-runtime extraction and collector/proxy initialization still dominate
cold starts. Full native checks also passed frontend loading, argument/environment
forwarding, migration, repeated-launch no-write behavior and owned shutdown.

## Simulator batches and saved races (2026-12-17)

Measured on Windows with a Ryzen 7 7800X3D (8 cores, 16 logical processors),
Node 22.23.4 and headless Edge. The baseline was the same simulator with the
opponent team picker and team limit, before the performance changes. Each run
started a new local service with a clean analysis cache. Windows file caches
were left alone.

| Workload | Before | After | Speedup |
| --- | ---: | ---: | ---: |
| 500 races, 10 runners including two rotating opponent teams | 150.430 s | 26.702 s | 5.63x |
| 500 races, three fixed teams of three | 128.411 s | 23.599 s | 5.44x |
| 10 verified recordings, initial dashboard analysis | 14.334 s | 9.759 s | 1.47x |
| 14 inferred recordings, initial dashboard analysis | 18.538 s | 9.806 s | 1.89x |

### What the measurements cover

For each simulator pair, import the same seeded 2,000 m Nakayama setup with
the same local opponent pool. Time the Run click through the Individual races
count reaching 500. This includes worker startup, simulation, skill summaries,
persistence, polling and UI updates. Opening a detailed replay and running
the separate automatic win-impact job happen outside this interval. The
batch speedup depends on available cores and does not predict latency for
one race.

For each recording set, process the same uncached races sequentially in the
foreground. Sum the service time from identifying each race through saving
its dashboard. The first race includes worker startup. Browser rendering is
excluded. Reopening cached results is a different workload.

All 1,000 stored run summaries matched exactly by run index, including the
seeds, gates, moods, opponent draws, finish times and skill results. All 24
dashboard payloads matched after expanding the compact columns and excluding
the build-specific authorization object. The recordings and team data stay
local.

### Where the time went

- The simulator prepares stable runner inputs once per worker and shares
  immutable reference data across the batch. It uses one worker pair per
  two logical processors, capped at eight pairs. Compact binary frames pass
  directly to analysis, which validates and reads compact decisions once.
- Both paths reuse course geometry, sampled motion and physics calculations.
  Skill comparisons use numeric columns and skip stretches where both
  trajectories are identical. They continue through any recovery after a
  skill expires. Full replay charts are built when opening a race.
- Saved races wait for the simulation service to signal completion. They
  still check recording identity and engine integrity before using the result.
  Compact columns avoid sending repeated samples. The browser decompresses
  dashboards as a stream where supported.

The optimizer's finish-order-only mode cannot supply the replay and skill
evidence required here. These measurements use the full race engine.

## Motion analysis and dashboard follow-up (2026-12-17)

The baseline for this pass is the **previous review build** with the
optimizer's worker pool, the opponent team picker, compact traces and the
first round of performance changes above. Both builds in this comparison
include the 0.3.0 changes and use the same local engine and reference data.

### What changed

- The result tabs calculate runner skill and metric tables on first use.
  Reading starting HP no longer builds the rest of those tables.
- The setup view preloads the selected rotating opponent pools from local
  storage. The service shares concurrent reads and rechecks the file stamp,
  reference fingerprint and selected pool before drawing teams.
- Batch summaries skip detailed explanations and panel data. A request for
  an individual race builds the complete dashboard for that seed.
- Each GlobalSim v77 worker encodes skill data once per skill. Each request
  includes the skills equipped across its entire field. Older profiles keep
  their existing input format.
- A verified recording can reuse the reference data already checked for its
  engine configuration. Loading a different configuration requires a fresh
  check. The recording identity and engine checks still apply.

For matched movement, the worker reuses numeric buffers and recorded inputs
across alternate paths. A direct removal starts at the first affected
tick. The calculation continues past expiry until both the constrained and
free speeds match again. Status comparisons share a baseline that preserves
the original rounding. The detailed view still includes HP, acceleration,
terrain, blocking, carryover and skill attribution.

For inferred movement, each runner has one schedule of recorded samples,
physics ticks and effect boundaries. Adjacent instants with equivalent
inputs share a target and acceleration within a single scenario. The
integrator still advances every original step. An alternate path can reuse
the baseline only after all three internal speed estimates and start-dash
states agree. Starts without reported ends keep their possible contribution
windows. Missing history still breaks a trajectory. For sparse recordings
the worker skips target calculations when the required inputs are absent.
It uses the recorded sample times to locate the next usable interval.

### Motion timings

| Workload | Previous review | Current | Speedup |
| --- | ---: | ---: | ---: |
| Simulator summary, rotating teams | 134.47 ms | 22.39 ms | 6.01× |
| Simulator summary, fixed teams | 113.00 ms | 20.54 ms | 5.50× |
| Simulator, detailed replay | 352.57 ms | 57.15 ms | 6.17× |
| Races, short verified replay | 128.05 ms | 29.89 ms | 4.28× |

The motion timer surrounds the awaited `enrichSimulation` call, including
local skills, HP, status modes and traffic. It excludes GlobalSim execution,
decoding, projection, serialization and rendering. Two workers using the
production Node options consumed identical precomputed packets, one worker
at a time. The order alternated on every request and the second repeat
reversed the starting order.

Each of three repeats started fresh workers with 18 warm-up requests apiece.
Each repeat timed 120 distinct seeded packets per batch setup, 40 detailed
race packets, and five short verified replays cycled six times. Times are
arithmetic means. Speedups divide the total time before by the total after.

Short verified replays fell below 5× for this pass. To measure both rounds
together, we also ran the original implementation with the same 0.3.0
changes using the verified replay protocol above. The average fell from
479.80 ms to 30.31 ms (15.83×). All 90 timed dashboards matched after
expanding the compressed columns. This comparison used a separate run.

Five complete 1,200 m recordings with nine runners each exercised the
offline inference path. All five had full target-speed coverage. Preparing
the runners after base analytics (including modes, skills, spurt and speed
explanations) averaged 3,337.32 ms before and 437.04 ms after (7.64×).
Each of three repeats used a fresh process per build for the five files,
reversing the build order on the middle repeat. Every dashboard matched.

In a separate pass on the 14 sparse recordings in the Races set, this
stage averaged 212.87 ms before and 40.80 ms after (5.22×). Each of
three paired runs used 12 warm-ups per worker and measured the 14 recordings
twice. All 84 dashboards matched.

For the standalone `scripts/analyze-motion.ts` report, a fresh Node
process per complete recording averaged 3,254.02 ms before and 583.71 ms
after (5.57×) for motion, skills and totals after base analytics. Including
startup, imports, base analytics and report output, the bundled CLI averaged
4.81 s before and 2.26 s after. All five reports matched byte for byte.
The input hashes stayed the same.

A separate cold-start check switched among ten courses with 60 seeds,
field sizes from one to ten, all four ground conditions, low and high
stamina and a runner with no skills. With no warm-up requests, average
motion time fell from 124.86 to 31.33 ms for summaries (3.98×) and from
227.57 to 54.91 ms for detailed replays (4.14×). The speedup depends on
batch size, available recording data and how long each worker stays warm.
Other local jobs shared the CPU during these tests. Compare workloads
within a pair. Elapsed times from different sessions can vary.

Across both rounds of optimization, the same 60 cold-start seeds went
from 668.95 to 33.81 ms for summaries (19.79×) and from 697.26 to 43.15 ms
for detailed replays (16.16×). Both workers received the same modeled
inputs and binary frames. All 60 summaries and all 60 dashboards matched
the original implementation after expanding the compressed columns.

### Reproduce the offline motion measurement

Run this command in each checkout using the same capture files in the same
order. When testing an older checkout, copy just the benchmark script to
its `scripts` directory first. For cold process timings use `--repeat 1`
and start the command again for each pass.

```sh
node --import tsx scripts/benchmark-motion.ts --repeat 3 race1.json race2.json
```

The benchmark leaves captures untouched. It reports base
analytics and subsequent motion preparation separately, excluding file
import, course resolution and output hashing. Each pass imports fresh
race objects. It checks a SHA-256 digest of the prepared runners across
passes. Use `--reference-dir` with the same directory on both sides if
comparing checkouts with different catalogs. On the five complete recordings,
the digest for all 45 runners matched across both review builds.

### Complete workflows

These fresh runs used the same local inputs and cache conditions as the
first round. The simulator timer runs from clicking Run to seeing all 500
results in the browser. The Races times sum individual service requests through
saving the dashboards.

| Workload | Previous review | Current | Speedup |
| --- | ---: | ---: | ---: |
| 500 races with rotating opponent teams | 47.131 s | 19.316 s | 2.44× |
| 500 races with fixed teams | 30.202 s | 16.755 s | 1.80× |
| 10 verified recordings, initial dashboard analysis | 10.335 s | 8.801 s | 1.17× |
| 14 inferred recordings, initial dashboard analysis | 9.970 s | 7.537 s | 1.32× |

Relative to the initial UI timings at the start of the performance work
(150.430 s and 128.411 s), the two new 500-race runs were 7.79× and 7.66×
faster respectively. These earlier measurements were from separate runs.
During the paired runs, the peak combined working set of the simulation
and analysis workers fell from 4,278 to 2,628 MiB for rotating teams and
from 3,979 to 2,582 MiB for fixed teams. Sampling ran every half second.

All 1,000 stored summaries matched the prior review and the initial benchmark
by run index. All 24 normal dashboard payloads matched after expanding the
columns and excluding the build-specific authorization object. End-to-end
dashboard timing includes the recording, engine and reference checks,
projection, packing and persistence.

All 720 timed batch responses matched. All 120 detailed Simulator results
and 90 verified results also matched the prior worker. The cold-start
check matched all 60 summaries and all 60 detailed dashboards.

We compared each alternate path with a fresh full trajectory, including
constrained and unconstrained interval speeds, acceleration ranges,
targets, reasons and current-speed adjustments. Across
five complete recordings, 1,015 alternate trajectories matched at all
951,733 samples. Specialized midpoint calculations also matched 295,825
direct evaluations of the full equations. Comparisons used exact values,
including finish times and skill contributions.

## Opening races in the desktop dashboard

Two paired Edge runs compared the prior review with this update. Each run
opened the same 10 verified and 14 inferred races, then reopened the saved
dashboards in a fresh browser context with the same desktop service. The
runs used opposite build orders. Background race analysis was disabled
to keep the first pass uncached. The library was open for 1.9 seconds
before the first click, allowing the new worker to start during browsing.

Timing starts at the click and ends one animation frame after the selected
race has a replay canvas and the loading placeholder disappears. These
times include service checks and the first visible charts. They exclude
application launch, pauses between clicks and charts opened later.

| Operation | Prior review | Updated | Speedup |
| --- | ---: | ---: | ---: |
| First uncached click, mean of two runs | 2.208 s | 1.334 s | 1.66× |
| Uncached race, mean of 48 clicks | 843 ms | 626 ms | 1.35× |
| Saved race, mean of 48 clicks | 178 ms | 93 ms | 1.91× |
| Switching back to an in-memory race, mean of 16 clicks | 32 ms | 27 ms | 1.19× |

The sum of the 24 saved opens averaged 4.26 s before and 2.23 s after.
The first saved open in each fresh browser averaged 456 ms before and
315 ms after, including loading shared references. A worker message timing
that ends after the dashboard handler runs also includes chart preparation
and rendering. It cannot isolate browser transfer cost.

Saved charts use exact binary doubles in long numeric columns, with one
JSON section per runner. The browser transfers the decompressed buffer
and decodes chart sections on demand. Preparing field summaries in the
worker lets the table render without opening every trajectory. Expanded
dashboards matched on all 24 races after excluding build authorization
and checking the new summaries separately against the original calculations.
The combined compressed size fell from 29,486,491 to 27,145,676 bytes.

The desktop service preloads one display worker and the current reference
catalog when a window polls health. It evaluates no race purely to warm
up. Windows can promote the live process for an interactive request.
The service checks resident memory once after 60 seconds without analysis
and replaces a worker still above 256 MiB while the window is active.
After two minutes without a window heartbeat or worker activity it
releases the process. The threshold applies to idle memory only.

In a separate Windows run over the same 24 recordings, the display worker
used 97 MiB after prewarming, peaked at 652 MiB during analysis and
settled at 176 MiB. The same process survived the idle memory check.
Its CPU time did not increase measurably over the final 40 idle seconds.
A separate check confirmed release about 120 seconds after the window
closed. These measurements cover the analysis worker alone.
