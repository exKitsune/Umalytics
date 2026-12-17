# Traffic and the value of a complete build

Custom 13 keeps the existing fitted models. It adjusts the chance of meeting certain traffic conditions and spends part of the existing search budget checking whether acceleration still helps in a complete build. The version change invalidates earlier Custom comparisons. All event archives and individual runner results stay local.

## When to trust the timing curve

When a field forecast is close, two different questions matter. How often does the skill get a chance to activate? How much time does it still save alongside the other purchases?

* In a mixed nine-runner field with automatic composition, the expected effect of early speed and passive bonuses adjusts selected lead, rank and crowd checks. Each estimate excludes the skill itself. An adjustment can move an estimate at most 48% of the way toward zero or one. Hard gates, roster checks and activation chains keep their own rules. Tests of continuous position requirements gave conflicting results across strategies, so those do not get a blanket penalty.
* From a 30,000-race budget upward, the search can repeat a paired removal test for a conditional acceleration purchase that differs across finalists. A timing run can only measure effects that actually activate there. The test uses the leading complete candidate containing the purchase, with the other purchases held fixed. It uses 96–256 draws per arm and at most 15% of the remaining budget. Small differences relative to sampling error receive little or no weight. The same revised estimate is shared across finalists using this form. The final comparison uses fresh draws.
* A faster build can break a close tie only with balanced risk, automatic mixed opposition and no extra stamina stress or specified debuffer count. The field score gap must be below 0.03. The displaced side must lose over 20 ms more estimated acceleration benefit on recheck. The challenger must win at least 55% of paired timing runs, clear the paired mean error margin, gain at least 10 ms at five points across the curve and add at most one point of exhaustion. These are experimental decision thresholds. Held-out results have yet to establish how often this rule helps.

## 40,000-race study

The main comparison used 24 runners on CM16 and CM17 and 24 on 21 other courses, with 34 distinct outfits in total. CM16 and CM17 were outside model fitting but have been inspected before. Random courses matched the surface and distance class of the source event. Stats, available purchases, weather, going, season and time varied. Opponents came from held teams in the source event, so the random-course tests measure transfer to a different track with historically plausible runners. The field on a future event can differ.

Each search had 40,000 race slots. Equal samples across finalists can leave a few slots unused. Recommendations were frozen before 4,096 additional matched nine-runner races per checkout. Half kept the original teammates and half used rotating partners. The same GlobalSim engine evaluated every build.

| Panel | Personal before | Personal now | Team before | Team now | Exhaustion before | Exhaustion now |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CM16 and CM17 | 18.97% | 19.04% | 36.39% | 36.43% | 21.13% | 21.50% |
| Random courses | 30.37% | 30.36% | 45.59% | 45.61% | 15.76% | 15.61% |

The top checkout changed in 6 of 48 shops. The mean personal gain was 0.026 percentage points with a descriptive standard error of 0.079 points across shops. A clear overall improvement has yet to be demonstrated. At Niigata 1,400 m the revised recommendation reduced exhaustion by 3.64 points but lost 2.66 points of wins. In one historical race exhaustion rose by 12.16 points for only 0.37 points more personal wins. These are important failure cases for the stamina model.

Among the 17 selected skill estimates that visibly changed by at least three percentage points, mean absolute activation error fell from 20.93 to 17.43 points. Fifteen moved closer. Eight observations involved the same skill, so this is limited evidence. This compares initial and revised forecasts for the same winning inventories.

Four additional checkouts in each main shop randomized mechanical skill values and favored a different kind of purchase. Mean personal win rates were 10.73% for traffic, 11.14% for acceleration, 13.67% for recovery and 10.82% for speed, against 24.70% for Custom. These deliberately simple builds are stress tests. They do not represent the event optimizer or another service.

Two more panels added competing late acceleration options, with and without varied hint discounts. Across all four panels there were 96 shops, 51 distinct outfits and 38 courses. Some runners recur. Nineteen searches spent 14,848 races in total on complete-build rechecks, within the 3,839,802 search races. The timing tiebreaker did not change first place in these 96 searches or in 15 additional restricted shops where most purchases were fixed.

## Testing tight budgets on other End Closers

A targeted follow-up reused 16 End Closer setups across ten outfits and eleven courses. Each got additional compatible corner speed and late acceleration offers, randomized hints and 62–78% of its initial budget. Rechecks ran in nine, changing the top checkout in two. Both were Oguri Cap outfits. These are selected examples and share a character, so they give limited evidence about transfer. In fresh 40,000-race comparisons of each fixed checkout against the same lineup draws, the results were as follows.

| Setup | Without the complete-build recheck | With recheck | Fresh search seed |
| --- | ---: | ---: | ---: |
| Hanshin 2,200 m, 2,581 SP | 27.55% | 32.98% | 28.61% |
| Kawasaki 1,600 m, 2,255 SP | 21.98% | 27.58% | 27.58% |

The initial recheck changed the search estimates directly in these two cases. Neither required the timing tiebreaker. On eight further 40,000-race searches at Hanshin, the strongest checkout did not return among the finalists. The new recommendations averaged 28.48% in another matched test with 4,096 draws against 26.78% for the original baseline and 32.57% for the best previous checkout. One of these eight used the timing tiebreaker for a different acceleration purchase, From the Brink. Its winner beat the displaced build 31.29% to 29.62% on 40,000 fresh matched draws. Reproducing strong candidates across seeds remains a larger issue here than choosing between two close finalists.

## How a build wins

For each of the 48 main shops, freeze the two leading finalists. Make a third checkout containing their shared purchases, keeping the lower tier where they disagree on an upgrade. Replay the three together. Count how many losses each finalist converted to wins, and how many wins it gave up. The difference between those counts must equal the net win change. Each comparison shares opponents, seeds and a common schedule of skill rolls. Adding or removing arms can change that schedule, so compare results within a panel.

* In 39 of 48 cases the finalist creating more wins also gave up more wins. In 14 cases the stronger finalist won by protecting more of the shared build's wins despite creating fewer. The first recommendation won 27 of 48 comparisons, with an average lead of 0.20 points and a standard error of 0.24. The quicker timing mean identified the higher personal win rate in 25 of 48. Small differences can easily be simulation noise.
* In a separate development sample of 519 runners, matched skill omission tests showed why activation alone can mislead. Nimble Navigator activated about 48% of the time and changed 2.36% of outcomes. About 89% of the changes were gains. Uma Stan activated 70% of the time and changed 6.38% of outcomes, of which 59% were gains. The skills appeared on different runners and tracks. This comparison cannot rank them for a specific shop.
* A separate test used synthetic rivals built from perturbed finalists with strategy-incompatible skills removed. On 24 shops, choosing by their win rates gained 0.15 points with a standard error of 0.24. Always choosing the fastest timing mean lost 0.93 points. Neither policy is enabled.

The next evaluation should reserve a new event before observing any outcomes. Score calibration by condition family, early pace and strategy. Compare the value of a purchase against its actual downgrade and estimate gains and losses separately, especially when a recovery reduces exhaustion but costs speed. Require improvement across multiple independent runners before broadening the tiebreaker.

## Repeating the study

Use private directories from the [Custom study](advisor-solo.md). The archive supplies local snapshots, training splits and reference data. The withheld directory supplies the older CM snapshots. The bundle must support aligned tier draws. Run the baseline first, then use a separate directory for the candidate. Use the same event order, count and exclusions on each side.

```powershell
python scripts/study-advisor-traffic.py $archive $withheld $bundle $baseline random 18 19 20 21 22 23 --count 4 --exclude 1057
python scripts/study-advisor-traffic.py $archive $withheld $bundle $candidate random 18 19 20 21 22 23 --count 4 --exclude 1057 --compare $baseline
```

Use `held 16 17 --count 12` for the historical panel. For the two additional panels replace `random` with `overlap` or `discount`. The exclusion above keeps the diagnostic character out of the sample. The script stores local per-case results. In `check.flips` the two counts are gains and losses versus the previous recommendation. In `check.swaps` they are gains and losses versus shared purchases for each finalist. Repeating a completed panel checks the code, input and comparison fingerprints. The optional diagnostics run outside the search budget and require no live API requests.
