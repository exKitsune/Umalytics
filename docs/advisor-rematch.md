# Can the revised Advisor catch uma.moe?

The [100-ace follow-up](advisor-cross-engine.md) also runs the original 30 purchases in uma.moe Team Compare.

December 13, 2026 · GlobalSim v77 · [All 207 results, estimates and purchases](advisor-rematch.csv) · [Original experiment](advisor-ace-benchmark.md)

**The revised search improved both objectives over the previous version.** Runner wins averaged a small lead over [uma.moe](https://uma.moe/simulator/skills) on two sets of evaluation seeds. Team wins was effectively tied. The uncertainty across runners is too large to claim superiority over uma.moe.

## Where the win rates come from

The comparison uses races run in Umalytics’ GlobalSim worker. Each optimizer selected a complete purchase list. I froze the lists, restored the same two real teammates, then ran the same gates, race seeds and two opposing &#72;akuraku trios for every list. A personal win means the selected ace finished first. A team win means any of the three teammates finished first. An ace overtaking a winning teammate contributes zero additional team wins. Nobody’s displayed percentage enters this scoring.

| Selected list | Original 4,096 per ace, personal | Original, team | Fresh 8,192 per ace, personal | Fresh, team |
| --- | ---: | ---: | ---: | ---: |
| Previous Runner wins | 12.51% | 32.30% | 12.48% | 32.19% |
| Previous Team wins | 11.65% | 31.92% | 11.57% | 31.90% |
| uma.moe | 13.53% | 33.03% | 13.46% | 33.12% |
| Revised Runner wins | **13.76%** | **33.16%** | **13.80%** | **33.18%** |
| Revised Team wins | 13.48% | 33.09% | 13.53% | 33.05% |

Fresh evaluation covered 245,760 races per method. Runner wins scored 33,926 personal wins against 33,091 for uma.moe. Changing to the Runner list gained 18,016 wins and lost 17,181. Team wins recorded 81,228 team victories against 81,393 for uma.moe, gaining 31,387 and losing 31,552. The sites’ displayed percentages cannot supply those matched counts.

| Fresh comparison | Difference in percentage points | 95% paired interval | Aces ahead / tied / behind |
| --- | ---: | ---: | ---: |
| Runner over previous Runner, personal | +1.325 | +0.742 to +1.991 | 23 / 0 / 7 |
| Team over previous Team, team | +1.147 | +0.541 to +1.788 | 26 / 0 / 4 |
| Runner over uma.moe, personal | +0.340 | −0.101 to +0.805 | 18 / 1 / 11 |
| Team over uma.moe, team | −0.067 | −0.389 to +0.251 | 12 / 0 / 18 |
| Runner over Team, team | +0.125 | −0.188 to +0.411 | 15 / 6 / 9 |

I resampled 30 paired aces with replacement 30,000 times, using seed 7359 and the 2.5th and 97.5th percentiles of the mean differences. The old panel helped identify failure modes. Fresh seeds test sensitivity to race randomness on those same aces and opponent pool. Both panels share the same frozen recommendations. These intervals omit variation from rerunning the search, changing events, simulator error and common opponents. They describe this benchmark. An untouched event is the next useful test.

## Checking the displayed rates

| Estimate on winning list | Mean shown | Mean in fresh replay | Mean absolute difference per ace |
| --- | ---: | ---: | ---: |
| Umalytics Runner, personal | 13.99% | 13.80% | 0.51 pp |
| Umalytics Team, team | 33.43% | 33.05% | 0.66 pp |
| uma.moe, personal | 14.14% | 13.46% | 6.95 pp |

**Case 16, Admire Vega.** Both Runner and uma.moe selected exactly the same skills. Umalytics estimated 49.35% and uma.moe displayed 21.1%. Both won 4,098 of 8,192 fresh races, with zero disagreements. In case 29, Ines Fujin, uma.moe showed 23.4% personal wins. Its list won 6.03% personally and 71.47% as a team in the replay. A large gap can arise when one runner has very strong teammates or the opponents change.

The saved uma.moe values are the personal percentages from its original first recommendations. The site’s result notes on cases 1 and 30 described style-matched replacement in recorded races, a learned move ranker and a budget of about 20,000 including 384 validation races. Its exact training data, overlaps with this field and internal handling of runner inputs are unknown. I reused the same site results in both checks. I did not evaluate Umalytics purchases inside uma.moe or obtain a team forecast there. Umalytics uses the same engine and teammates for its estimate and the replay, so these differences cannot establish which site forecasts live races more accurately.

## Why the budget mattered

The old 40,000-race field search spent about 28,200 races measuring its finalists. A promising combination cut early could never benefit from that precision. Only about 63 complete purchases raced in the tournament. The new version averages about 103. It proposes jointly affordable activators and conditional skills, tries alternate tiers and multi-skill exchanges, and combines measured activation, time, position and wins to guide early selection. Later rounds retain earlier matched evidence. The interaction model passed its internal check in four Runner and four Team searches out of 30. Proposals can still include combinations when that check fails. No uma.moe labels or benchmark results train the in-app models.

Team selection protected the strongest personal contender from the early rounds in all 30 finals. That contender won the final team comparison 13 times. The final order uses measured team victories alone. Runner still averaged slightly more team wins here, so Team needs additional testing on other lineups. A larger search budget alone does not establish better training or better recommendations.

There is a tradeoff. The new 40k searches averaged about 19,519 validation races across five lists, or 3,904 per list. On the original panel, average absolute error rose from 0.40 to 0.62 pp for Runner and from 0.73 to 0.81 pp for Team. The two internal validation halves picked the same clear winner 15 times for Runner and 13 times for Team. Small differences between finalists can flip on another run. Median wall time was 7.48 s for Runner and 7.20 s for Team on this machine under mixed load. No change to the race physics was required.

## Solo fallback

The fastest solo list averaged 11.33% personal and 31.23% team wins when replayed in full races. A separate, optional traffic suggestion was available for 27 of 30 shops. Each offered Nimble Navigator in this sample. Taking the suggestion when available brought the averages to 12.09% and 31.97% on the original panel. Personal wins improved for 21 aces, fell for five and tied for four, including three unchanged lists. A real opponent field remains preferable.

The suggestion uses 691,200 paired historical simulations across CM17–22, covering four strategies, 18 runners per strategy per event and 80 draws per runner with a full inventory and 19 individual omissions. It excludes the current course, checks the skill definition, and requires support from at least three other courses with the same strategy and similar distance. It shows historical activation separately from measured solo time. This sample cannot establish that the rule will transfer to new events.

## Reproduction

- Same 30 CM23 aces, recorded teammates and 40–53 offers per shop as the [original comparison](advisor-ace-benchmark.md). Every list was checked against 3,200 SP, zero hints, no Fast Learner and the fixed evolution offers. CM23 used Nakayama turf 2,000 m, right, firm, sunny, spring, Great mood and no artificial HP drain. Each field objective ran its own **40,000** races per ace. Solo used 39,998–40,000. The race budget is shared across search and validation.
- From 16,083 cached trios, exclude the 30 source teams, then sample 8,192 evaluation trios without replacement with seed 137713. Umalytics had 7,861 other teams available. Search seed was 137621 plus the case number. Original replay used 268664 plus the case number and fresh replay used 488664 plus the case number. The opponent deck seed adds 338. Each trio appears once per ace in the original panel and twice in the fresh panel. All 30 original uma.moe replay counts matched the previous report for both personal and team wins.
- The CSV gives zero-based source indices in the archived snapshot, evolved purchases in engine order, integer wins and per-list estimates. Empty cells indicate unavailable measures. The optional swap reuses the solo search. It has no separate search budget or forecast. The fresh panel covers the five field methods only.
- With the archived December 13 CM23 data directory, run `python -B scripts/replay-advisor-rematch.py DATA --cases 16`. Omit the case filter for all 30. Add `--panel Original` for the first panel. The script checks the snapshot digest and compares integer totals. The snapshot stays local.
- To regenerate the traffic table from the six historical caches, run `python -B scripts/sample-advisor-traffic.py DATA OUTPUT` and then `python -B scripts/fit-advisor-traffic.py OUTPUT` with a fresh output directory. Only the aggregated course and skill statistics ship in the application.
