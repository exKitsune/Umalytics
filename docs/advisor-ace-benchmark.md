# Which builds win at CM23?

This report describes the earlier search. See the [revised 40k results and win-rate cross-check](advisor-rematch.md) for the follow-up.

December 13, 2026 · GlobalSim v77 · [All 120 recommended builds and race counts](advisor-ace-benchmark.csv)

[uma.moe](https://uma.moe/simulator/skills) picked the strongest builds on average in this simulation. **Runner wins** was Umalytics’ strongest choice for both individual and team results. **Solo time trial** found the fastest solo builds. It missed useful skills that need other runners.

| Top recommendation | Personal wins | Team wins | Ran out of HP in a race | Average solo time | Fastest 10% average | Bought Nimble |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| uma.moe | 13.53% | 33.03% | 7.88% | 95.043 s | 94.791 s | 25/30 |
| Runner wins | 12.51% | 32.30% | 8.21% | 95.107 s | 94.862 s | 20/30 |
| Team wins | 11.65% | 31.92% | 7.10% | 95.124 s | 94.883 s | 11/30 |
| Solo time trial | 11.27% | 31.19% | 9.09% | **94.956 s** | **94.700 s** | 0/30 |

Each row averages the same 30 aces. Each recommendation faced 4,096 fresh full races and 1,024 separate solo runs. The numbers measure build performance in a common simulator. Live win rates, the optimal build and the relative accuracy of the sites’ displayed forecasts remain unknown.

## How large was the difference?

The table uses percentage points (pp) and 95% paired bootstrap intervals. Each of 30,000 resamples draws 30 aces with replacement using seed 7359. Aces are the units of comparison because repeated races with one runner tell us little about a different runner. These exploratory intervals condition on one event, a shared opponent pool and one optimization per case. They omit uncertainty from other events, shared opponents, model errors and repeating the search.

| Comparison | Metric | Average difference | 95% interval | Ahead / tied / behind |
| --- | --- | ---: | ---: | ---: |
| uma.moe over Runner wins | Personal | +1.024 pp | +0.206 to +1.873 | 20 / 1 / 9 |
| uma.moe over Runner wins | Team | +0.735 pp | +0.078 to +1.414 | 21 / 0 / 9 |
| uma.moe over Team wins | Team | +1.119 pp | +0.377 to +1.791 | 23 / 0 / 7 |
| Runner wins over Solo time trial | Personal | +1.238 pp | +0.667 to +1.801 | 24 / 0 / 6 |
| Runner wins over Team wins | Team | +0.384 pp | −0.239 to +0.916 | 19 / 3 / 8 |

### How stable were the picks?

Splitting the finalist races in half gave the same unambiguous winner in 17/30 Runner searches, 10/30 Team searches and 26/30 Solo searches. Four, four and one respectively had a tie. This tests agreement within a search. It says nothing about builds eliminated before the final. The mean absolute difference between the winning Umalytics estimate and the held-out result was 0.40 pp for Runner and 0.73 pp for Team.

The field searches screened 63.4 complete builds on average. Each objective covered 27,147 of 27,166 affordable two-skill combinations across shops. Solo screened 112 builds and covered all 27,166 combinations. Seeing two skills together once gives little evidence about their interaction. The learned model used interaction terms for only two Runner searches and none of the Team or Solo searches. A search can cover nearly every pair and still miss a strong build.

## Oguri Cap and the value of a fourth recovery

I tested the UF4 Christmas Oguri Cap Pace Chaser separately with Kitasan Black and Seiun Sky. Both fresh Thorough solo runs, with no drain and with a 3% drain, selected the same 3,200 SP list as the earlier preview. It already had Corner Recovery ○, Hydrate and Triple 7s. On the same 3,168 solo seeds, the 3% hit raised exhaustion from 14 runs (0.44%) to 154 (4.86%) and added just 2 ms to average time. Each variant ran 16,384 matched CM23 races in four blocks. This case is separate from the 30-ace holdout.

| Purchase change | Personal wins | Team wins | Ran out of HP | Festive Miracle active |
| --- | ---: | ---: | ---: | ---: |
| Keep All I've Got | 2.00% | 59.46% | 3.32% | 80.13% |
| Swap for Nimble Navigator | **2.52%** | **59.85%** | 3.23% | 80.53% |
| Swap for Shake It Out | 1.62% | 59.34% | 2.33% | 85.74% |
| Buy both and downgrade Beeline Burst to Straightaway Adept | 1.86% | 59.41% | 1.91% | 88.68% |

Nimble triggered in 9,736 of 16,384 races (59.4%). It needs another runner ahead during the last spurt. It never triggered alone, where losing All I've Got cost about 32 ms. In full races the swap turned 334 team losses into wins and 270 wins into losses, a net 64 extra wins. Shake It Out triggered 34.5% of the time and helped Oguri reach her third recovery. The extra activations and lower exhaustion rate did not pay for the skill it displaced.

With different teammates sampled from real trios each race, the Nimble swap increased team wins by 1.95 pp alongside two debuffers, 1.13 pp alongside one ace and one debuffer, and 0.80 pp alongside two aces. Each lineup type used 20,000 paired evaluation races per variant. Those are checks of fixed builds, separate from the 40,000-race searches.

This Oguri also exposes a Team search failure. Its winner never triggered Festive Miracle and won only 0.07% personally, with 58.12% team wins. The Runner pick had 1.82% personal and 59.85% team wins. A team recommendation should face a strong personal build as a control before the search spends its final validation budget.

## Does a lucky finish predict team wins?

A fast outlier helps when it beats opponents in a race the other aces would lose. Beating a teammate who would already have won adds zero team wins. Shared conditions also correlate finishes. Measure the change in team outcomes on the same draws, including losses introduced by the change.

I reranked the three solo finalists using 1,024 fresh solo runs per build and scored each choice in the paired field races. Picking the single fastest observed time changed 12/30 choices and shifted personal wins by −0.148 pp (95% interval −0.381 to +0.033) and team wins by −0.096 pp. Picking the mean of the fastest 10% changed 7/30 choices and shifted personal wins by −0.017 pp and team wins by −0.038 pp. Neither rule improved the average on 16 older CM19 and CM20 cases either. A sample minimum depends heavily on the number of draws. Keep the best 10% visible for context and rank solo builds by average finish.

## What transferred from older events?

I used eight aces from CM19 and eight from CM20. Smaller archived fields required repeated opponents. Reranking used 2,048 matched field races per build. A second test used 3,072 paired field races per change. It tried adding each traffic skill to the solo winner, covering any shortfall by dropping or downgrading one non-recovery skill with the smallest estimated time cost. Mean personal changes were +0.777 pp for Nimble Navigator, +0.511 for Uma Stan, +0.002 for Slipstream and −0.226 for Playtime's Over!

I tested the leading swap on CM23 with new race seeds and the same held-out opponent pool. Oguri had already suggested Nimble, so this was exploratory. In the 30 cases Nimble improved personal wins in 23 and team wins in 22. The average changes were +0.955 pp personal (95% interval +0.548 to +1.372) and +0.669 pp team (+0.186 to +1.166). These are changes relative to the solo list on matched draws, including the cost of the displaced purchase.

| Strategy | Aces | Personal change | Team change |
| --- | ---: | ---: | ---: |
| Front Runner | 8 | +0.008 pp | −0.289 pp |
| Pace Chaser | 8 | +1.196 pp | +0.806 pp |
| Late Surger | 7 | +0.939 pp | +0.493 pp |
| End Closer | 7 | +1.776 pp | +1.786 pp |

**Next experiment.** Reserve finalist slots for a strong personal build and affordable traffic swaps. On courses without a field, use past events to suggest alternatives by strategy and course. Require an improvement on events excluded from training before using such estimates to change rankings. One event gives too little evidence for a universal skill bonus. This approach can use actual opponent trios whenever they exist, without reconstructing a synthetic population.

## Test design and limits

- The cached CM23 &#72;akuraku snapshot contained 16,083 usable teams. I shuffled within strategy with seed 137644 and took one ace per team, at most two per outfit. The 30 runners cover 21 characters and 22 outfits. I excluded debuffers, Runaways, unsupported shops, non-level-5 unique skills and runners below A in the three relevant aptitudes. Twenty-one had two ace teammates, six had one, and three had two debuffers. This sample emphasizes variety and does not reflect how often each strategy appears in the event.
- CM23 used Nakayama turf 2,000 m, right, firm, sunny, spring and Great mood. Shops used the recorded skills, lower tiers, observed evolutions at gold cost, alternatives and mismatches. There were 40–53 offers per shop and 1,426 total. All had 3,200 SP, level-zero hints and no Fast Learner. The original shops are unknown. Twenty-eight original builds would exceed this budget at those prices. All 120 top lists avoided the four decoys Left-Handed, Summer Runner, Tokyo Racecourse and Sprint Straightaways.
- I removed the 30 source teams and held out 8,192 trios with seed 137713. Umalytics could draw from the remaining 7,861 for search. Each case kept its two original teammates, with the same shuffled opponents, gates and race seeds for every method. Each method faced each held-out trio once per ace, two trios per race. The initial search seed was 137621 plus case number. Evaluation used 268664 plus case number, with another 5,000 added for traffic swaps.
- Umalytics used **Thorough** for each objective. The field searches each ran 40,000 races and solo used 39,998–40,000 to balance finalists. Main results use zero artificial HP drain. Earlier pilot results are excluded. I used the first recommended list from each [uma.moe optimizer](https://uma.moe/simulator/skills) run with the same shop and runner inputs. Its result notes on the first and last cases described a learned move ranker, style-matched replacement in recorded races and a built-in budget of about 20,000 including 384 validation races. I found no 40k control there. Opponent overlap, internal handling of fans and training history on that site are unknown. Unobserved aptitudes were filled with A for import. The shared evaluation measures the lists users would receive under these conditions.
- Solo HP drain applies once on the first simulation step after crossing halfway. It uses current max HP and leaves base stamina unchanged. Frame checks at 0, 1, 3, 6, 9 and 30% were within 0.003 HP of the expected loss. The previous and updated workers agreed exactly on 1,024 untreated trials for finish time, exhaustion and first activation timing. A single hit cannot reproduce an opponent's activation timing, targets or stacking.
