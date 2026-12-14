# Does choosing for Team actually win more races?

See the [cross-event study](advisor-transfer.md) for the current purchase model, held-out aces and matched comparisons.

[200 shops](advisor-repurchase-shops.csv) · [Purchases and results](advisor-repurchase.csv) · [All finalists](advisor-repurchase-finalists.csv) · [Changes of winner](advisor-repurchase-outcomes.csv)

**The old Team search lost 0.173 percentage points of team wins to Runner. The revised gap was 0.002 points.** The two revised objectives now share a shortlist. They picked the same list for 137 of 200 aces. When choosing for an ace, use Runner for personal wins. Team still measures whether anyone on the trio wins. Neither choice has a demonstrated team advantage over the other in this sample.

**The old 3,200 SP benchmark answered a different question.** It tested a fixed spending limit. It underfunded 97 of the original 100 aces and overfunded three. This rerun prices each original inventory from scratch. The prior [fixed-budget comparisons](advisor-cross-engine.md) stay separate. No old recommendation or win rate was carried forward.

## One fair swap budget per ace

Each runner kept her stats, strategy, event aptitudes, fans, native level-five unique and two teammates. The shop contained all of her original paid skills, prerequisite tiers and at least 23 alternatives, including both plausible and low-value skills. There were 40–56 choices. With level-zero hints and no Fast Learner, the budget was the exact cumulative price of the original endpoints. An observed evolution cost the price of its underlying gold, including any prerequisite. The shop provided the same evolution opportunities for both searches. Every original inventory round-tripped to the recorded skills. The 200 budgets ranged from 2,540 to 5,210 SP, with a median of 3,650 and a mean of 3,732.95. Actual career hints and other discounts are unknown.

The sample contains the original 100 CM23 aces and 100 additional aces drawn at random within event and strategy from older &#72;akuraku archives. Each came from a different source trio. All 200 outfit, stats and skill combinations were distinct, representing 52 characters and 63 outfits. There were 50 aces per strategy. Eligibility required compatible data, a single level-five unique, A or S in the three relevant aptitudes, no Runaway and no debuffer flag on the focal runner. The extra cases used a shuffled pool per strategy, limiting repeats of the same outfit and excluding the earlier pilot teams. This is a balanced benchmark. It gives a different mix of runners and events from a random live lobby.

Thirty-six aces had at least one purchased skill incompatible with their event or style. Their budgets include the original cost. Among the other 164, revised Team gained **0.317 pp** over old Team (95% paired interval +0.144 to +0.497). Among the 36 it lost 0.094 pp (−0.365 to +0.195). The advantage over old Team therefore survived the removal of easy replacements. The large jump from recorded to optimized builds includes hypothetical shop access and unrestricted repurchasing.

## Independent GlobalSim results

Each cell is personal WR / team WR. These rates come from 4,096 fresh matched races per distinct build per ace. The table weights each ace equally.

| Purchase | CM23, original 100 | CM18–22, added 100 | All 200 |
| --- | ---: | ---: | ---: |
| Original inventory | 13.823 / 33.915 | 13.719 / 33.913 | 13.771 / 33.914 |
| Old Runner | 21.572 / 39.151 | 21.250 / 38.962 | 21.411 / 39.057 |
| Old Team | 21.251 / 39.011 | 20.650 / 38.756 | 20.951 / 38.884 |
| Revised Runner | 21.695 / 39.221 | 21.416 / 39.037 | **21.556 / 39.129** |
| Revised Team | 21.571 / 39.202 | 21.326 / 39.052 | **21.449 / 39.127** |

| Change | Mean, pp | 95% paired interval | Aces higher / tied / lower |
| --- | ---: | ---: | ---: |
| Old Team minus old Runner, team WR | −0.173 | −0.306 to −0.041 | 64 / 42 / 94 |
| Revised Team minus revised Runner, team WR | −0.002 | −0.071 to +0.067 | 33 / 137 / 30 |
| Revised Team minus old Team, team WR | +0.243 | +0.089 to +0.399 | 107 / 29 / 64 |
| Revised Runner minus old Runner, personal WR | +0.145 | −0.019 to +0.309 | 83 / 46 / 71 |
| Revised Team minus old Team, personal WR | +0.498 | +0.315 to +0.685 | 116 / 28 / 56 |

### Why Team fell behind

1. **Different finalists.** The old objectives had zero common finalists on 93 aces, and their winning list matched just 41 times. Keeping the old Runner shortlist and reranking it on team wins moved team WR from 39.057% to 38.979%. Moving from there to the old Team shortlist reduced it again to 38.884%. That attributes −0.078 pp to selection and −0.095 pp to the shortlist in that order. Reversing the order gives −0.102 pp for the shortlist and −0.070 pp for selection. The individual effects are uncertain even though the total gap was detectable.
2. **The observed winner was often lucky.** Of the old Runner shortlists, 69 changed winners when reranked for Team. Among those switches the chosen build led by 0.531 pp in the selection races and trailed by 0.225 pp in fresh races. On the old Team shortlists, 71 switches went from +0.738 to −0.198 pp. Choosing the largest of several noisy estimates tends to exaggerate the apparent lead. The same effect remains on the revised shortlist, with 63 switches going from +0.454 to −0.006 pp. A close result deserves a close-call label.
3. **Teammates change the signal.** A teammate can rescue a loss or take a win that the ace would otherwise get. Old Team lost 3,772 personal wins relative to old Runner. Teammates made up 2,357, leaving 1,415 fewer team wins. Revised Team lost 877 personal wins and teammates made up 861. Of 819,200 matched races, the change to revised Team converted 35,494 losses to wins and 35,510 wins to losses. Another 19,782 wins moved between the ace and a teammate. Those transfers contributed zero team wins.

The old gap was −0.224 pp for 150 aces without a debuffer teammate, −0.072 for 37 with one and +0.131 for 13 with two. This is consistent with noisy credit from teammates who also win. The groups differ in other ways, so the breakdown cannot prove the mechanism.

### What changed in Advisor

- In accelerated, non-enumerated CM ace searches using Thorough or Custom at 40k and above, both objectives now share early race evidence. Screening combines personal and team signals, protects a contender for each objective and uses the opposing runner's own results when learning ace proposals. Finalists are ranked by measured wins for the requested objective. The displayed win rates receive no model bonus.
- A small regularized fit uses only earlier whole-build results, centered on the common builds in each round. It adjusts the paired skill estimates and discounts evidence from repeated leaders. A grouped knapsack can downgrade several purchases to fund an upgrade. The search proposes up to six additional lists, including alternatives that force a different tier. Shops with over 128 eligible choices skip the extra fit. Exact enumeration, small runs, debuffers, LoH and Team Trials retain their existing paths.
- The mean number of distinct screened purchases rose from 101.46 for old Team to 105.40. The revised search included 170,282 of 170,283 feasible two-skill combinations across shops. Case 98 saw the remaining combination only in the pilot. Coverage means the two skills appeared together at least once. It says nothing about the precision of a synergy estimate or coverage of larger combinations. The legal purchase counts ranged from 192 million to over 52 trillion.
- Each revised finalist got 3,801–4,240 fresh selection races within the 40k allowance. A separate exploratory rule that mixed team wins, personal wins, time and place gained just 0.010 pp over revised Team (−0.043 to +0.062). The default still orders finalists by actual victories. A link in Team results identifies a different personal leader and shows the observed tradeoff when there is one.

These changes were tested together. The reranking controls isolate some shortlist and selection effects. They do not measure the independent contribution of each search change.

### Transfer between courses

| Course | Aces | Old Team minus Runner, team pp | Revised Team minus Runner, team pp | Team improvement, team pp | Runner improvement, personal pp |
| --- | ---: | ---: | ---: | ---: | ---: |
| CM18 Hanshin 1,600 m | 24 | −0.237 | +0.122 | +0.738 | +0.610 |
| CM19 Kyoto 2,200 m | 16 | −0.357 | −0.049 | +0.381 | +0.026 |
| CM20 Nakayama 2,500 m | 20 | −0.079 | −0.028 | +0.114 | −0.038 |
| CM21 Chukyo 1,200 m | 20 | −0.035 | +0.084 | +0.251 | +0.355 |
| CM22 Tokyo dirt 1,600 m | 20 | −0.343 | −0.088 | −0.077 | −0.240 |
| CM23 Nakayama 2,000 m | 100 | −0.140 | −0.019 | +0.191 | +0.123 |

The added 100 showed a +0.296 pp team gain (+0.077 to +0.523). Dirt is a useful target for a fresh event. Twenty cases are too few to justify a special rule. Examples below were selected after observing the largest gains and losses.

- **103 · Oguri Cap, 3,610 SP.** Revised Team rose from 48.90% to 53.03% team WR. The purchase moved from Focus to Concentration and added Nimble Navigator, Homestretch Haste and a higher tier of Fall Runner. It dropped several other purchases to pay for them. The uma.moe list scored 53.47% in the same GlobalSim races.
- **52 · Mr. C.B., 4,060 SP.** The only skill difference between the Team lists was replacing Earth's Blessing with Ramp Up. Team WR fell from 51.73% to 48.85%. The revised Runner pick scored 49.90%. Even the shared search can discard a better list.

## What uma.moe confirms

The [uma.moe optimizer](https://uma.moe/simulator/skills) supplied **174 fresh purchases** for cases 1–173 and 181. Its live SP input, offer names, prices, stats, aptitudes, fans, running style, no Fast Learner and course were checked. A separate preview field in the original import template displayed 3,200 SP. The live input held the individual budget and 166 purchases actually spent more than 3,200. The export script now sets both fields. Each list passed a local price, tier and evolution check. The optimizer's displayed personal forecast is saved separately. It uses its own search budget and opponent selection. There was no equivalent 40,000-race control there.

| Matched comparison | Aces | Revised Runner minus uma.moe, personal pp | Revised Team minus uma.moe, team pp |
| --- | ---: | ---: | ---: |
| GlobalSim, CM23 | 100 | +0.556 | +0.206 |
| GlobalSim, other courses | 74 | −0.496 | −0.243 |
| GlobalSim, all available | 174 | +0.109 (−0.250 to +0.469) | +0.015 (−0.231 to +0.263) |
| GlobalSim, first five | 5 | −0.093 | +0.122 |
| uma.moe Team Compare, same five | 5 | +0.320 (−0.500 to +1.180) | +0.120 (−0.540 to +0.780) |

**There is no demonstrated advantage over uma.moe.** The service rate-limited requests and both pages repeatedly timed out during automatic verification. Cases 174–180 and 182–200 are missing optimizer recommendations. This leaves just one CM22 comparison. No values were imputed. Only cases 1–5 completed a reciprocal check in [Team Compare](https://uma.moe/simulator/teams). Each included the original inventory and both versions of both objectives alongside the uma.moe list. All variants of a given ace used the same two teammates and 2,000 shared rooms, with seed 8206400 plus case number. There were 27 actual team entries and 54,000 external simulated races. Duplicate lists could share a result. The site displays rounded percentages. Stale results after an unsuccessful run were rejected. Team Compare's opponent overlap with the underlying archives is unknown.

On the 174 matched aces, GlobalSim scored the uma.moe purchases at 21.767% personal and 38.873% team. Revised Runner scored 21.875% personal and revised Team 38.887% team. Paired differences are calculated before rounding. GlobalSim can favor builds optimized on its own mechanics. Five external cases cannot resolve that concern, and neither simulator is a live game result. Complete the reciprocal comparison on fresh rooms before claiming external superiority.

## Reproduction

- Search seed 137621 plus case number. Each old objective ran separately for 40,000 races. The new search used one shared 40,000-race run per case. Nine additional Team runs spanning all six courses matched the shared finalists and win counts exactly. They were checks only. No runner used an 80k combined search.
- Evaluation seed 1680920 plus case number, with 338 added for the opponent deck. The rematch used 4,632,576 GlobalSim races including diagnostic rankings, evaluating a repeated inventory once per ace. Each inventory received the same 4,096 draws. The first 100 reused the prior 8,192-trio evaluation split of the 16,083-trio CM23 archive, with all 100 source teams excluded from the 7,791 training trios. For the older archives, remove all source trios first, then sample half of the rest for evaluation using seed 137621 + 4 × CM number. Historical archives with 582–600 teams reuse opponents. Recorded mood was set to Great for this experiment. Unknown, unused aptitudes defaulted to A in external imports.
- Intervals use 20,000 paired percentile bootstrap resamples of aces with seed 137621. Grouping repeats by character gave +0.083 to +0.382 pp for revised Team versus old Team and −0.060 to +0.067 for revised Team versus revised Runner. The intervals condition on these courses, draws, recommendations and archives. They omit new search seeds, event changes, tuning across earlier tests and simulator error. Subgroup results are exploratory.
- CSV case numbers start at 1. Archived trio and runner slot numbers start at 0. Shop offers and purchases use IDs before evolution. The skills column contains the race forms without the native unique. In the outcomes table the first letter is the comparison build's outcome and the second is the selected build's. L means a loss, A a teammate win and R the focal runner's win. The two rerankings use the previous finalists. The steady rule ranks revised finalists by team wins plus 0.7 times personal wins adjusted for time and place. The prior rule picks the earlier screening leader.
- The report requires NumPy and the CSVs. For the other tools, DATA is the archived desktop data directory containing the pinned simulator and cache/pisces.json. HISTORY contains the five advisor-cmNN.json archives. The tools verify snapshot fingerprints and make no external requests.

```powershell
python -B scripts/report-advisor-repurchase.py
python -B scripts/replay-advisor-repurchase.py DATA --historical HISTORY
python -B scripts/replay-advisor-repurchase.py DATA --historical HISTORY --cases 4 174 198 --replay --search new-solo new-team
python -B scripts/export-advisor-repurchase.py DATA/cache/pisces.json 1
```

For a manual external recheck, import the optimizer code into Build optimizer and verify the live budget and fans. In Team Compare import each build into a separate team, followed by the allies code. Verify the style, stats, skill counts, seed and course before racing. The external codes are generated locally from the archived public runners. They exclude owner details.
