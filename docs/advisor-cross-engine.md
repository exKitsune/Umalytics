# Do the recommendations hold up in uma.moe?

December 13, 2026 · CM23 · GlobalSim v77 · [300 builds and results](advisor-cross-engine.csv) · [100 shops](advisor-shops.csv) · [Experiments](advisor-experiments.csv)

**Historical fixed-budget test.** The [200-ace rerun](advisor-repurchase.md) supersedes this test for skill swaps. Only three runners could afford their existing inventory at 3,200 SP, and all three had SP left over.

**Runner wins led the fixed-budget test on this course.** Its recommendations had the highest average personal and team win rates in both evaluations. In [uma.moe Team Compare](https://uma.moe/simulator/teams), the average personal advantage over [uma.moe’s optimizer](https://uma.moe/simulator/skills) was 0.29 percentage points (pp), about three more wins per thousand attempts. The difference was small, concentrated in two strategies, and uncertain. Team wins did not establish an advantage.

## Same purchases, two evaluations

Each cell shows **personal WR / team WR**. The three columns use the same ace and two teammates within each case. These are replays of the purchased builds. The optimizer forecasts are reported separately below.

| Aces | Simulator | uma.moe list | Umalytics Runner | Umalytics Team |
| --- | --- | ---: | ---: | ---: |
| Original 30 | GlobalSim | 13.46% / 33.12% | 13.80% / 33.18% | 13.53% / 33.05% |
| Original 30 | uma.moe | 14.25% / 34.34% | 14.58% / 34.55% | 14.30% / 34.53% |
| New 70 | GlobalSim | 11.09% / 32.72% | 11.40% / 32.83% | 11.07% / 32.66% |
| New 70 | uma.moe | 11.79% / 34.36% | 12.06% / 34.49% | 11.82% / 34.37% |
| All 100 | GlobalSim | 11.80% / 32.84% | **12.12% / 32.93%** | 11.81% / 32.78% |
| All 100 | uma.moe | 12.53% / 34.35% | **12.82% / 34.51%** | 12.56% / 34.42% |

**Does using our own engine favor us?** Optimizing to one simulator can reward its quirks, even with fresh draws. Moving to the external evaluation cut Runner's advantage by 0.032 pp (95% interval −0.177 to +0.117). Team's difference increased by 0.130 pp (−0.073 to +0.329). We can't isolate simulator effects from differences in the rival fields. Both evaluations could also share assumptions or source data. Only one event was tested.

| Comparison against the uma.moe purchases | Average difference | 95% interval, pp | Aces ahead / tied / behind |
| --- | ---: | ---: | ---: |
| Runner personal, GlobalSim | +0.322 pp | +0.014 to +0.653 | 49 / 4 / 47 |
| Runner personal, uma.moe | +0.290 pp | ≈0.000 to +0.584 | 51 / 10 / 39 |
| Team objective, GlobalSim | −0.061 pp | −0.269 to +0.157 | 38 / 1 / 61 |
| Team objective, uma.moe | +0.069 pp | −0.168 to +0.310 | 44 / 12 / 44 |

The original 30 aces informed development. The 70 additional cases are a better check on whether that work transferred. On those aces alone, Runner gained **+0.273 pp** in uma.moe (−0.094 to +0.648) and **+0.315 pp** in GlobalSim (−0.079 to +0.742). Team gained +0.014 pp and lost 0.058 pp respectively.

Each ace gets equal weight. Intervals use 30,000 percentile bootstrap draws, paired within ace, seed 7359. Results involving Team Compare resample whole batches that shared rooms. The lower limit for Runner on all 100 rounds to zero. Grouping repeated characters instead widens the external interval to **−0.100 to +0.691 pp**. The within-ace differences correlated at 0.90 across the simulators for Runner and 0.68 for Team. A shared event and rival pool still limit generalization. The intervals do not account for repeated algorithm development, multiple experiments or rerunning the search with another seed.

## Where the search wins and loses

Each strategy has 25 aces. Positive changes favor Umalytics. The first two columns compare Runner's personal WR to uma.moe. The last two compare Team's team WR to uma.moe.

| Strategy | Runner, GlobalSim | Runner, uma.moe | Team, GlobalSim | Team, uma.moe |
| --- | ---: | ---: | ---: | ---: |
| Front Runner | +0.791 pp | +0.844 pp | +0.202 pp | +0.420 pp |
| Pace Chaser | −0.141 pp | −0.124 pp | −0.396 pp | −0.116 pp |
| Late Surger | +0.098 pp | −0.040 pp | −0.070 pp | −0.112 pp |
| End Closer | +0.542 pp | +0.480 pp | +0.020 pp | +0.084 pp |

The median personal change in Team Compare was +0.1 pp. Removing the largest gain, case 37, leaves +0.221 pp on the remaining 99. The two examples below were selected after seeing the outcomes. Their intermediate builds ran only in GlobalSim.

**37 · Kitasan Black.** Team Compare scored our Runner at **35.0%** against **27.9%** for uma.moe. Starting with uma.moe’s purchase in GlobalSim, trading Beeline Burst and Angling and Scheming for Straightaway Adept and Top Runner raised personal WR from **25.55% to 31.69%**. Trading Medium Corners ◎ for Medium Corners ○ and Prudent Positioning brought it to **32.86%**. Angling and Scheming activated in 19.5% of its races, Top Runner in 87.2%. Activation counts alone cannot assign the gain to a single skill.

**54 · Tokai Teio.** Team Compare scored our Runner at **18.8%** against **20.9%** for uma.moe. Starting with our list in GlobalSim, replacing Nimble Navigator and Playtime’s Over! with No Stopping Me! moved personal WR from **18.07% to 19.08%**. Trading Corner Adept ○ and Uma Stan for Superb Gait brought it to **21.79%**. Both acceleration tiers activated about 48% of the time. None of our four finalists bought No Stopping Me! and only one bought Superb Gait.

For each case the missing fourth combination cost 3,210 SP. Removing Right-Handed ○ from all four lists made a separate 2 × 2 check possible, with 16,384 fresh draws per list. The direction of each trade held in both contexts. For Teio, the Superb Gait trade added 1.96 to 2.26 pp, while the No Stopping Me! trade added 0.71 to 1.01 pp. These cases show how funding a skill can matter as much as its own estimated value. They offer little evidence for a special interaction bonus.

## What the optimizer percentages mean

| Forecast | Average forecast | Mean absolute gap to GlobalSim | Mean absolute gap to Team Compare |
| --- | ---: | ---: | ---: |
| uma.moe personal | 13.485% | 6.497 pp | 6.437 pp |
| Umalytics Runner personal | 12.355% | 0.475 pp | 0.798 pp |
| Umalytics Team, team WR | 33.197% | 0.648 pp | 1.386 pp |

The forecasts target different fields. Umalytics optimized with both teammates in place. The uma.moe skill optimizer described replacing runners by strategy in sampled races. Its displayed WR can differ considerably from the chance of winning with the actual two teammates. Case 16, Admire Vega, illustrates the distinction. Both optimizers bought identical skills. Their personal forecasts were 49.35% and 21.1%. Both lists then scored **51.8%** on Team Compare and **4,098 / 8,192** on GlobalSim. This measures agreement with the specified lineup. It cannot establish whose training is better or which forecast is calibrated for live races.

## What changed and what stays experimental

All improvements below are separate experiments. The main comparison uses the frozen first picks throughout. The training code receives no labels or skill lists from uma.moe.

| Experiment | Comparison | Average change on the 70 new aces | 95% interval, pp |
| --- | --- | ---: | ---: |
| Prefer finalists with consistent results on the two validation halves | Team WR vs Team | −0.004 pp | −0.028 to +0.020 |
| Reorder Team finalists by personal WR | Team WR vs Team | +0.067 pp | −0.033 to +0.171 |
| Combine team wins with personal wins, time and place | Team WR vs Team | +0.040 pp | −0.030 to +0.122 |
| Include time and place when ranking Runner finalists | Personal WR vs Runner | +0.049 pp | +0.011 to +0.104 |
| Learn from complete builds, then reallocate SP | Team WR vs Team | +0.216 pp | +0.021 to +0.422 |
| Reallocate SP and use the combined Team criterion | Team WR vs Team | +0.242 pp | +0.037 to +0.453 |

**Faster finish in Advisor.** The time and place rule changed seven new Runner picks. All seven improved on GlobalSim. A separate matched 2,000-room recheck per list on uma.moe found five gains, one tie and one loss. That works out to +0.57 pp on the seven or +0.057 pp across the full 70. Cases 19 and 23 from the original group also received a second comparison, but had too few wins for a reliable ranking. The follow-up used fresh seeds and includes the original recommendation again as a control. Do not subtract those scores from the main panel.

The UI links to a faster alternative only for Runner wins on an ace. It needs at least 2,000 trials per build and ten wins for the leader. The adjusted paired interval must include zero, the gap must be at most 0.30 pp, and the candidate must have both a lower mean finish time and a better mean place. To qualify, its gain in seconds × 0.06 plus its gain in places × 0.01 must exceed the win-rate gap expressed as a fraction. These are exploratory weights. The UI retains the measured leader, the original percentages and the actual win difference. This check uses existing results and runs no new races.

**Learning from complete builds.** The experimental Team method uses centered race outcomes from earlier rounds to jointly estimate skill contributions with ridge regression. It adjusts the pilot estimates, uses a grouped knapsack to spend the budget and penalizes repeated purchases to get up to six different lists. It keeps two local starting builds instead of three for exchanges. At 40k it tested 106.94 complete lists on average, up from 102.92. On all 100, Team WR rose **0.125 pp** (−0.078 to +0.321) or **0.163 pp** (−0.024 to +0.345) with the combined criterion. The original 30 used a slightly different training pool in the experiment. No default change. The Team variants have only been tested in GlobalSim.

**Two golds at once.** An additional Runner search tested up to six pairs of gold skills that were missing from the leading build, then refilled the budget with a preference for keeping other skills. It used all 25 Pace Chasers, one 40k search each and 4,096 fresh matched GlobalSim draws per list. The mean change in personal WR was **−0.122 pp** (−0.491 to +0.318) with five gains, ten unchanged builds and ten losses. On the 17 new Pace Chasers it was +0.017 pp (−0.178 to +0.261). The blanket rule failed to fix case 54, gaining only 0.024 pp there. I would keep it disabled. A better next experiment would preserve the incumbent on matched fields and test the value of upgrading or downgrading each tier together with its funding changes. Evaluate on a new event before changing defaults.

## Design and limits

- The original 30 lists and their fresh GlobalSim replays come from the [earlier comparison](advisor-rematch.md). Another 70 aces were selected randomly within strategy from the remaining development teams with seed 581760 and a cap of seven per outfit across the full panel. The 100 cover 33 characters, 38 outfits and 100 different trios. There were 73 trios with no debuffers, 19 with one and eight with two. This balanced sample differs from the natural event mix.
- We excluded debuffers and Runaways as focal runners, unsupported shops, unique levels other than five and aptitudes below A in distance, surface or style. Each shop offered the original purchases, lower tiers, plausible additions and off-course choices. There were 40–56 offers (mean 47.37), 3,200 SP, level-zero hints, no Fast Learner and observed evolutions at gold cost. Final purchases were checked against SP, group conflicts and evolved IDs. The only starting skill was the unique.
- CM23 used Nakayama turf 2,000 m, right, firm, sunny, spring, midday, Great mood and no added stamina loss. The Runner and Team searches each used 40,000 races per ace, including validation, for eight million total. We kept the first listed uma.moe suggestion from the standard optimizer. Its page described a roughly 20k budget in the earlier check. Its exact work per runner and handling of imported fans are unverified.
- GlobalSim used 8,192 matched races per list (2,457,600 total). The original split excluded the first 30 source trios from 16,083, then sampled 8,192 trios with seed 137713. Each held-out trio appeared twice per ace. The remaining 7,861 trios supplied the original search and the 70 additional test subjects. Removing those 70 left 7,791 for new searches and all experimental searches. No source trio was an evaluation rival. This checks generalization to unseen opponents in the same event.
- In [Team Compare](https://uma.moe/simulator/teams), each method entered a separate team slot against the same sampled opponents, with the same teammates and conditions within the batch. The site described 2,000 real CM rooms. Each list received 2,000 simulated races (600,000 total), with fresh batches for the follow-up. Cases 1 and 100 ran alone, the rest in consecutive pairs starting at 2. We checked displayed names, stats, styles and skill counts. Three early trial imports using incorrect style encodings were discarded and rerun. Identical lists produced identical results in all 16 control pairs across both simulators.
- Team Compare percentages were recorded at the site's displayed precision of 0.1 pp. In case 10 (uma.moe) and 53 (Runner), displayed personal WR exceeds team WR by 0.1 pp. This could reflect display rounding. The raw readings are preserved. Removing those cases leaves +0.322 pp for Runner and +0.093 pp for Team. Individual external differences are noisy. Overlap between the external room pool and the search dataset is unknown.

## Reproduce and inspect

[Main CSV](advisor-cross-engine.csv) contains optimizer estimates, external display values and GlobalSim counts. [Shop CSV](advisor-shops.csv) contains offers before evolution and the allowed evolution IDs. [Experiment CSV](advisor-experiments.csv) contains the separate rechecks. Skill IDs in result files exclude the native unique and include the final evolved forms. Source and slot indices are zero-based in the archived December 13 CM23 snapshot. No owner details are needed in the exports.

```powershell
python -B scripts/report-advisor-comparison.py
python -B scripts/replay-advisor-rematch.py DATA --hundred --cases 16 54 100
python -B scripts/replay-advisor-rematch.py DATA --experiments --cases 37 54
python -B scripts/check-advisor-search.py DATA --cases 16 54 --methods Runner Team variant
python -B scripts/check-advisor-search.py DATA --cases 54 --methods premium
```

The [summary script](../scripts/report-advisor-comparison.py) uses NumPy and the CSVs only. The [race replay](../scripts/replay-advisor-rematch.py) and [search check](../scripts/check-advisor-search.py) use the archived local data directory in place of DATA and the pinned simulator. Omit the replay case filter for the whole panel. These scripts make no requests to uma.moe. Its displayed results are saved observations. Replaying them on a changing external service may yield different values.

In table order the experiment names are `robust`, `personal`, `mixture`, `pace`, `variant` and `blend`. The first four reuse the original finalists. The last two share the new Team search and use `current` as their matched control. The separate gold-pair search uses `premium` and `matched Runner search`. The `cross` rows use the original budget and `factor` removes Right-Handed ○ for all four combinations. In cases 37 and 54, G0N0 is Runner's package and G1N1 is uma.moe's. G1 switches the package containing Beeline Burst or Superb Gait respectively. N1 switches the other package. Search seed was 137621 plus case number. The main replay used 488664 plus case number, with 338 added for the deck. The follow-up CSV gives its own replay seeds.
