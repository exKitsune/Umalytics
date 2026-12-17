# Custom Advisor repeatability

December 2026 · balanced, mixed field · Custom races

## Custom 16 · stamina, ranking and close decisions

The primary measure is the personal win rate of the first recommendation on fresh nine-runner GlobalSim fields. Team wins, exhaustion and full spurts are secondary checks. Custom itself runs only the focal runner. It uses the installed models to estimate field effects. It cannot observe a real win in a Custom search.

### Matched results at 40,000

We compared 108 different shops from CM16–23 with 62 distinct card IDs. Every search started without prior recommendations. Each pair used the same runner, shop, course and search seed. After freezing the two picks we evaluated them on 4,096 matched fields per shop, alternating original and rotating teammates. Equivalent purchases share the same result. These are simulator outcomes, including on historical teams moved to alternate courses. They are sensitive to the simulator, the skill catalog and the historical mix of runners.

| Sample | Shops | Custom 15 personal WR | Custom 16 personal WR | Change | 95% shop bootstrap interval |
|---|---:|---:|---:|---:|---:|
| All, including development | 108 | 31.879% | 31.998% | +0.120 pp | −0.025 to +0.304 pp |
| Last group, untouched during tuning | 24 | 29.668% | 29.658% | −0.010 pp | −0.230 to +0.220 pp |

In the full panel 87 first picks were identical. Of 21 different picks, 19 were already finalists in Custom 15 and two were eliminated at the final cut. The new pick won more often in 13 shops and less often in eight. One shop accounted for 306 of 529 net gains. Removing it drops the estimate to +0.051 pp. Team WR increased from 45.709% to 45.795%. Empty HP increased from 18.376% to 19.375%. In the last group alone, team WR changed by −0.004 pp and depletion by +1.826 pp. There is no demonstrated general win-rate improvement. The intervals resample paired shops, including ties, and do not cover uncertainty about future events or changes in game mechanics.

The 442,368 matched fields produced 6,454 wins gained and 5,925 given up. Of the gains, 3,459 came from second place. In 1,041 gains only the new choice ran dry. In 610 losses only the new choice ran dry. When only the previous choice achieved a full spurt, the exchange went the other way, with 75 gains and 364 losses. These are descriptions of changed outcomes. They do not isolate the causal effect of stamina or of a single skill.

### What the search uses

* We compared changes on 528 archived runners, each with 40 fixed purchases on the historical course and 40 on another course. The 42,240 measurements are development data. A larger linear correction trained on score components failed to show a reliable advantage. We kept the installed weights. In Balanced, up to half of the corroborated stamina penalty now depends on the frequency of early depletion and the unconditional mean distance left at depletion. The discount fades when estimated field exhaustion exceeds 50%. The safety and upside preferences retain their own weights. Fixed stress uses measured trials.
* When the second heat has at least 16 builds and 96–511 runs each at a budget of at least 30k, spend three quarters of each allowance first. Use the uncertainty in finish times to widen the score window around third place. Retain the top three and competitive specialists for average, peak, slow tail and stamina. Limit the second block to 32 builds. Keep the same random skill slots and merge the two blocks before taking quantiles. Unused allowance stays available for confirmation. The median 40k case here ran 114 initial draws and gave 29 builds another 70 each. Every finalist gets the same independent confirmation draws.
* When two Balanced finalists are within .015 model units, consider the faster purchase only if it beats the matched mean by more than both 10 ms and the simultaneous error margin. It must be at least as fast at the median and in both tails, with no increase in measured depletion or reduction in spurt affordability. Estimated field exhaustion must improve by at least 12 percentage points and twice the largest typical forecast error. Automatic pressure checks zero and one debuffer when possible. This rule changed two development picks and no picks in the last 24 shops. Its independent value is still uncertain.
* The comparison sets a common fast-finish target at the lower quartile of the first 128 times per build pooled across the lineup. Exclusive hits and shared hits use only subsequent matched draws, with at least 256 required. This is a descriptive speed benchmark. It has no vote in the ranking and is unrelated to the opponent win count. Re-running a comparison with a different set of builds can change the target.
* No new model files, per-player training or opponent downloads are needed. Each search retains aggregate counters and current-round timing samples. The full-field reversal audit runs offline only.

### Budget and repeatability checks

Five sequential 40k replays of CM16/17 shops on this Ryzen 7 7800X3D took 3.62–3.92 seconds, median 3.76 seconds. The timer includes worker shutdown and excludes loading reference data and UI work. Replaying fixed seeds reproduced the measured scores, finalists, draw counts and times. This checks determinism only. Changing seeds can change the winner.

| Shop | 40k personal WR | 400k personal WR | 400k builds screened |
|---|---:|---:|---:|
| Earlier 4,270 SP example | 31.79% | 31.27% | 700 |
| CM16 | 35.13% | 35.13% | 718 |
| Alternate CM19 | 11.19% | 10.97% | 707 |
| Alternate CM22 | 60.38% | 64.17% | 698 |

Each row uses 8,192 new matched fields. These four checks used 32–43 seconds for 400k while other studies were running. The earlier 400k recommendation scored 28.67% on the same draw as the new 31.27% result. The two 400k variants differ in multiple purchases. More races change the pilot inputs and candidate pool. The 40k winner still went untested at 400k on this example. Keep 40k as the default.

For future comparisons, use the [paired command below](#how-to-repeat-a-budget-comparison) with independent output directories. The script reports shop-weighted changes, a paired shop bootstrap interval and gained/lost breakdowns. In `check.reversals`, the `starts` counts are grouped by the reference finish and depletion status. Each gain or loss appears once per grouping. Do not add the HP and spurt columns together. Skill counters record activations unique to one side of a reversal, including shared skills that activated only on one run. Without `--winners-only` the two leading builds are also measured against their shared legal purchases. Keep private results local.

The development groups used 26 historical and alternate shops, 26 more including randomized hints and tighter budgets, and 32 including overlapping purchases. The last group used three different shops per event. CM16 and CM17 were excluded from the training corpus, but have been used for previous search evaluations. Future promotion decisions need fresh event data and separate search seeds.

## First-run candidate generation

Custom 15 uses results from the current search alone to suggest additional purchases. After measuring complete builds it fits a small regularized linear model on the selected skills. The prior comes from matching each pilot build with and without individual purchases. An intercept absorbs the runner's baseline. We limit the influence of severe stamina failures and leave effects unchanged for skills with no variation in the first round. The coefficients are temporary and have no direct vote in the final ranking.

A grouped knapsack solver proposes the next best allocations under the fitted values. It splits alternatives by the first changed skill group, including the choice to skip a group, and reuses optimal completions for the remaining SP. This can find a trade that requires replacing several skills at once. Only the additive proposal order is exact. The existing filters, inventory, prerequisites, evolutions, screening and fresh confirmation still determine the result. No prior optimization, model download or extra race budget is required.

The extra proposals apply to non-exhaustive field searches of at least 30k races, with at least 24 initial builds, at most 108 eligible offers and at most 8,500 spendable SP. The second round can use up to 21% of the screening allowance, previously 16%. That leaves fewer races per finalist. The limit on distinct proposals scales with budget and is bounded for large shops. The search details show how many extra proposals actually raced.

### How we checked the change

The development panel used six randomized courses, six constrained End Closer shops and two historical CM16–17 shops. The second panel used six different randomized cases and eight more historical CM16–17 shops. Both panels used source events CM16–23 and excluded Mr. C.B. No previous purchases were nominated. Each configuration ran one fresh seed per development shop and two per second-panel shop at 40k. The 400k comparison used the 14 development shops only.

We froze the top two per search and ran two independent groups of 1,536 matched nine-runner races per distinct list. The top recommendations then faced two more groups of 2,048 with only the winners nominated. Each recommendation saw 7,168 fields in total. Half used original teammates and half rotated allies. The same GlobalSim engine ran both stages. The Custom optimizer never saw evaluation lineups. A different union of skills can change random assignments, so compare arms within the same evaluation. These are simulated rates against sampled historical teams. They cannot establish real game WR or performance on a future scenario.

For coverage, choose the strongest observed nomination on one of the first two panels and score on the other, then reverse. Count every seed in each direction. These checks share shops and targets. For WR, average seeds per shop before weighting shops equally. Intervals use 20,000 paired bootstrap resamples of shops and are exploratory given the small panels and multiple variants tried.

### First-run results

| 40k search | Previous personal WR | Updated personal WR | Change in percentage points |
|---|---:|---:|---:|
| 14 development shops | 36.75% | 36.63% | −0.12 |
| 14 additional shops | 25.83% | 26.20% | +0.37 |
| All 28 shops | 31.29% | 31.41% | +0.12 |

The combined 95% interval was −0.08 to +0.34 points. Team WR rose from 45.54% to 45.65%. The updated search retained 4,703 of 4,704 previous candidates across 42 runs. Of 505 new lists, 46 reached the finals and nine won their search. On the second panel the average absolute personal WR gap between seeds fell from 1.93 to 1.32 points. Only one of 14 shops produced identical winners across both seeds in either version. The strongest observed nominee was missing from 15 of 56 checks, down from 22. The prior version lost two at the final cut and the new version lost twelve. Better generation increases pressure on the shortlist.

### What 400k buys

| Updated search on 14 development shops | 40k | 400k |
|---|---:|---:|
| Median builds screened | 124 | 698 |
| Median finalists | 5 | 9 |
| Median confirmation races per finalist | 1,392 | 7,447 |
| Strongest observed nominee generated | 15/28 | 22/28 |
| That nominee reached the finals | 13/28 | 18/28 |
| That nominee ranked first | 9/28 | 6/28 |
| Personal WR | 36.63% | 36.75% |
| Team WR | 49.25% | 49.44% |
| Ran out of HP in evaluation | 19.06% | 15.07% |

After adding the winners-only rematches, the difference in personal WR was +0.13 points, with a 95% interval from −0.50 to +0.67. Six shops improved, four tied and four regressed. Team WR changed by +0.19 points with an interval from −0.24 to +0.60. In the first 3,072 fields alone the personal difference was −0.04 points. The sign is unstable. The old 400k search scored 36.81%, with the same top purchase as the new 400k search in 12 of 14 shops.

Five serial replays on a Ryzen 7 7800X3D with the native worker used 3.35–4.71 seconds at 40k and 24.53–34.40 seconds at 400k. Medians were 4.04 and 27.39 seconds. The clock includes worker shutdown, excludes loading the local references and UI, and covers Custom single-runner calculations only. Each replay reproduced the candidate order, samples, aggregate results and rankings. Other checks ran concurrently and were excluded from this timing comparison.

The larger budget changes pilot contexts and seed consumption. Seven of 14 larger searches never tried the same-seed 40k winner. A prototype that forced Thorough finalists through a second search within the same budget lost 0.74 points against the revised 40k search in its own paired panel. It changed the draws available to the second search and reserved slots for earlier finalists. We dropped that design.

One 4,270 SP case illustrates the ranking problem. The 400k choice bought Swinging Maestro and Graceful Gait in place of Homestretch Haste and Superb Gait. It reached zero HP in 4.76% of races versus 38.55%, yet personal WR fell from 32.24% to 29.38%. This is a whole-build comparison. It cannot attribute the loss to either purchase alone. Future checks should distinguish depletion after a winning lead from an early loss of speed, and measure the effect on wins before changing recovery weights. Keep 40k as the default.

### How to repeat a budget comparison

Use separate output directories with the same inputs. The example below compares only the selected purchases on fresh fields. For stage diagnostics use `--seeds 2` in a separate run. The private test panels also included specially discounted shops, so the example will produce different numbers.

```powershell
python scripts/study-advisor-traffic.py $archive $withheld $bundle $small held 16 17 --count 4 --budget 40000
python scripts/study-advisor-traffic.py $archive $withheld $bundle $large held 16 17 --count 4 --budget 400000 --compare $small --winners-only --draws 4096
```

## Earlier 40k study

### Where good builds disappear

This study used 34 shops across CM16–23, covering 26 outfits. Six constrained End Closer shops and twelve randomized courses stress-tested generation. Sixteen shops used historical CM16–17 courses outside the fitted events. Mr. C.B. was excluded. Historical courses used for repeated development checks are regression cases and cannot certify future performance.

Each shop ran four independent searches. The strongest two purchases from each search formed a frozen pool. Each pool faced two independent panels of 1,536 nine-runner fields from withheld teams, alternating original and rotating allies. We chose a target on one panel, evaluated it on the other, then reversed the roles. Both directions reuse the same shops. The target can lose on the second panel. An unobserved build could beat everything in the pool.

| What happened to the target | Comparisons | Average personal WR gap contributed across all comparisons |
|---|---:|---:|
| Never generated | 133 | 0.504 pp |
| Eliminated in first heat | 1 | 0.003 pp |
| Eliminated before finals | 12 | 0.042 pp |
| Finalist ranked lower | 65 | 0.184 pp |
| Recommended | 61 | 0 pp |

The estimated gap was 0.73 percentage points. Roughly 63% of the 211 misses came from generation. Exact list differences often meant only a few skill changes. The before/after figures below use the same opponent panels for both versions, which can produce different absolute rates from the target analysis.

## What repeated searches can reuse

We gave each of three later seeds the first seed's two leading purchases as ordinary nominations. Each had to survive the same scoring, cuts and fresh confirmation as any new proposal. No previous outcomes or pilots entered the decision. Each shop saw the same first list for all three repeats. This tests one-step reuse from a common starting point. Long chains of repeats could reinforce a weak start.

| Measure | Independent | Recheck previous top two |
|---|---:|---:|
| Identical winners across six seed pairs per shop | 47/204 | 71/204 |
| Mean shared skill fraction, twice the intersection divided by total lengths | 88.3% | 90.5% |
| Previous winner reached finals | 32/102 | 67/102 |
| Mean absolute personal WR difference across seed pairs | 1.02 pp | 0.90 pp |
| Personal WR on the three repeat searches | 28.16% | 28.24% |

The WR difference was +0.08 pp with a 95% shop bootstrap interval of about −0.13 to +0.34 pp. The repeatability advantage is the reason for keeping the change. There is no demonstrated average WR gain. The first search has no prior list. The local client only reuses the immediately preceding optimization when the setup, runner, shop, skill rules and budget match, at 30k or more with a pack. It retains no additional opponent records.

Six competing search designs failed the average WR check on the initial twelve development shops. Balanced initial inventories measured −0.14 pp, sampling subsets of the skill estimates −0.20 pp, twice as many contexts at fewer draws each −0.71 pp, sharing some initial random draws −0.99 pp, downweighting unusual gains −0.51 pp and increasing the build limit by half −0.33 pp. Treat these small-panel figures as exploratory. A faster best decile with no increase in exhaustion also failed to break near ties reliably on 14 further shops. These approaches remain outside production.

All arms used the 40k option. The search left zero to five races unused to maintain equal sample counts. Across the baseline, six alternatives and one-step repeats the study ran 558 searches and 22,318,673 races before independent evaluation. The change removing an extra finalist nomination for unused SP was made separately during testing. The results describe the tested variants, including that change on the 14 further repeat cases.

## Run a fresh audit

Use the private data folders and prepared worker described in the retraining notes. Choose an empty output directory for each change. The example below produces a new four-seed audit over the historical panel. It does not recreate the exploratory shops.

```powershell
python scripts/study-advisor-traffic.py $archive $withheld $bundle $out held 16 17 --count 4 --seeds 4 --draws 1536
```

The JSON contains each heat, final order, purchases, independent counts and the stage of each miss. Keep it local. Compare one shop at a time, then weight shops equally. For a release check, reserve untouched events and rotate the starting seed before deciding to change the policy.

## Why a catch-up skill missed

The instrumented CM worker records a nine-bit rank mask over every straight during the last spurt, before skills fire. It also reports whether each watched skill passed initialization. Only a single supported branch with the matching distance and two order-rate bounds qualifies. A missed skill counts as a Wit failure only when the runner reached the required range. Skipping over the range or having no eligible straight stays separate. Reference fallbacks without observations are omitted. Custom uses field estimates and cannot observe a runner's place against rivals.

A separate example used a single 2,946 SP Mr. C.B. build on CM23. Removing only All I've Got across three fresh 20,000-pair checks reduced personal WR from 21.12% to 18.92%. It activated in 48,664 of 60,000 races. In the 1,496 races spent above the range the runner always won. In the 6,267 races spent below it the runner never won. Another 3,573 missed the Wit check in range. These are conditional observations on this setup. They do not predict the effect of adding acceleration.

A 20,000-pair substitution for Uma Stan gave All I've Got a +0.50 pp personal advantage, with a paired interval of −0.35 to +1.34 pp. Against After-School Stroll the advantage was +2.55 pp, with a range of +1.97 to +3.13 pp. Compare on identical draws within each experiment. Changing the union of skills can change random assignments across experiments. A rematch of two different lists measures the whole purchase, even on runs where a particular skill activated.
