# Advisor race search and validation

See the [cross-event study](advisor-transfer.md) for the current purchase model, held-out aces and matched comparisons.

## Adaptive search and limits

Advisor counts the affordable, race-compatible purchase lists for the current shop exactly. The grouped knapsack counts alternatives within each tier group, excludes conflicting skills and applies locks before counting. It includes partial spending and a locked-only purchase. Where needed the optimizer keeps the list with no optional purchases as a separate baseline. Each list uses the requested gold/evolution policy, with eligibility recalculated at checkout. The count is per policy. It does not multiply by every hypothetical form, runner strategy or team.

* **Quick** targets five seconds. It starts at 20,000 races and selects a budget from 2,000 through 30,000 using in-session throughput for the same engine, course, objective and Team Trials category. The first run, CPU fallback and changes in machine load can exceed the target.
* **Thorough** defaults to 40,000 races. Accelerated CM ace searches can use two extra training heats for substitutions around the strongest builds. For larger shops they can also reinvest up to 4,300 races from the hidden baseline in [multi-skill swaps](advisor-transfer.md#searching-for-multi-skill-swaps). Unused races return to validation.
* **Custom** accepts integer totals from 2,000 to 2,147,483,647. The input accepts plain digits or comma groups. A 40,000-race Custom run uses the Thorough design. At 8,000 races and above, small shops automatically race every eligible list when their count fits the enumeration allowance. This grows to 96 at 40,000 races, 480 at 200,000 and at most 768. This threshold decides when to enumerate every list. Larger shops can race more distinct lists through adaptive search. Even complete enumeration still has sampling error.
* Past 40,000 races the target number of competitors grows with the three-quarter power of the budget ratio, up to eight times the initial breadth. Deep CM adds a quarter of extra races to its base tournament allowance up to 160,000, with up to 20,000 additional races for aces. It samples more skill contexts, extends the combinations of triggers and activators, explores additional exchanges and crosses leading builds. The search may exhaust legal purchases or saturate coverage early. Beyond the working limits, additional races increase validation depth.
* A validation stream uses the same field for all finalists. It retains the opponent deck position and seed stream across packets, with no more than 40,960 finalist races per batch. Online accumulators track all competing build differences, win changes, activations, race details and strategy matchups. The independent halves split at the scheduled race index, even mid-packet. Any remainder funds extra skill comparisons. If one odd race cannot form a comparison it goes to a training field for opponent observations.
* Training packs feasible pairs into varied purchases using bitsets. In deep CM, the tournament also targets a bounded sample of activation trios derived from skill conditions. Pair coverage counts co-occurrence. A causal effect requires a separate measurement. A large space can still contain untested winners. This is a constrained greedy design without an all-pairs or all-triples guarantee.
* The deep CM model learns paired omission effects from the player's current shop. Repeated samples of a checkout stay together, with one averaged observation per skill and checkout. Two folds compare regularized interaction predictions with per-skill means. The sparse model requires both folds to independently nominate the same partner with the same sign and reduce prediction error on the opposite fold. A failed predictive check retains additive proposals. These internal checks guide selection and have no inferential guarantee. The within-shop interaction check uses no saved weights or finalist outcomes. The broader CM search also uses [pretrained purchase estimates](advisor-transfer.md#training-without-future-opponents). Custom race uses [separate models for competition](advisor-solo.md).
* Accelerated CM ace searches score up to 100,000 local exchanges at 40k. Debuffers have a separate search. Larger custom runs scale exchange and proposal limits with search breadth. Counts include scoring the same swap around different anchors. Simulated whole purchases compete for advancement. The separate finalist panels only compare the surviving builds. Their agreement checks the winner by unadjusted objective, excluding the manual and baseline lists. Read the paired intervals before interpreting small gaps. The allocation follows the general idea of [successive elimination under a fixed budget](https://proceedings.mlr.press/v28/karnin13.html), with matched fields, protected alternatives and optional extra rounds.

### December 2026 custom budget checks

CM23 practice, runner wins, fixed initial seed, 600 cached &#72;akuraku teams, no Fast Learner and level-zero hints. One run per runner and budget. Wall time depends on the hardware and competing workload. These are coverage and runtime checks. They cannot establish a higher win rate on unseen teams.

| Runner | Races | Competing builds | Builds used for skill estimates | Races per finalist | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| UF5 Kitasan Black | 40,000 | 62 | 674 | 5,518 | 5.11 |
| UF5 Kitasan Black | 200,000 | 206 | 2,534 | 24,604 | 19.42 |
| UF1 Silence Suzuka | 40,000 | 63 | 662 | 5,543 | 5.17 |
| UF1 Silence Suzuka | 200,000 | 207 | 2,746 | 24,691 | 19.61 |
| UF4 Oguri Cap | 40,000 | 62 | 673 | 5,926 | 5.11 |
| UF4 Oguri Cap | 200,000 | 206 | 2,861 | 27,438 | 19.17 |

All six tournaments included every feasible two-skill combination. Kitasan’s two validation groups selected different winners at 200,000. A second check using 14,375 eligible teams covered all owners across training and validation. Each finalist faced 10,816 different teams at 40,000 races and 12,579 at 200,000. League of Heroes and Team Trials each completed a custom run of 200,003 races with 600,009 observed rival starts.

### How much did the larger search help?

For each of the six saved searches above, we took the top build by personal win rate before doing any new evaluation. We replayed the two winners for each runner against the same opponents with identical seeds, gates and conditions. We used eight shuffled passes over the previous day's CM23 snapshot, removing teams if any runner shared an outfit and all five base stats with a runner from the 600-team search pool. This left 13,852 trios and 55,408 paired races per runner. The cache excludes owner identifiers, so an owner with a changed roster could still appear.

| Runner | 40k winner | 200k winner | Personal win change | Simultaneous 95% range | Team win change |
| --- | ---: | ---: | ---: | ---: | ---: |
| UF5 Kitasan Black | 23.17% | 24.72% | +1.56 pp | +0.75 to +2.37 pp | +1.02 pp |
| UF1 Silence Suzuka | 23.00% | 23.30% | +0.30 pp | −0.48 to +1.08 pp | +0.27 pp |
| UF4 Oguri Cap | 1.90% | 2.16% | +0.26 pp | −0.05 to +0.58 pp | −0.42 pp |

Changes use unrounded values. The paired win intervals use an error allowance of 0.05/3 for each personal comparison, conditional on this schedule. Team results are descriptive. Only Kitasan has a clear personal gain here. These intervals measure fresh race noise for the six chosen builds. They do not cover variation from repeating the search, switching snapshots or changing the simulation model.

As a separate calibration check, we replayed those same six lists on their original 600 teams for 54,000 fresh races per build. The average absolute gap between the winning estimate and the replay was 0.21 pp at 40k and 0.30 pp at 200k. The 200k builds gained 1.50, 0.04 and 0.23 pp respectively against these teams. Three searches per budget are too few to estimate a reliable difference in calibration. The replay itself also has sampling error.

With the same underlying win probability and independent draws, the number of races per finalist implies about a 53% reduction in standard error at 200k. That precision gain does not imply a 53% increase in the chance of selecting the best build.

### Repeating the search on all CM23 teams

The December 13 download read 16,085 owner teams in 161 pages and removed two duplicates. A repeat refresh made zero external requests. With all 16,083 teams and the same original search seed, Thorough tested 63 competing builds in 5.95–5.98 seconds. Custom at 200k tested 207 in 19.94–20.73 seconds. Each search used every eligible team across training and validation. Each finalist saw 10,659 distinct teams at 40k and 14,073 at 200k.

We then paired the new winners for seven reshuffles of those same teams using fresh seeds. Each build ran 56,294 races. With an odd team count, one team was repeated per pass. These checks measure performance on the downloaded pool, including training opponents.

| Runner | 40k winner | 200k winner | Personal win change | Simultaneous 95% range | Team win change |
| --- | ---: | ---: | ---: | ---: | ---: |
| UF5 Kitasan Black | 23.76% | 25.14% | +1.38 pp | +0.56 to +2.20 pp | +0.84 pp |
| UF1 Silence Suzuka | 23.41% | 23.03% | −0.38 pp | −1.15 to +0.38 pp | −0.67 pp |
| UF4 Oguri Cap | 1.17% | 2.71% | +1.54 pp | +1.24 to +1.84 pp | +0.26 pp |

The mean absolute gap between each winner's estimate and its fresh replay fell from 0.55 to 0.20 pp. Suzuka’s 40k estimate accounted for most of the difference. Use 40k for routine comparisons and consider 200k for a final purchase. The two checks used different opponents and should not be pooled into a single accuracy claim.

## Opponent learning

Each Advisor job has a private table of real rival trios. Only the current observation-capable worker receives numeric team slots. Earlier pinned workers use their original protocol. Practice teammates and NPCs are excluded. The worker restores the original gate and course order, then aggregates wins, team wins, rank at about 10 seconds, finish rank, time, gap to the winner, starting delay, good starts (under 20 ms), and activations. Repeated activations count once per skill per runner start. This uses the existing cast state and no new RNG draws, frames or API requests.

Open **Opponent insights** beside Runner stats. On narrow screens it appears between Team aces and Skill optimizer. The report can switch between the main results, an open skill test and current evolution tests. Each skill test compares one race with a purchase and the same race without it. A two-skill combination counts two purchases included in a build together. Evolution tests show races per version.

* **Your matchups** shows the selected build against the most common rival lineups. The runner and team win rates describe your side. A CM race can count toward two different lineups. Two identical opposing lineups count only once per race.
* **Rival strategies** describes every simulated opponent start in this job. A team win counts for each member of that team, so style rates are per runner start. CM has six rival starts per race. LoH and Team Trials with public opponents have three. The number of distinct teams is reported separately.
* **Rival skills** matches the runner's base strategy and ace/debuffer role, including Runaway under Front. Gold and evolution IDs stay separate. Activation rate is per start. Personal and team rates give each distinct runner equal weight after pooling repeats. The optional History column averages recorded &#72;akuraku team rates for matching owners on this course. Win rates require at least 12 owners. A skill check or form comparison has its own sample.
* **Build ideas** shows associations from the training partition only. The target follows the CM win objective. Only public records with at least 20 races on the matching course are eligible. Simulations train when a pilot finishes before another candidate screen. Quick searches that dispatch the pilot together with validation cannot use those results for proposals. Exact enumeration, points objectives and stand-alone comparisons do not use the win model. A manual re-comparison keeps the original search evidence and refreshes the descriptive tables.

Each matching training runner contributes one rate. The two halves keep teammates together. Each half fits a regularized baseline from stats, S aptitudes, inventory size, outfit and teammate characteristics. Candidate skill associations compare residuals for owners and nonowners. For up to 12 common skill forms, the interaction estimate compares both skills with each alone and neither. Both halves require 48 matching runners, 12 per contrast cell, consistent direction and a minimum signal relative to estimated noise. Estimates shrink as support decreases. These are exploratory associations subject to confounding and multiple comparisons. They do not establish individual skill impact. Uncertain evolution paths do not inherit either form's estimated association.

Up to two opponent-inspired lists enter the Quick or Thorough race budget. Larger custom runs allow up to five. The personal omission tests, finalist score and held-out panels receive no opponent bonus. A new job starts fresh. Only the summary travels with the saved comparison. If a substantial CPU batch is over 50% faster per race than a mixed batch on the same fixed course, the remaining packets can use CPU alone for that job.

### Opponent checks in December 2026

Two 30,000-race CM searches per runner used the same seeds as the previous search on the cached 14,375-team Pisces field. UF5 Kitasan and UF1 Silence Suzuka encountered all teams, and UF4 Pace Oguri encountered 13,741. All six runs collected 180,000 rival starts each. Five winning lists stayed the same. On the changed Oguri list, a further 14,376 matched races gave 1.77% personal wins versus 1.85% previously (242 gained and 254 lost). This is inconclusive. The large snapshot lacked historical records. A separate 600-team snapshot exercised both sources on all three runners.

The worker matched the older reference on 20,000 race outputs. In 270 rotations of a rival into the focal slot, the observed activation sets, start delays, finish times and places matched the focal output at reporting precision. CPU-only and mixed execution reproduced all rows, skill scores and rival summaries on one 30,000-race Oguri job. Under GPU contention the same job took 22.83 s with observation and 22.33 s without, 10.33 s on CPU alone, and 14.94 s when switching the last packet to CPU. These single timings do not isolate a stable overhead. The five-second end-to-end target was missed under this load.

### December 2026 local checks

Each runner used six seeds, 30,000 races per search, zero hints and no Fast Learner. Both search versions used the same stored 14,375-team Pisces snapshot. Each selected list was evaluated on a new common sequence of 14,376 races over two passes through the same opponent pool. These are fresh matchups on the same population. The comparison cannot establish a general win-rate advantage.

| Runner | Eligible lists | Prior mean WR | New mean WR | Same panel winner |
| --- | ---: | ---: | ---: | ---: |
| UF5 Kitasan | 2,103,515,386 | 24.05% | 24.38% | 3/6 |
| UF1 Silence Suzuka | 2,615,373,085 | 24.34% | 24.05% | 1/6 |
| UF4 Oguri Cap, Pace | 5,507,021,022 | 1.76% | 1.78% | 4/6 |

All 18 pilots covered every feasible pair in those shops. The tournaments screened 54 lists each and covered 93–100% of pairs. The interaction gate opened once and did not change the final rows from the additive run. An injected single strong interaction was detected in all three saved pilot designs. This supports retaining a conservative fallback. It does not establish a benefit from the predictive feature.

On the local RTX 3090 system, the first series took 4.34–4.84 seconds (median 4.65) per search. A later repeat under GPU contention took 10.73–13.69 seconds (median 12.54), with identical rows and skill scores. Timing is end-to-end after loading the dataset. On a separate alternating 20,000-race packet test, four warm fixed splits averaged 2.337 seconds in-worker and four adaptive splits averaged 2.255 seconds with identical outputs. The worker measures the last CPU completion and device fence. Only a bounded adjustment is carried between searches in memory. A failed accelerator attempt is excluded from calibration.

After packaging the cross-search adjustment, one 30,000-race run per runner under contention took 10.80–11.74 seconds and reproduced the earlier rows and skill scores for each seed. Kitasan's first Quick run took 10.62 seconds for 20,000 races, then Quick selected 8,000 races for three runs taking 1.78–1.81 seconds. Forcing the native CPU path on two seeds took 7.00–7.03 seconds for 20,000 and 9.42–9.75 seconds for 30,000. CPU-only was faster under that workload, but the five-second target still required fewer races. These timings measure different device loads and should not be used to infer the incremental cost of the model.

### Optional GPU portability probe

Run `python scripts/probe-advisor-gpu.py` with NumPy and wgpu 0.33 in a separate test environment. The integer proposal kernel matched 65,536 reference scores on both an AMD Radeon integrated GPU and an NVIDIA RTX 3090 through Vulkan and Direct3D 12. A direct speed update from `motion.h` differed in up to 155 float32 results per 65,536 cases. A workgroup barrier separating multiplication and addition eliminated these differences in this probe. A full race includes many more operations, random streams, skill effects and branches. The probe has no runtime role. Release races continue to use the verified CPU and CUDA implementations. A future backend needs full replay parity and end-to-end timing including transfer and proposal generation.


**Compare My Build** uses 4,096 matched races per list by default. Choose **All eligible teams** to cover every available opponent once, with one repeat if a CM field has an odd number of teams. A larger fixed race count reshuffles each half independently. It improves precision for the available field without adding new owners.

## Two-stage CM search, December 13

We tested the UF4 Oguri Cap [Ashen Miracle] Pace Chaser with 36 offers, UF5 Kitasan Black and UF1 Silence Suzuka with 34 each. These were practice shops with 3,200 SP, zero hints and no Fast Learner. The objective was personal wins at CM23, Great mood, Ace role. Oguri ran alongside Kitasan and Seiun Sky. The other two ran alongside Oguri and Seiun Sky. All three used the same December 12 snapshot of 14,375 eligible teams.

We ran six searches per runner and budget. The original 20k search and both new budgets used the same six initial seeds. Each search nominated its highest validated personal win rate, breaking ties by lower cost. We then raced every distinct winner on the same fresh schedule of 14,376 races per build, two shuffled passes through the snapshot. We kept repeated nominations in the averages. These are new race draws from the same population. The exercise measures repeatability on one event. The seed set was also used during development, so a new event is needed to test generalization.

| Runner | Earlier 20k personal | New 20k personal | New 30k personal (range) | New 30k team | Different 30k winners |
|---|---:|---:|---:|---:|---:|
| Oguri Cap | 1.45% | 2.02% | 1.77% (1.29–2.62%) | 60.43% | 6/6 |
| Kitasan Black | 23.88% | 24.29% | 24.06% (23.21–24.97%) | 51.48% | 5/6 |
| Silence Suzuka | 24.89% | 24.81% | 24.59% (22.22–25.58%) | 49.68% | 4/6 |

The new search raced 45–47 distinct tournament lists in these shops, up from 20–25. The larger budget gave more precise comparisons among finalists. Its average winner was weaker on all three runners in this small trial. A close top pick can change with the available offers, opponents and search seed. A high team rate can coexist with very few personal wins when the teammates are strong.

| Runner | 20k elapsed | 30k elapsed | 20k validation races per finalist | 30k validation races per finalist | Minimum distinct owners across a 30k search |
|---|---:|---:|---:|---:|---:|
| Oguri Cap | 3.73–3.88 s | 4.34–4.55 s | 1,668 | 3,548 | 13,785 |
| Kitasan Black | 3.80–3.91 s | 4.38–4.80 s | 1,360–1,364 | 3,253–3,261 | 14,375 |
| Silence Suzuka | 3.84–4.03 s | 4.47–4.91 s | 1,360–1,361 | 3,253–3,255 | 14,374 |

These are job times on the Windows machine below, with the snapshot loaded and no concurrent test suite. Earlier runs under CPU contention took up to 5.75 seconds at 30k. At a 25% observed win probability, a rough normal 95% half-width for a single rate is 7.5 percentage points for 128 independent races and 1.3 for 4,096. For differences use the paired ranges in Advisor. Shared race conditions, limited opponent diversity and finalist selection all matter.

See the [repeated searches and purchase comparison](advisor-comparison.md) for win rates, overlap, exact lists and the direct test of Fully Focused against Concentration.

## Earlier single-stage benchmarks on the review machine

Windows on a Ryzen 7 7800X3D (8 cores, 16 threads), GeForce RTX 3090, driver 610.62, Python 3.12, Rust 1.86.0, MSVC and CUDA 11.6. The local profile-guided worker has SHA-256 prefix `fe443bf341149f6c`. The test shop used the UF1 Silence Suzuka and UF5 Kitasan Black practice runners with 34 offers, level-zero hints, 3,200 SP and no Fast Learner. CM23 uses Nakayama turf 2,000 m, two fixed allied veterans, best mood and personal wins unless indicated.

These wall times start at the local service's Optimize request with the field loaded. They include worker startup, all race batches, purchase planning, scoring, saving and job cleanup. The browser's polling and painting are separate. Downloading, checking and preparing the field is also separate. Fetching the entire test snapshot was a one-time operation of about three minutes. A fresh worker starts for every search.

### Controlled replay

All entries used the same saved search seed. The first two rows are seconds per search on the same opponent snapshot. The other rows stress different run lengths, lineups and scoring rules.

| Mode and runner | 20,000 | 30,000 | 40,000 |
| --- | ---: | ---: | ---: |
| CM, Suzuka | 2.797 | 3.470 | 4.291 |
| CM, Kitasan | 2.942 | 3.556 | 4.162 |
| CM, team wins with Kitasan and random mood | — | 3.632 | — |
| CM, team wins with Suzuka as debuffer | — | 3.681 | — |
| CM, Suzuka plus a manual plan | — | — | 4.318 |
| Medium Team Trials, Suzuka | 3.349 | 4.124 | — |
| Long Team Trials, Suzuka | 3.816 | 4.903 | — |
| Long Team Trials, Kitasan | 3.864 | 5.032 | — |
| League scoring, Suzuka | 2.895 | 4.247 | — |

The CM previews appeared after 0.99–1.02 s at 20k, 1.11 s at 30k and 1.41–1.45 s at 40k. The first lists are provisional. The final estimates use fresh draws. Points modes here use the same CM23 opponent cache for reproducible workload comparisons. Opponent grades come from the original event. No claim about live Team Trials or League matchmaking follows from these timings.

With CUDA disabled, three replays of the saved 20k Suzuka CM search on the same machine took 4.763, 4.952 and 5.000 seconds (rounded). All 60,000 races ran on the native CPU. Each replay reproduced the original builds and skill scores exactly. The five-second target has little margin on CPU alone.

### Fresh seeds

Three fresh seeds per runner at each row below produced 30 further searches, totaling 840,000 races. Each row combines both runners (six observations). All 18 CM searches and all six 20k Long Team Trials searches finished under five seconds. Four of six 30k Long Team Trials searches did so.

| Mode | Race budget | Median seconds | Observed range |
| --- | ---: | ---: | ---: |
| CM | 20,000 | 2.766 | 2.644–2.845 |
| CM | 30,000 | 3.660 | 3.421–3.775 |
| CM | 40,000 | 4.325 | 4.185–4.438 |
| Long Team Trials | 20,000 | 3.920 | 3.895–3.991 |
| Long Team Trials | 30,000 | 4.861 | 4.767–5.113 |

Timing varies with the machine, shop, opponent skills, distance, background load and GPU availability. Long Team Trials at 30k can pass five seconds. Use 20k when response time matters there. Small searches use CPU batches. The extra throughput kicks in when there is enough parallel work to amortize CUDA setup.

## What a race buys

One simulated race is one complete field run with one checkout. Reusing a treatment for several matched differences never adds to the race counter. The budget covers the purchase pilot, tournament, baseline, any recorded or manual comparison and all finalists combined. A shop may produce fewer distinct legal purchases. A separate evolution comparison runs two races per pair. A fixed-list check runs one full list and one legal omission per purchase per draw.

These historical runs used the earlier screening budget. See the [40k rematch](advisor-rematch.md) for the revised allocation. The local `cm23-2026-12-12` &#72;akuraku snapshot included 14,377 owner teams. Validation removed two duplicates, leaving 14,375. We keep opponents as intact trios. The table shows unique eligible teams, counted once in each disjoint pool. Each example used four recommended lists plus Keep SP.

| Run | Training owners | Owners per finalist | Races per finalist | Eligible teams used across search |
| --- | ---: | ---: | ---: | ---: |
| 20k CM, Suzuka | 8,006 | 3,536 | 1,768 | 80.3% |
| 20k CM, Kitasan | 8,002 | 3,550 | 1,775 | 80.4% |
| 30k CM, Suzuka | 7,120 | 7,255 | 3,664 | 100% |
| 30k CM, Kitasan | 7,120 | 7,255 | 3,670 | 100% |
| 40k CM, Suzuka | 3,559 | 10,816 | 5,531 | 100% |
| 40k CM, Kitasan | 3,559 | 10,816 | 5,524 | 100% |
| 20k Medium Team Trials or League, Suzuka | 5,874 | 1,392 | 1,392 | 50.5% |
| 30k Medium Team Trials or League, Suzuka | 8,790 | 2,172 | 2,172 | 76.3% |

A CM race uses two rival owners, while the 12-runner points models use one rival owner plus practice runners. Filtering, guests, unsupported skills, smaller downloads and different shops change the denominator. The UI also shows how much of the original public snapshot is represented. Seeing every owner in the search does not cover every possible pairing.

A separate **All eligible teams** comparison over four saved builds, Keep SP and a manual selection used 7,188 matched CM races per list. That is 43,128 races in 4.385 s for Suzuka and 4.240 s for Kitasan. One rival must appear twice with an odd pool. It is chosen from the second half, excluding the last opponent, to preserve disjoint halves. The same six-list exercise in Medium Team Trials took 9.936 s and League took 9.507 s for 86,250 races each. These comparisons keep the original purchase estimates and list identities. Only the comparison statistics change.

## Search design

1. **Sample owners.** For a partial download, draw pages across rank strata with a random circular shift so edge ranks have equal inclusion probability before filtering. For a full download, read each page exactly once. Validate the manifest, deduplicate, exclude guest owners and exact copies, then split nearby ranks into training and two reporting panels. Independently shuffle each deck and exhaust it before reuse. Two trios in a race always have different owners.
2. **Propose legal baskets.** Solve a grouped knapsack under the SP constraint, then try substitutions and randomized full purchases. The prior uses only training owners. Try both sides of a strategy change, activation chains, start triggers, finishing accelerations and cheaper and costlier combinations that enable an evolution. Re-evaluate eligibility per checkout. Popularity affects which lists enter the race. It contributes no points or wins to the result.
3. **Measure marginal impact inside combinations.** Each treatment can supply up to five controls. Use the same opponents, seed, gates, mood and conditions within a block. For a pure deletion, consume the treatment's initialization rolls and omit the purchased effect. Rebuild both legal inventories whenever another tier or dependent evolution changes. Spread controls onto new fields when the pool allows. Give eligible evolutions extra pairs. Impact is the average change from removing that purchase, conditional on the sampled builds. It is not additive across skills.
4. **Race complete builds.** At 20k, 30k and 40k, accelerated CM ace searches reserve up to 4,800, 9,700 and 14,840 races respectively for complete builds. Early rounds mix measured finish times, placement and wins, carrying forward the evidence on shared opponents. The optimizer proposes affordable skill combinations including activators and conditional purchases. Later rounds try nearby substitutions. Team searches protect a personal contender for final testing. Each finalist’s reported rate counts only actual wins on fresh fields. Debuffers keep the separate 4,800, 5,400 and 6,240 race limits. Points searches use an initial balanced subset of the pilot. Smaller CPU searches support successive elimination and crossover. The [fixed-budget best-arm literature](https://proceedings.mlr.press/v51/jamieson16.pdf) motivates allocating effort across alternatives. This bounded search cannot guarantee the global optimum.
5. **Validate on fresh opponents.** Freeze the shortlist before using the reporting outcomes. All purchases, including a manual selection, see the same final fields. Score actual wins or the selected points objective. Selection on the reporting sample can still make the leader's absolute estimate optimistic. The UI distinguishes a measured gap from a clear lead.

### Does the screening rule help?

The screen uses empirical shrinkage inspired by [Dimmery, Bakshy and Sekhon](https://arxiv.org/abs/1904.12918) and recent work on [correlated noise in proxy selection](https://arxiv.org/abs/2610.08194). Center wins and a secondary measurement within each field and strategy group. Estimate the between-build signal using cross-field products, excluding the covariance of same-race sampling errors. A bounded linear predictor combines wins with finish time for an ace, and uses personal wins and time for a team objective with an ace. Flat or unhelpful signals revert to raw wins. Debuffers on a team objective and points formats use their objective directly. This adjustment stops at the screen.

The local sensitivity study used 931,312 simulated outcomes across six saved panels from these two practice shops. Resamples held out other fields for evaluation. The metric is how often four retained lists contain the best of 24 by held-out performance. It is a diagnostic for these panels. Overlap among resamples and reuse of two runners limit generalization.

- At 100 screening fields, across four original banks with 1,250 resamples each, retention rose from 68.0% to 76.7% for personal wins and from 51.4% to 66.5% for team wins. Average shortfall from the best retained option fell from 0.421 to 0.277 percentage points for personal wins, and from 0.728 to 0.458 for team wins.
- Across two additional candidate banks, retention rose from 54.2% to 58.6% for personal wins and 37.9% to 44.8% for team wins. Personal shortfall was essentially flat at 0.405 vs 0.407 pp. Team shortfall fell from 0.479 to 0.332 pp.
- A separate study held back the same evaluation fields across screen sizes, using 530 resamples per bank and objective. At 112 versus 232 fields, average retention rose from 67.4% to 78.8% and average shortfall fell from 0.364 to 0.177 pp. A two-stage cut from 24 to 12 builds after 72 fields reached 80.4% at the latter budget, but did worse at smaller budgets. That study used fixed candidate lists. The new second heat also admits substitutions informed by the first heat and pilot.
- In 20 seeds at three budgets, varying tier costs in both directions generated one previously strong Suzuka list in 57 of 60 searches, up from 24. The analogous Kitasan list appeared in 51 of 60 under either design. Generating a strong list and advancing it are distinct. One controlled 40k run still missed the best 20k list. Preserve a favorite with **Use list** and compare it on fresh fields.

### Paired inference

Use [common random numbers](https://pubsonline.informs.org/doi/10.1287/mnsc.41.12.1935) across lists. A race supplies one paired difference even if two rival teams were sampled. Win probabilities can vary by field. Applying a [finite-population correction](https://arxiv.org/abs/2006.04347) to the number of teams would ignore their interactions and fresh race randomness.

For win-rate differences we use a fixed-size mixture test inspired by [Waudby-Smith and Ramdas](https://arxiv.org/abs/2010.09686) and [Martinez-Taboada and Ramdas](https://arxiv.org/abs/2608.21694). The implementation uses a direct bound for heterogeneous fixed schedules. With independent race randomness conditional on the schedule, let `X_i` be +1 for a gained win, −1 for a lost win, or zero for a tie. Let `d` be the average of the individual means. For each fixed stake `0 < b < 1`,

```text
E[product(1 + b X_i)] = product(1 + b E[X_i]) ≤ (1 + b d)^n
```

The inequality follows from the arithmetic–geometric mean inequality. Divide by the right-hand side to obtain a nonnegative statistic with expectation at most one. Mix stakes with weights set before results are known, test both signs with half the error allowance each, then invert Markov's inequality. The bound needs no identical-probability assumption. It applies at the predetermined sample size. Do not stop early on the strength of an interim result.

- Compare each alternative with the baseline using a Bonferroni correction within the reported metric. The half-panel checks account for both halves. Differences from the selected leader use an all-pairs adjustment among recommendations and the manual plan. Points use approximate paired standard errors. Exploratory skill estimates in the search are per skill. The fixed-list skill check adjusts across purchases for binary objectives.
- These intervals cover simulation noise conditional on the field schedule. They exclude population drift, alternative opponent pairings, model error and repeated user-directed searches. For example, on one earlier panel with 578 gained and 268 lost wins among 2,210 matched draws at alpha 0.0125, the new interval was +9.64 to +18.41 pp, compared with +8.45 to +19.51 pp for separate discordance bounds. The advantage can disappear in all-tie samples.

### Example with Silence Suzuka

In this snapshot 1,588 of 1,906 runners with the same outfit had Fully Focused and 172 had gold Concentration. Those counts describe purchases. The following effects come from separate experiments on the 20k personal-win recommendation.

| Question | Measurement |
| --- | --- |
| What did the purchase contribute across different combinations? | +6.30 pp over 1,063 matched omissions across 99 builds, 132 gains and 65 losses |
| What did removing it do to the selected 16-purchase list? | The full list led by 5.33 pp across 1,764 pairs, with a simultaneous 95% interval of +0.78 to +9.90 pp |
| Should the same list use gold or evolved? | Across 16,384 pairs, personal wins were 21.61% gold and 25.21% evolved, a gain of 3.60 pp (95% interval +2.48 to +4.73). Team wins rose from 48.35% to 49.42%, a gain of 1.07 pp (−0.17 to +2.32). |

The evolution test took 3.365 s for 32,768 full races against all 14,375 eligible teams, using multiple deck passes with fresh seeds. The team result remains uncertain. The two form intervals are per metric. Another legal 16-purchase list yielded +2.52 pp personal wins on the same form-test schedule. The rest of the build matters.

## Engine and transport

- The [source lock](../simulation/source-lock.json) pins the v77 fork, the mechanics patch, the base for the Advisor patch and the prepared source digest. Preparation copies the [Advisor implementation](../simulation/instrumentation/advisor/) into the engine. The selected worker executable is checked against its artifact SHA-256 before launch. The source checkout stays untouched.
- The desktop service caches validated opponent templates, shares identical skill records, interns runner and course records within each request and overlaps encoding and simulation. Training consumes contiguous blocks of omission results without keeping a second full set of pilot outcomes. An older or small-job worker can still receive expanded records on demand.
- The Rust engine performs race initialization, including activation setup, passives, Wit checks, randomized windows and RNG state. The optimized path uses the original float32 timestep, live rivals, ordered updates, pace, blocking, lane dynamics, skill predicates, cooldowns and finish logic. No rival is removed to simplify movement. The Advisor can omit replay frames, histories, unused rank calculations and unused output columns. Popularity-sensitive skills still get the original ranking computation, including the inventory change in a control.
- A shared numerical core runs independent entire races on AVX2 hosts and optional CUDA devices. Batches group courses by distance, overlap CPU and GPU work, restore input order and account for each result. The CPU build uses [precise floating-point semantics](https://learn.microsoft.com/en-us/cpp/build/reference/fp-specify-floating-point-behavior?view=msvc-170) with contraction disabled. CUDA uses separate multiplies and adds, per the [CUDA programming guide](https://docs.nvidia.com/cuda/archive/11.6.0/cuda-c-programming-guide/index.html). A schema generates matching native and Rust layouts.
- The native paths target Windows x86-64. CUDA requires a suitable driver, a GPU of compute capability 8.6 or later, adequate memory and a CUDA-enabled build. Unsupported race state falls back to the Rust evaluator. If device work fails, incomplete entries are rerun on the host. A stalled accelerator request is retried once on a fresh CPU worker with the same packet. Cancellation, invalid replies and integrity failures never trigger that retry. Execution counts are available by hovering over the elapsed time.
- To build without CUDA, set `UMALYTICS_CUDA=0`. To disable both native paths at build time set `UMALYTICS_NATIVE=0`. Set either to `1` to require that build component on a supported Windows host. At runtime, setting `UMALYTICS_ADVISOR_CPU=1` bypasses the device. Setting `UMALYTICS_ADVISOR_REFERENCE=1` bypasses both accelerators.

### Verification

An independent expanded replay compared 200,000 complete race results against the previous pinned v77 worker, SHA-256 prefix `484f64bbbd303ffd`. This was a controlled engine test covering CM, Long Team Trials, League, team/debuffer and manual comparisons. The same 200,000 inputs also exercised compact vs full output, CPU execution and reference execution.

| Worker | Time inside worker | Races/s | Input traffic | Differences |
| --- | ---: | ---: | ---: | ---: |
| Prior v77 | 227.926 s | 877 | 2,632.86 MB | Reference |
| Accelerated v77 | 20.506 s | 9,753 | 88.12 MB | 0 |

The accelerated worker used the GPU for 141,696 races and the native CPU for 58,304. Replaying identical packets exercises the numerical engine independently of search changes. The full replay retained fields usually omitted by the UI. Further validation compared the memory and stream changes against their predecessor on 17 searches totaling 480,000 races. All builds, scores and result identities matched. A new 20,000-race replay from the current 20k Suzuka review result also matched v77 on every returned race field and reproduced the saved builds and scores. Synthetic stress cases on 119 layouts included randomized skill inventories and both field sizes. All 123,760 outputs matched their references, including deliberate repeats to fill GPU batches. Repeats are excluded from throughput and search statistics.

Agreement with a pinned simulator is evidence of implementation parity on those cases. Live game fidelity, unobserved skills and future data revisions require their own checks. The League model still uses practice runners without Hero Skills. Team Trials estimates the modeled activation, start, position and rush awards described in the [README](../README.md).

## Desktop reuse and scope

The v77 fork contains the accelerated Advisor worker. Other callers still have their own output contracts. A saved replay can require a complete ordered trace or a pinned historical inference plan. Returning only Advisor outcomes would discard evidence used for interpreting skills, timing and traffic. The dashboard applies the same principle of sharing immutable inputs while keeping each calculation intact.

* Replay inference reuses time grids, start-dash observations, traffic constraints and gaps for each runner across scenarios. It shares an ordinary trajectory with its inferred counterpart only when no modeled pace or downhill interval could differentiate them. Skill removal, activation, HP, pace and state integration are still evaluated for each scenario.
* The dedicated desktop worker skips browser scheduling delays and the redundant compression of an intermediate replay. It still checks authorization before and after the calculation. The persisted dashboard defers parsing dense trajectories until a runner needs them.
* A hover or keyboard focus lasting 85 ms can preload one saved race. A miss leaves the background queue alone. A click always requests current authorization and checks the content key and capture hash before using any preloaded result. When a dashboard is ready promptly the UI switches directly. A queued calculation shows progress immediately.
* The desktop service checks evidence once per queue pass, uses indexed cache replacements and can open an individual capture without listing the entire library. It checks the installed master digest to avoid downloading the same lookup for each selection. Advisor presentation changes no longer invalidate replay computations.

### Local dashboard check, December 13

Starting with empty, isolated analysis caches, the same ten captured races completed in 48.687 s using the prior inference artifact and service worker and 15.156 s with the updated versions. Both used the updated service host. The earlier concurrent workload is excluded. This measures **time to prepare ten dashboards**, not click latency. All ten used replay inference. A verified simulation or an older pinned artifact can behave differently.

The ten gzip payloads went from 16,351,249 to 10,057,973 bytes. After decoding trajectory strings and expanding shared trajectories, the reference keys, recorded races, runner data, analysis results and tables matched the original ten snapshots. Engine authorization metadata changes with the build and was excluded. The tests also exercise restart reuse, a stale preview, a changed capture, cancellation and purge.

### Public opponent data

Opening Advisor, changing veterans and switching events read the local cache. For races with opponents, Optimize automatically fetches missing teams and checks expired public data. An optional download under Filters supports choosing guest aces before racing. A successful check is reused for 24 hours per event. Team Trials and Custom race work offline. Explicit offline imports stay selected until the user chooses the public source. No owner, capture or local build is sent.

On December 13 the full CM23 transfer took 205.7 seconds, including validation and publication, over 162 provider requests. A refresh of the same fresh cache made no external requests. An unchanged snapshot ID and source digest normally require only a manifest check. The saved dataset records which skills prevented teams from loading. If the engine now supports one of those skills, the next daily or manual check downloads the snapshot again. The rebuilt cache records only skills that are still missing. An unrelated engine update adds no download. Incomplete public samples can be upgraded immediately. The service takes the best lineup per owner and limits feeds above 40,000 teams to a uniformly rotated rank sample. It reports downloaded ranks separately from usable teams after validation.

The progress popup estimates time from completed pages and elapsed time. Hiding it keeps the operation active. Cancelling stops the pending search and requests that the service stop downloading. Each transfer has a separate identifier to prevent delayed cancellation from affecting a later download. If a public refresh fails, the user can run with the saved dataset for that event.

Random ace filters operate on the full local dataset. The picker uses the member's slot in the team record, with runner wins divided by races and team wins divided by the same race count. Missing or inconsistent records never qualify for positive win-rate or race minima. Career wins play no part. A cached snapshot from before this change can lack records until a new snapshot arrives.

Downloads are serialized by the service, with at least one second between request starts and no automatic retries. HTTP 429 and 503 responses impose a cooldown of at least one minute and respect a longer Retry-After. This is per running service. There is no shared quota across installations. One download can require many pages because the provider returns up to 100 trios per page. A failed or cancelled transfer preserves the last complete field.

On December 13, requesting 500 teams from the CM23 snapshot returned 100 of 16,085. The full download needs 161 team pages and a manifest. At the client’s one-second interval, the last request starts at least 161 seconds after the first. The 205.7-second run predates gzip support. Three pages at offsets 0, 8,000 and 16,000 totaled 2,885,781 bytes of JSON and 278,601 bytes with gzip, a 90.3% reduction. This measures payload size only. The service now requests gzip and bounds both compressed and decoded responses. The request count and cooldowns are unchanged.

### Custom race and historical time trials

The [Custom race optimizer](advisor-solo.md) times one runner with GlobalSim, estimates conditional skills against an expected field and compares complete purchases using fresh shared seeds. It works without event downloads. For races with a known opponent sample the CM optimizer can run each full field directly. The two modes have separate models and results.

The original time-trial worker received up to 256 seeds at a time, equipped skill definitions only and no frame output. In a parity check, all 1,152 races matched the full catalog for finish time, exhaustion and first activation timing. This checks the optimization against the same engine. It does not measure agreement with live races.

#### Historical results with base stamina changes

These runs predate HP drain. They used the pinned CPU worker on Nakayama turf 2,000 m, Great mood and 3,200 SP. Times include the search and confirmation runs.

| Practice runner | Stamina change | Races | Builds screened | Seconds |
| --- | ---: | ---: | ---: | ---: |
| UF5 Kitasan Black | 0 | 19,998 | 80 | 4.16 |
| UF1 Silence Suzuka | −200 | 19,998 | 80 | 3.98 |
| UF4 Oguri Cap | −100 | 19,998 | 80 | 4.17 |
| UF4 Oguri Cap | −100 | 199,999 | 374 | 38.80 |

The longer Oguri search covered all 591 feasible two-skill combinations across the screened lists. It sampled 374 of 5,507,021,022 legal builds. Each finalist ran 15,662 fresh seeds per condition. Under stress, the fastest averaged 94.739 seconds and exhausted in 5.39% of runs, up from 0.54% at normal stamina. The second averaged 94.760 seconds and exhausted in 2.14%, up from 0.19%. These rates reflect a reduction in base stamina before the start. They cannot estimate the effect of a particular debuff at a particular time.

## Reproducing the checks

Use an isolated data directory containing a completed practice optimization and its cached opponents. The measurement script copies the inputs to a temporary folder, restores the saved seed and reports whether the full recommendation rows and skill scores match. A budget override can intentionally change the results. Run once without saving packets when measuring wall time. Saving packets adds I/O. Keep these files local and outside source control because they contain runner builds and skill lists.

```powershell
python -B scripts/measure-advisor.py .cache/speed-full
python -B scripts/measure-advisor.py .cache/speed-full --budget 30000 --fresh --repeat 3 --max-seconds 5
python -B scripts/measure-advisor.py .cache/speed-full --save-packets .cache/measure.jsonl
python -B scripts/prepare-simulator.py --source ../globalsim-v77
python -B scripts/profile-advisor.py --profdata .cache/llvm-profdata.exe --packets .cache/measure.jsonl
python -B scripts/benchmark-advisor.py .cache/advisor-pgo/release/umalytics-globalsim-worker.exe $baseline .cache/measure.jsonl --full
python -B -m unittest discover -s tests/globalsim
```

Each repetition starts a new worker on the loaded field. `--fresh` uses new random seeds and leaves `matchesPrevious` null. `--max-seconds` tests every unrounded service time and exits with status 1 if any runs exceed the limit.

Set `$baseline` to the earlier v77 executable with Advisor support. Use a fresh path for each packet capture. The profiler needs the matching LLVM profile utility and the locked Cargo dependencies available offline. It trains the compiler on at most 256 rows from each of the first four requests. Use `-AdvisorTrainingPackets` and `-LlvmProfdata` for a locally profiled desktop build. Regular builds do not depend on private training data.
