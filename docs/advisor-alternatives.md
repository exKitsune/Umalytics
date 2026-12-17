# Choosing between competitive builds

[Per-runner results](advisor-alternatives.csv) compare a 40,000-race search with the preceding local version (Custom 10, three Custom and four CM finalists). The primary outcome is the change in **personal win rate for the first recommendation**. This is an offline simulator comparison. No fresh uma.moe comparison or in-game validation was performed.

## What changes

The search chooses complete legal purchases before confirmation. In CM it keeps the first four finalists and considers extra contenders when screening win rates are close and the builds win on different draws. The selected objective has more weight than the secondary objective. At least 2,700 matched validation draws per entry are budgeted before adding seats. Custom keeps the first three and considers alternatives for different traffic, stamina, pace, consistency and SP needs. Fixed lineup slots stay fixed. Custom also applies a capped stamina penalty when both measured depletion and predicted risk exceed 1%. No model weights were refitted.

The confirmation budget limits how many alternatives appear. The cap is ten, and many shops return fewer. The displayed order can change on fresh draws. The explanations describe measured and estimated tradeoffs between purchases. They do not attribute all the gains to one skill.

CM field splits use the six rivals only. A split needs at least 100 draws on each side. The headline filter requires at least 12 changed outcomes on each side and a difference exceeding both one percentage point and 3.5 estimated standard errors. These are exploratory summaries. Opponent strength, strategy and debuffs can move together. Custom changes one assumption at a time while keeping the same timing evidence. Its field projections are estimates.

## Comparing finishes

The chart uses individual timing runs for Custom and all paired finishes for CM. It retains at most 128 common bins per build. The browser combines adjacent whole bins to fit the chart and preserves outliers. The cumulative view counts all finishes before the selected interval's upper boundary, at millisecond resolution. Peak is the mean of the fastest tenth, typical is the median, and spread is the 90th percentile minus the 10th. These summaries use the unmerged millisecond counts. The chart needs no additional simulation. Older saved comparisons without histograms still display their original statistics.

[Finish HP and curve experiments](advisor-curves.md) cover the later Custom 12 change, the companion graph and the additional 36 shops.

## Paired results

Rates below are changes in percentage points. The ± values are approximate 95% t-interval half widths for paired differences across shops. The same two historical events are represented throughout. These intervals cannot establish performance on new events.

| Search | Shops | Personal | Team | Ran out of HP |
| --- | ---: | ---: | ---: | ---: |
| CM development | 24 | −0.033 ± 0.127 | −0.137 | −0.112 |
| CM fresh runners | 12 | +0.193 ± 0.200 | +0.191 | −0.793 |
| Custom development | 24 | +0.281 ± 0.344 | +0.285 | −3.944 |
| Custom fresh runners | 32 | +0.160 ± 0.225 | +0.151 | −2.167 |

CM returned five options in 31 of 36 shops, four otherwise. Custom returned three to six, with six in 42 of 56. Median observed search times on this machine were 7.28 s for CM and 3.60 s for Custom. Previous medians were 6.36 s and 4.25 s. These timings include instrumentation and were collected at different times. They are not controlled latency benchmarks.

The larger Custom shortlist still leaves room for better ordering. On fresh runners, selecting the build with the fastest individual average lost 1.64 ± 0.79 points against the field-aware first recommendation. A second diagnostic picks a finalist by personal wins in one half of the held panel and evaluates it in the other half, then swaps halves. The change between versions on that diagnostic was +0.187 ± 0.288 points for fresh Custom runners and +0.092 ± 0.207 for fresh CM runners. That diagnostic uses opponent data unavailable to Custom during search. It is separate from the primary outcome.

## Reproduction

Use the [portfolio procedure](advisor-portfolio.md) and the same pinned worker in both checkouts. Apply the reporting script changes to both. Keep the old private checkout lists locally. Example for Custom, with the record and compare steps run on their respective versions.

```powershell
python -B scripts/check-advisor-portfolio.py $archive $held --bundle $bundle --mode custom --panel alternatives --count 28 --record $private
python -B scripts/check-advisor-portfolio.py $archive $held --bundle $bundle --mode custom --panel alternatives --count 28 --compare $private
```

For CM use a separate private file, mode `cm` and count 18. The counts are per event. Use the CM16 post-event and CM17 snapshots withheld from model fitting. Skip 130 distinct probe entrants per event, then reserve the first 12 for development. The remaining runners were held back during this iteration. Custom and CM overlap, so the rows from both modes are not independent. Treat these runners as development data in future work.

Search uses seed 678330 plus the case number. Each checkout from both versions then receives the same 4,096 held draws with the original two teammates, intact opponent teams, shared tier rolls and seed 746325 plus the case number. Each half has 2,048 draws. The CSV records counts rather than rates. Divide by 4,096 before computing paired differences. The final column is only defined for Custom.
