# Advisor consistency and head-to-head check

December 13, 2026 · Steam Global · CM 23 Pisces Cup

For realistic swaps see the [200-ace rerun](advisor-repurchase.md), with a separate budget for each original skill list.

See the [30-ace comparison](advisor-ace-benchmark.md) for the current Thorough default of 40,000 races, an independent evaluation of the recommended builds and solo trials.

The [two-stage search evaluation](advisor-performance.md#two-stage-cm-search-december-13) adds the UF4 Pace Chaser Oguri Cap and the new 30k default. The comparisons below document the earlier search.

## What should I trust?

For these shops, 20,000 races usually found the same core skills. Small differences in the remaining purchases sometimes mattered. The mode of the suggested lists was not a reliable way to choose a winner. Buying more simulations alone did little to close the gap on Kitasan.

The [uma.moe Build Optimizer](https://uma.moe/simulator/skills) method panel observed on December 12 described v5b-wide.v5. It uses a trained move ranker and paired changes in a panel of 64 observed races, filling the same style slot. It allows up to 19,616 search races, then 128 checks each for two finalists and the original runner. Its validation panel reports results without reordering the search picks. These are reported details of that version. The weights and all internal selection rules are unknown.

[Umalytics](advisor-performance.md) proposes legal whole lists using a grouped knapsack, observed adoption, evolutions, activation packages and substitutions. It measures paired omissions for skill estimates. The accelerated CM screen compares complete lists on matched fields and reserves separate owners for the four finalists and the starting build. The optimizer ranks the finalists by the selected objective. A typical 20k run here spent about 1,770 races on each finalist. The number next to one skill is a conditional estimate across builds, so adding those numbers cannot predict a build's win rate.

## Repeated top recommendations

| Runner | SP | Race budget | Searches | Distinct winners | Mean overlap | Personal win rate, mean (range) | Team win rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Kitasan | 3,200 | 20k | 12 | 5 | 82.5% | 23.57% (22.86–24.54) | 51.25% |
| Kitasan | 3,200 | 30k | 6 | 5 | 85.4% | 23.51% (23.12–23.97) | 51.16% |
| Kitasan | 3,200 | 40k | 6 | 4 | 82.6% | 23.52% (23.12–24.54) | 51.28% |
| Suzuka | 3,200 | 20k | 12 | 6 | 83.4% | 24.30% (21.18–25.07) | 49.64% |
| Suzuka | 3,200 | 30k | 6 | 5 | 80.4% | 24.15% (22.87–25.07) | 49.62% |
| Suzuka | 3,200 | 40k | 6 | 3 | 86.5% | 24.58% (23.03–25.07) | 49.73% |
| Kitasan | 2,400 | 20k | 6 | 2 | 84.3% | 8.28% (6.99–8.54) | 42.34% |
| Suzuka | 2,400 | 20k | 6 | 4 | 81.1% | 13.22% (12.21–14.01) | 43.65% |

Overlap is the average across all pairs of recommendations of the number of shared purchased skills divided by the number in either list. Different tiers count separately. At 3,200 SP each runner had 11 purchases common to all twelve 20k winners. The most frequent Kitasan lists tied at three appearances, while Suzuka's most frequent list appeared six times.

## Replaying the purchases in the same simulator

| Runner | SP | Umalytics 20k personal | uma.moe personal | Difference in percentage points | Umalytics team | uma.moe team |
|---|---:|---:|---:|---:|---:|---:|
| Kitasan | 3,200 | 23.57% | 25.94% | −2.37 | 51.25% | 52.42% |
| Suzuka | 3,200 | 24.30% | 10.33% | +13.97 | 49.64% | 42.76% |
| Kitasan | 2,400 | 8.28% | 11.03% | −2.75 | 42.34% | 43.96% |
| Suzuka | 2,400 | 13.22% | 2.37% | +10.86 | 43.65% | 39.12% |

**Design.** UF5 Kitasan Black and UF1 Silence Suzuka, 34 offered endpoints each, unique already learned, no Fast Learner, zero hints, no locked or excluded purchases. Front Runner, Ace, personal wins, Great mood, Nakayama 2,000 m turf, right inner, spring, sunny, firm, midday. Both used Oguri Cap and Seiun Sky as allies. The opponent snapshot was cm23-2026-12-12 with 14,375 eligible owners.

The study used 60 randomized Umalytics searches, including 18 saved repeats with matching settings. Each top list was selected by measured objective, with lower cost breaking ties. For each shop the saved website recommendation was mapped back to the same purchasable endpoints and checked against SP and evolution rules. A new evaluation schedule used three shuffled passes through the full owner pool, two rival teams per race. Each list saw the same 21,564 fields, gates and race seeds. The odd team count requires one extra opponent slot per pass. The 24 distinct shop/list combinations required 517,536 evaluation races. Repeated picks carry their observed frequency in the averages. Outcome ranges describe variation across lists on this schedule.

**Limits.** There was one saved website recommendation per shop. Website repeatability was not measured. The website received eligible evolved skills directly, and its unique level could not be independently matched. All numbers are replays in our local model. New draws reuse the same population, and these two runners have been used for optimizer development. This can favor the local search. The comparison does not establish game win rates or a universal advantage.

## Checking specific purchases

A second schedule used a different shuffle and the same number of fields per alternative. It held teammates and other purchases fixed. Removal checks leave the freed SP unused.

* **Kitasan.** In 48 finalist slots across twelve 20k searches, 47 included Front Runner Straightaways ○. Nine included Medium Corners ◎ and only one combined that skill with Killer Tunes. In a common Umalytics winner, swapping Front Runner Straightaways ○ for Medium Corners ◎ spent another 80 SP and exactly recovered the website list. That switch raised personal wins from 23.56% to 25.67%. Dropping both alternatives gave 20.44%. Both skills helped, but only the stronger one used the spare SP well here.
* **Suzuka.** All 12 top lists included Runaway. The saved website list omitted it. The most common local winner won 25.29% with Runaway and 5.99% without it. Removing Concentration and its evolution instead gave 19.50%. Holding cost fixed and changing only Fully Focused to regular Concentration gave 21.27%. The evolution added 4.02 percentage points to personal wins and 2.33 points to team wins in this build. The website purchase list also included Fully Focused.
* **Next experiment.** Reserve a few candidate slots for one-for-one and two-for-two substitutions that use spare SP, especially across commonly selected groups. Measure how often the best independently scored list enters the screen and survives to the finals. Validate on unseen outfits and courses before changing defaults.

## Purchase lists for audit

IDs are purchasable endpoints before automatic evolution. A gold purchase includes its prerequisite cost. The lists contain no trainer IDs or capture data.

### Kitasan, 3,200 SP

| List | 20k picks | Personal wins | Skill IDs |
|---|---:|---:|---|
| uma.moe | — | 25.94% | 200012, 200154, 200172, 200531, 200541, 200721, 201102, 201111, 201252, 201271, 201601, 201611, 202531, 900201, 910151 |
| Umalytics 1 | 3 | 23.12% | 200012, 200154, 200172, 200531, 200541, 201102, 201242, 201252, 201271, 201601, 201611, 202531, 202551, 900201, 910151 |
| Umalytics 2 | 3 | 23.20% | 200012, 200154, 200172, 200531, 200541, 200721, 201102, 201242, 201252, 201271, 201601, 201611, 202531, 900201, 910151 |
| Umalytics 3 | 3 | 23.97% | 200154, 200172, 200362, 200531, 200541, 200721, 201102, 201242, 201252, 201271, 201601, 201611, 202531, 900201, 910151 |
| Umalytics 4 | 2 | 24.54% | 200012, 200154, 200172, 200362, 200531, 200541, 201102, 201111, 201242, 201271, 201601, 201611, 201661, 202531, 900201, 910151 |
| Umalytics 5 | 1 | 22.86% | 200012, 200172, 200531, 200541, 200721, 201102, 201242, 201252, 201271, 201601, 201611, 202531, 202551, 900201, 910151 |

### Kitasan, 2,400 SP

| List | 20k picks | Personal wins | Skill IDs |
|---|---:|---:|---|
| uma.moe | — | 11.03% | 200012, 200154, 200172, 200492, 200531, 200541, 201102, 201111, 201242, 201252, 201271, 201601, 201611 |
| Umalytics 1 | 5 | 8.54% | 200012, 200154, 200172, 200362, 200531, 200541, 201102, 201242, 201252, 201601, 201611, 201661, 900201, 910151 |
| Umalytics 2 | 1 | 6.99% | 200012, 200172, 200432, 200531, 200541, 201242, 201252, 201271, 201601, 201661, 202551, 900201 |

### Suzuka, 3,200 SP

| List | 20k picks | Personal wins | Skill IDs |
|---|---:|---:|---|
| uma.moe | — | 10.33% | 200012, 200154, 200172, 200361, 200431, 200492, 200542, 200721, 201102, 201112, 201242, 201252, 201601, 201611, 202531, 900201, 910681 |
| Umalytics 1 | 6 | 25.07% | 200012, 200154, 200172, 200431, 200542, 200721, 201102, 201112, 201601, 201611, 202051, 202531, 202551, 210101, 900201, 910681 |
| Umalytics 2 | 1 | 24.03% | 200012, 200154, 200172, 200362, 200431, 200542, 201102, 201112, 201242, 201252, 201601, 201611, 202051, 202531, 202551, 900201, 910681 |
| Umalytics 3 | 2 | 24.24% | 200012, 200154, 200172, 200362, 200431, 200542, 201102, 201112, 201242, 201601, 201611, 202051, 202531, 202551, 210101, 900201, 910681 |
| Umalytics 4 | 1 | 22.87% | 200012, 200154, 200172, 200362, 200542, 200721, 201102, 201112, 201242, 201252, 201601, 201611, 202051, 202531, 202551, 900201, 910681 |
| Umalytics 5 | 1 | 24.63% | 200012, 200154, 200172, 200431, 200542, 200721, 201102, 201112, 201242, 201601, 201611, 202051, 202531, 202551, 900201, 910681 |
| Umalytics 6 | 1 | 21.18% | 200012, 200154, 200172, 200362, 200431, 200531, 200542, 201102, 201242, 201252, 201601, 202051, 202531, 202551, 900201, 910681 |

### Suzuka, 2,400 SP

| List | 20k picks | Personal wins | Skill IDs |
|---|---:|---:|---|
| uma.moe | — | 2.37% | 200012, 200154, 200172, 200431, 200492, 200721, 201102, 201112, 201252, 201601, 201611, 202551, 910681 |
| Umalytics 1 | 3 | 14.01% | 200012, 200154, 200172, 200362, 200431, 200542, 201102, 201112, 201242, 201252, 201601, 201611, 202051, 900201, 910681 |
| Umalytics 2 | 1 | 12.69% | 200012, 200154, 200172, 200431, 200542, 201242, 201252, 201601, 201611, 202051, 202531, 900201, 910681 |
| Umalytics 3 | 1 | 12.41% | 200012, 200154, 200431, 200542, 201102, 201242, 201252, 201601, 201611, 202051, 202531, 900201, 910681 |
| Umalytics 4 | 1 | 12.21% | 200012, 200172, 200362, 200431, 200542, 201102, 201242, 201252, 201601, 201611, 202051, 202551, 900201, 910681 |
